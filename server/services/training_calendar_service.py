from __future__ import annotations
from server.integrations.activity_provider.self_evaluation import effective_log_rpe

import calendar
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from planner_core.database.models import ExternalActivity, PlannedWorkout, WorkoutLog, WorkoutLogExternalActivity
from planner_core.enums import PlannedWorkoutLifecycleStatus, WorkoutMainTypeNormalized, WorkoutStatusNormalized
from server.common.exceptions import BadRequestError
from server.schemas.training_calendar import (
    TrainingCalendarDayRead,
    TrainingCalendarRead,
    TrainingCalendarSessionRead,
    TrainingCalendarSummaryRead,
)
from server.services.training_cycle_lifecycle_service import get_lifecycle_snapshot
from server.services.weekly_review_stats_service import COMPLETED_STATUSES, local_today

WEEKDAY_LABELS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _load_external_activities_and_links(
    db: Session,
    user_id: int,
    start_date: date,
    end_date: date,
) -> tuple[list[ExternalActivity], dict[int, set[int]], set[int]]:
    """Return non-deleted non-ignored external activities, log->act_ids map, and all linked act_ids."""
    activities = list(
        db.scalars(
            select(ExternalActivity)
            .where(
                ExternalActivity.user_id == user_id,
                ExternalActivity.activity_date >= start_date,
                ExternalActivity.activity_date <= end_date,
                ExternalActivity.source_deleted.is_(False),
                ExternalActivity.processing_status != "ignored",
            )
            .order_by(ExternalActivity.activity_date, ExternalActivity.start_time_local, ExternalActivity.id)
        )
    )
    links = list(
        db.execute(
            select(WorkoutLogExternalActivity.workout_log_id, WorkoutLogExternalActivity.external_activity_id)
            .where(WorkoutLogExternalActivity.user_id == user_id)
        ).all()
    )
    log_to_acts: dict[int, set[int]] = defaultdict(set)
    linked_act_ids: set[int] = set()
    for log_id, act_id in links:
        log_to_acts[int(log_id)].add(int(act_id))
        linked_act_ids.add(int(act_id))
    for act in activities:
        if act.workout_log_id is not None:
            log_to_acts[int(act.workout_log_id)].add(int(act.id))
            linked_act_ids.add(int(act.id))
    return activities, log_to_acts, linked_act_ids


