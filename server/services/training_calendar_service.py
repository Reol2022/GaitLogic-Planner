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

    # Load ALL unplanned completed/recorded logs belonging to this cycle or unattached (cycle_id IS NULL),
    # or ALL logs when no cycle is selected so real training runs are never hidden as "rest days".
    log_stmt = (
        select(WorkoutLog)
        .options(selectinload(WorkoutLog.external_activity_links))
        .where(
            WorkoutLog.user_id == user_id,
            WorkoutLog.planned_workout_id.is_(None),
            WorkoutLog.activity_date >= start_date,
            WorkoutLog.activity_date <= end_date,
        )
        .order_by(WorkoutLog.activity_date, WorkoutLog.id)
    )
    if cycle_id is not None and not is_default_cycle:
        log_stmt = log_stmt.where(
            (WorkoutLog.cycle_id == cycle_id) | (WorkoutLog.cycle_id.is_(None))
        )
    unplanned_logs = list(db.scalars(log_stmt))

    # Also load non-deleted, non-ignored external activities to surface unlinked runs accurately.
    ext_activities, log_to_acts, linked_act_ids = _load_external_activities_and_links(
        db, user_id, start_date, end_date
    )
    linked_ext_ids_by_log_ext_id: dict[str, int] = {
        act.external_activity_id: int(act.id)
        for act in ext_activities
        if act.external_activity_id
    }

    workouts_by_day: dict[date, list[PlannedWorkout]] = defaultdict(list)
    covered_log_ids: set[int] = set()
    covered_ext_ids: set[int] = set(linked_act_ids)
    for workout in workouts:
        workouts_by_day[workout.workout_date].append(workout)
        if workout.workout_log is not None:
            covered_log_ids.add(int(workout.workout_log.id))
            if workout.workout_log.external_activity_id in linked_ext_ids_by_log_ext_id:
                covered_ext_ids.add(linked_ext_ids_by_log_ext_id[workout.workout_log.external_activity_id])

    unplanned_by_day: dict[date, list[WorkoutLog]] = defaultdict(list)
    for log in unplanned_logs:
        if log.activity_date is None or int(log.id) in covered_log_ids:
            continue
        unplanned_by_day[log.activity_date].append(log)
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


def build_day(
    current_date: date,
    workout: PlannedWorkout | None,
    unplanned_log: WorkoutLog | None = None,
    *,
    extra_unplanned_logs: list[WorkoutLog] | None = None,
    unlinked_activities: list[ExternalActivity] | None = None,
    log_to_acts: dict[int, set[int]] | None = None,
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

            if primary_log is not None:
                title = primary_log.title or primary_log.main_session_data or "计划外训练"
                if act_count > 1:
                    title = f"{title}（共 {act_count} 条活动）"
                return TrainingCalendarDayRead(
                    date=current_date,
                    weekday=WEEKDAY_LABELS[current_date.weekday()],
                    planned_content=title,
                    planned_distance_km=None,
                    main_type=WorkoutMainTypeNormalized.unknown,
                    status_normalized=primary_log.status_normalized,
                    actual_distance_km=total_distance,
                    avg_pace_seconds_per_km=primary_log.avg_pace_seconds_per_km,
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
                )
            first_act = unlinked_list[0]
            return TrainingCalendarDayRead(
                date=current_date,
                weekday=WEEKDAY_LABELS[current_date.weekday()],
                planned_content=first_act.activity_name or "计划外设备活动",
                planned_distance_km=None,
                main_type=WorkoutMainTypeNormalized.unknown,
                status_normalized=WorkoutStatusNormalized.completed_normal,
                actual_distance_km=total_distance,
                avg_pace_seconds_per_km=first_act.average_pace_seconds_per_km,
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
        avg_pace_seconds_per_km=log.avg_pace_seconds_per_km if log else None,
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
    completion_rate = Decimal("0")
    if planned_total > 0:
        completion_rate = (actual_total / planned_total).quantize(Decimal("0.01"))

    return TrainingCalendarSummaryRead(
        planned_distance_km=planned_total,
        actual_distance_km=actual_total,
        completion_rate=completion_rate,
        completed_days=completed_days,
        missed_days=missed_days,
    )