def get_training_calendar(
    db: Session,
    user_id: int,
    *,
    cycle_id: int | None = None,
    month: str,
) -> TrainingCalendarRead:
    start_date, end_date = month_bounds(month)
    is_default_cycle = cycle_id is None
    if cycle_id is None:
        lifecycle = get_lifecycle_snapshot(db, user_id)
        selected_cycle = lifecycle.active_cycle or lifecycle.latest_completed_cycle
        cycle_id = selected_cycle.id if selected_cycle is not None else None

    workouts: list[PlannedWorkout] = []
    if cycle_id is not None:
        stmt = (
            select(PlannedWorkout)
            .options(
                selectinload(PlannedWorkout.workout_log).selectinload(WorkoutLog.external_activity_links)
            )
            .where(
                PlannedWorkout.user_id == user_id,
                PlannedWorkout.lifecycle_status == PlannedWorkoutLifecycleStatus.planned,
                PlannedWorkout.cycle_id == cycle_id,
                PlannedWorkout.workout_date >= start_date,
                PlannedWorkout.workout_date <= end_date,
            )
            .order_by(PlannedWorkout.workout_date, PlannedWorkout.sort_order, PlannedWorkout.id)
        )
        workouts = list(db.scalars(stmt))

    # Load ALL recorded logs in the month so actual runs from another cycle or unattached logs
    # are never hidden when a cycle filter is active. Exclude logs already covered by `workouts`.
    log_stmt = (
        select(WorkoutLog)
        .options(selectinload(WorkoutLog.external_activity_links))
        .where(
            WorkoutLog.user_id == user_id,
            WorkoutLog.activity_date >= start_date,
            WorkoutLog.activity_date <= end_date,
        )
        .order_by(WorkoutLog.activity_date, WorkoutLog.id)
    )
    month_logs = list(db.scalars(log_stmt))

    # Also load non-deleted, non-ignored external activities to surface unlinked runs accurately.
    ext_activities, log_to_acts, _all_linked_act_ids = _load_external_activities_and_links(
        db, user_id, start_date, end_date
    )
    ext_by_id: dict[int, ExternalActivity] = {int(act.id): act for act in ext_activities}
    linked_ext_ids_by_log_ext_id: dict[str, int] = {
        act.external_activity_id: int(act.id)
        for act in ext_activities
        if act.external_activity_id
    }

    workouts_by_day: dict[date, list[PlannedWorkout]] = defaultdict(list)
    covered_log_ids: set[int] = set()
    covered_ext_ids: set[int] = set()
    for workout in workouts:
        workouts_by_day[workout.workout_date].append(workout)
        if workout.workout_log is not None:
            lid = int(workout.workout_log.id)
            covered_log_ids.add(lid)
            covered_ext_ids.update(log_to_acts.get(lid, set()))
            if workout.workout_log.external_activity_id in linked_ext_ids_by_log_ext_id:
                covered_ext_ids.add(linked_ext_ids_by_log_ext_id[workout.workout_log.external_activity_id])

    unplanned_by_day: dict[date, list[WorkoutLog]] = defaultdict(list)
    for log in month_logs:
        lid = int(log.id)
        if log.activity_date is None or lid in covered_log_ids:
            continue
        # Only surface cross-cycle or unattached logs that represent actual activity or unplanned logs.
        is_cross_cycle_planned = log.planned_workout_id is not None
        if is_cross_cycle_planned and log.status_normalized not in COMPLETED_STATUSES:
            continue
        unplanned_by_day[log.activity_date].append(log)
        covered_log_ids.add(lid)
        covered_ext_ids.update(log_to_acts.get(lid, set()))
        if log.external_activity_id in linked_ext_ids_by_log_ext_id:
            covered_ext_ids.add(linked_ext_ids_by_log_ext_id[log.external_activity_id])

    unlinked_acts_by_day: dict[date, list[ExternalActivity]] = defaultdict(list)
    for act in ext_activities:
        if int(act.id) not in covered_ext_ids:
            unlinked_acts_by_day[act.activity_date].append(act)

    today = local_today()
    days: list[TrainingCalendarDayRead] = []
    for day_number in range(1, end_date.day + 1):
        current_date = date(start_date.year, start_date.month, day_number)
        sessions = workouts_by_day.get(current_date, [])
        day_unplanned = unplanned_by_day.get(current_date, [])
        day_unlinked_acts = unlinked_acts_by_day.get(current_date, [])
        day = build_day(
            current_date,
            sessions[-1] if sessions else None,
            day_unplanned[0] if day_unplanned else None,
            extra_unplanned_logs=day_unplanned,
            unlinked_activities=day_unlinked_acts,
            log_to_acts=log_to_acts,
            ext_by_id=ext_by_id,
            all_sessions=sessions,
            today=today,
        )
        day.sessions = [
            TrainingCalendarSessionRead(
                planned_workout_id=w.id,
                session_index=w.session_index,
                planned_content=w.planned_content,
                planned_distance_km=w.planned_distance_km,
                target_pace_text=w.target_pace_text,
            )
            for w in sorted(sessions, key=lambda item: item.session_index)
        ]
        days.append(day)

    summary = build_summary(days)
    return TrainingCalendarRead(month=month, days=days, summary=summary)


def month_bounds(month: str) -> tuple[date, date]:
    try:
        year_text, month_text = month.split("-", 1)
        year = int(year_text)
        month_number = int(month_text)
        if len(year_text) != 4 or len(month_text) != 2:
            raise ValueError
        last_day = calendar.monthrange(year, month_number)[1]
    except ValueError as exc:
        raise BadRequestError("Month must use YYYY-MM format.") from exc
    return date(year, month_number, 1), date(year, month_number, last_day)


def _sum_optional_decimals(values: list[Decimal | None]) -> Decimal | None:
    present = [Decimal(v) for v in values if v is not None]
    if not present:
        return None
    return sum(present, Decimal("0")).quantize(Decimal("0.01"))


def _count_log_activities(log: WorkoutLog | None, log_to_acts: dict[int, set[int]] | None) -> int:
    if log is None or log.status_normalized not in COMPLETED_STATUSES:
        return 0
    if log_to_acts and log.id is not None and int(log.id) in log_to_acts:
        return max(1, len(log_to_acts[int(log.id)]))
    if log.external_activity_links:
        return max(1, len(log.external_activity_links))
    return 1


def _resolve_day_pace_and_durations(
    day_logs: list[WorkoutLog],
    unlinked_acts: list[ExternalActivity],
    log_to_acts: dict[int, set[int]] | None,
    ext_by_id: dict[int, ExternalActivity] | None,
) -> tuple[int | None, int | None, int | None, str | None]:
    """Return (avg_pace_s_per_km, total_duration_s, moving_time_s, pace_basis).

    Uses canonical timer duration from linked ExternalActivity rows so day-level
    pace matches /api/mobile/activities even when legacy WorkoutLog rows stored
    movingDuration-based pace.
    """
    ext_map = ext_by_id or {}
    links_map = log_to_acts or {}
    entries: list[tuple[float | None, int | None, int | None, int | None, bool]] = []
    seen_ext_ids: set[int] = set()

    for log in day_logs:
        if log.status_normalized not in COMPLETED_STATUSES:
            continue
        lid = int(log.id) if log.id is not None else -1
        linked_ids = sorted(links_map.get(lid, set()))
        linked_rows = [ext_map[aid] for aid in linked_ids if aid in ext_map and aid not in seen_ext_ids]
        if linked_rows:
            for act in linked_rows:
                seen_ext_ids.add(int(act.id))
                dist_km = float(act.distance_m) / 1000.0 if act.distance_m is not None else None
                dur_s = act.duration_seconds if act.duration_seconds is not None else act.timer_time_seconds
                mov_s = act.moving_time_seconds
                pace_s = act.average_pace_seconds_per_km
                if pace_s is None and dist_km and dist_km > 0 and dur_s and dur_s > 0:
                    pace_s = int(round(dur_s / dist_km))
                entries.append((dist_km, dur_s, mov_s, pace_s, True))
        else:
            dist_km = float(log.actual_distance_km) if log.actual_distance_km is not None else None
            dur_s = log.actual_duration_seconds
            mov_s = log.moving_time_seconds
            pace_s = log.avg_pace_seconds_per_km
            if pace_s is None and dist_km and dist_km > 0 and dur_s and dur_s > 0:
                pace_s = int(round(dur_s / dist_km))
            entries.append((dist_km, dur_s, mov_s, pace_s, False))

    for act in unlinked_acts:
        if int(act.id) in seen_ext_ids:
            continue
        seen_ext_ids.add(int(act.id))
        dist_km = float(act.distance_m) / 1000.0 if act.distance_m is not None else None
        dur_s = act.duration_seconds if act.duration_seconds is not None else act.timer_time_seconds
        mov_s = act.moving_time_seconds
        pace_s = act.average_pace_seconds_per_km
        if pace_s is None and dist_km and dist_km > 0 and dur_s and dur_s > 0:
            pace_s = int(round(dur_s / dist_km))
        entries.append((dist_km, dur_s, mov_s, pace_s, True))

    if not entries:
        return None, None, None, None

    dur_vals = [e[1] for e in entries if e[1] is not None and e[1] >= 0]
    mov_vals = [e[2] for e in entries if e[2] is not None and e[2] >= 0]
    total_dur = sum(dur_vals) if dur_vals else None
    total_mov = sum(mov_vals) if mov_vals else None
    has_ext = any(e[4] for e in entries)
    has_log = any(not e[4] for e in entries)
    basis = "mixed" if (has_ext and has_log) else ("timer" if has_ext else "log")

    if len(entries) == 1:
        return entries[0][3], total_dur, total_mov, basis

    weighted = [(e[0], e[1]) for e in entries if e[0] is not None and e[0] > 0 and e[1] is not None and e[1] > 0]
    if weighted:
        dist_sum = sum(d for d, _ in weighted)
        dur_sum = sum(t for _, t in weighted)
        return int(round(dur_sum / dist_sum)), total_dur, total_mov, basis

    first_pace = next((e[3] for e in entries if e[3] is not None and e[3] > 0), None)
    return first_pace, total_dur, total_mov, basis if first_pace is not None else "unknown"


def build_day(
    current_date: date,
    workout: PlannedWorkout | None,
    unplanned_log: WorkoutLog | None = None,
    *,
    extra_unplanned_logs: list[WorkoutLog] | None = None,
    unlinked_activities: list[ExternalActivity] | None = None,
    log_to_acts: dict[int, set[int]] | None = None,
    ext_by_id: dict[int, ExternalActivity] | None = None,
    all_sessions: list[PlannedWorkout] | None = None,
    today: date | None = None,
) -> TrainingCalendarDayRead:
    unplanned_list = extra_unplanned_logs if extra_unplanned_logs is not None else ([unplanned_log] if unplanned_log is not None else [])
    unlinked_list = unlinked_activities or []
    ref_today = today or local_today()

    if workout is None:
        if unplanned_list or unlinked_list:
            # Prefer completed logs if present, otherwise first available unplanned log
            completed_unplanned = [l for l in unplanned_list if l.status_normalized in COMPLETED_STATUSES]
            primary_log = completed_unplanned[0] if completed_unplanned else (unplanned_list[0] if unplanned_list else None)
            dist_values: list[Decimal | None] = [l.actual_distance_km for l in unplanned_list if l.status_normalized in COMPLETED_STATUSES]
            dist_values.extend(
                (Decimal(a.distance_m) / Decimal("1000")).quantize(Decimal("0.01")) if a.distance_m is not None else None
                for a in unlinked_list
            )
            total_distance = _sum_optional_decimals(dist_values)
            act_count = sum(_count_log_activities(l, log_to_acts) for l in unplanned_list) + len(unlinked_list)
            has_garmin = any(has_garmin_activity(l) for l in unplanned_list) or bool(unlinked_list)
            avg_pace, total_dur, total_mov, pace_basis = _resolve_day_pace_and_durations(
                unplanned_list, unlinked_list, log_to_acts, ext_by_id
            )

            if primary_log is not None:
                title = primary_log.title or primary_log.main_session_data or "计划外训练"
                if act_count > 1:
                    title = f"{title}（共 {act_count} 条活动）"
                return TrainingCalendarDayRead(
                    date=current_date,
                    weekday=WEEKDAY_LABELS[current_date.weekday()],
                    planned_content=None,
                    planned_distance_km=None,
                    main_type=WorkoutMainTypeNormalized.unknown,
                    status_normalized=primary_log.status_normalized,
                    actual_distance_km=total_distance,
                    avg_pace_seconds_per_km=avg_pace if avg_pace is not None else primary_log.avg_pace_seconds_per_km,
                    avg_heart_rate=primary_log.avg_heart_rate,
                    rpe=effective_log_rpe(primary_log),
                    review_note=primary_log.review_note,
                    completion_rate=None,
                    source_type=primary_log.source_type,
                    subjective_status=primary_log.subjective_status,
                    has_garmin_activity=has_garmin,
                    day_state="unplanned_activity",
                    has_plan=False,
                    has_confirmed_rest=False,
                    actual_activity_count=act_count,
                    activity_summary=title,
                    total_duration_seconds=total_dur,
                    moving_time_seconds=total_mov,
                    pace_basis=pace_basis,
                )
            first_act = unlinked_list[0]
            act_title = first_act.activity_name or "计划外设备活动"
            if len(unlinked_list) > 1:
                act_title = f"{act_title}（共 {len(unlinked_list)} 条活动）"
            return TrainingCalendarDayRead(
                date=current_date,
                weekday=WEEKDAY_LABELS[current_date.weekday()],
                planned_content=None,
                planned_distance_km=None,
                main_type=WorkoutMainTypeNormalized.unknown,
                status_normalized=WorkoutStatusNormalized.completed_normal,
                actual_distance_km=total_distance,
                avg_pace_seconds_per_km=avg_pace if avg_pace is not None else first_act.average_pace_seconds_per_km,
                avg_heart_rate=first_act.average_heart_rate_bpm,
                rpe=None,
                review_note=None,
                completion_rate=None,
                source_type=first_act.provider,
                subjective_status=None,
                has_garmin_activity=True,
                day_state="unplanned_activity",
                has_plan=False,
                has_confirmed_rest=False,
                actual_activity_count=len(unlinked_list),
                activity_summary=act_title,
                total_duration_seconds=total_dur,
                moving_time_seconds=total_mov,
                pace_basis=pace_basis,
            )
        # Keep status_normalized=rest for backward compatibility with existing tests/clients,
        # while explicitly marking has_plan=False, has_confirmed_rest=False, day_state=no_plan_no_record.
        return TrainingCalendarDayRead(
            date=current_date,
            weekday=WEEKDAY_LABELS[current_date.weekday()],
            status_normalized=WorkoutStatusNormalized.rest,
            day_state="no_plan_no_record",
            has_plan=False,
            has_confirmed_rest=False,
            actual_activity_count=0,
        )

    log = workout.workout_log
    status = log.status_normalized if log else WorkoutStatusNormalized.not_started
    if workout.main_type_normalized == WorkoutMainTypeNormalized.rest and status == WorkoutStatusNormalized.not_started:
        status = WorkoutStatusNormalized.rest

    planned_distance = workout.planned_distance_km
    actual_distance = log.actual_distance_km if log else None
    sessions_list = all_sessions or [workout]
    session_logs = [w.workout_log for w in sessions_list if w.workout_log is not None]
    all_day_logs = session_logs + unplanned_list
    act_count = (
        sum(_count_log_activities(l, log_to_acts) for l in session_logs)
        + sum(_count_log_activities(l, log_to_acts) for l in unplanned_list)
        + len(unlinked_list)
    )
    has_garmin = (
        has_garmin_activity(log)
        or any(has_garmin_activity(l) for l in unplanned_list)
        or bool(unlinked_list)
    )
    avg_pace, total_dur, total_mov, pace_basis = _resolve_day_pace_and_durations(
        all_day_logs, unlinked_list, log_to_acts, ext_by_id
    )

    # Aggregate unplanned/unlinked distance when present alongside a planned workout
    if unplanned_list or unlinked_list:
        extra_dists: list[Decimal | None] = [actual_distance]
        extra_dists.extend(l.actual_distance_km for l in unplanned_list if l.status_normalized in COMPLETED_STATUSES)
        extra_dists.extend(
            (Decimal(a.distance_m) / Decimal("1000")).quantize(Decimal("0.01")) if a.distance_m is not None else None
            for a in unlinked_list
        )
        actual_distance = _sum_optional_decimals(extra_dists)

    completion_rate = log.completion_rate if log else None
    if completion_rate is None and planned_distance and actual_distance is not None and planned_distance > 0:
        completion_rate = (Decimal(actual_distance) / Decimal(planned_distance)).quantize(Decimal("0.01"))

    is_confirmed_rest = (
        workout.main_type_normalized == WorkoutMainTypeNormalized.rest
        and act_count == 0
    )
    if is_confirmed_rest:
        day_state = "confirmed_rest"
    elif status in {WorkoutStatusNormalized.completed_high, WorkoutStatusNormalized.completed_normal}:
        day_state = "planned_completed"
    elif status == WorkoutStatusNormalized.completed_adjusted:
        day_state = "planned_partial"
    elif status in {WorkoutStatusNormalized.missed, WorkoutStatusNormalized.skipped}:
        day_state = "planned_missed"
    elif act_count > 0:
        day_state = "planned_completed"
    elif current_date < ref_today:
        day_state = "planned_missed"
    else:
        day_state = "planned_upcoming"

    return TrainingCalendarDayRead(
        date=current_date,
        weekday=workout.weekday or WEEKDAY_LABELS[current_date.weekday()],
        planned_workout_id=workout.id,
        planned_content=workout.planned_content,
        planned_distance_km=planned_distance,
        main_type=workout.main_type_normalized,
        status_normalized=status,
        actual_distance_km=actual_distance,
        avg_pace_seconds_per_km=avg_pace if avg_pace is not None else (log.avg_pace_seconds_per_km if log else None),
        avg_heart_rate=log.avg_heart_rate if log else None,
        rpe=effective_log_rpe(log) if log else None,
        review_note=log.review_note if log else None,
        completion_rate=completion_rate,
        source_type=log.source_type if log else None,
        subjective_status=log.subjective_status if log else None,
        has_garmin_activity=has_garmin,
        day_state=day_state,
        has_plan=True,
        has_confirmed_rest=is_confirmed_rest,
        actual_activity_count=act_count,
        total_duration_seconds=total_dur,
        moving_time_seconds=total_mov,
        pace_basis=pace_basis,
    )


def has_garmin_activity(log: WorkoutLog | None) -> bool:
    if log is None:
        return False
    return bool(log.external_activity_links)


def build_summary(days: list[TrainingCalendarDayRead]) -> TrainingCalendarSummaryRead:
    planned_total = sum((day.planned_distance_km or Decimal("0")) for day in days)
    actual_total = sum((day.actual_distance_km or Decimal("0")) for day in days)
    completed_days = sum(1 for day in days if day.status_normalized.value.startswith("completed"))
    missed_days = sum(
        1
        for day in days
        if day.status_normalized in {WorkoutStatusNormalized.missed, WorkoutStatusNormalized.skipped}
    )
    training_days = sum(1 for day in days if day.actual_activity_count > 0)
    total_activities = sum(day.actual_activity_count for day in days)
    planned_days = sum(1 for day in days if day.has_plan and not day.has_confirmed_rest)
    planned_completed_days = sum(
        1 for day in days if day.day_state in {"planned_completed", "planned_partial"}
    )
    completion_rate = Decimal("0")
    if planned_total > 0:
        completion_rate = (actual_total / planned_total).quantize(Decimal("0.01"))

    return TrainingCalendarSummaryRead(
        planned_distance_km=planned_total,
        actual_distance_km=actual_total,
        completion_rate=completion_rate,
        completed_days=completed_days,
        missed_days=missed_days,
        training_days=training_days,
        total_activities=total_activities,
        planned_days=planned_days,
        planned_completed_days=planned_completed_days,
    )
