"""Mobile reads only: no MCP transport, provider calls or persistence."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from planner_core.database.models import ExternalActivity, WorkoutLogExternalActivity
from server.common.exceptions import (
    BadRequestError, ConflictError, ForbiddenError, NotFoundError,
    ServiceUnavailableError, UnauthorizedError,
)
from server.integrations.activity_provider.self_evaluation import activity_rpe, effective_log_rpe
from server.mcp import facts_v2
from server.mcp.errors import McpErrorCode, McpSafeError
from server.schemas.mobile import (
    MobileActivitiesRead, MobileActivitiesSummary, MobileActivityItem,
    MobileSeries, MobileSeriesDay, MobileTraining,
)
from server.services.training_fact_policy import actual_training_type, recorded_date, recorded_distance
from server.services.training_load_service import _query_logs, _safe_source, count_unresolved_activities
from server.services.weekly_review_stats_service import COMPLETED_STATUSES


def _translate(exc: McpSafeError):
    errors = {
        McpErrorCode.INVALID_ARGUMENT: (BadRequestError, 'Invalid mobile read parameters.'),
        McpErrorCode.CURSOR_STALE: (ConflictError, 'Stored facts changed; restart pagination.'),
        McpErrorCode.RESOURCE_NOT_FOUND: (NotFoundError, 'Training record not found.'),
        McpErrorCode.AUTH_CONTEXT_MISSING: (UnauthorizedError, 'Authentication required.'),
        McpErrorCode.UNAUTHENTICATED: (UnauthorizedError, 'Authentication required.'),
        McpErrorCode.INVALID_TOKEN: (UnauthorizedError, 'Authentication required.'),
        McpErrorCode.TOKEN_EXPIRED: (UnauthorizedError, 'Authentication required.'),
        McpErrorCode.INSUFFICIENT_PERMISSION: (ForbiddenError, 'Read not permitted.'),
    }
    error, message = errors.get(exc.code, (ServiceUnavailableError, 'Stored training facts are unavailable.'))
    return error(message, error_code=exc.code.value)


def validate_range(start: date, end: date, maximum: int) -> None:
    if start > end or end > facts_v2.local_today() or (end - start).days >= maximum:
        raise BadRequestError('Invalid or future mobile date range.', error_code='INVALID_ARGUMENT')


def read_training(db: Session, user_id: int, *, days: int | None = None,
                  start_date: date | None = None, end_date: date | None = None,
                  limit: int = 20, cursor: str | None = None) -> MobileTraining:
    collected_at = datetime.now(timezone.utc)
    if ((start_date is None) != (end_date is None) or
            (days is not None and (type(days) is not int or not 1 <= days <= 28))):
        raise BadRequestError('Supply both dates and days between 1 and 28.', error_code='INVALID_ARGUMENT')
    try:
        # Resolve cursor windows before delegating so a 90-day MCP cursor cannot
        # widen the REST contract. The projection still verifies user/snapshot binding.
        previous = facts_v2.decode_cursor(cursor) if cursor else None
        if start_date is not None:
            validate_range(start_date, end_date, 28)
            span = (end_date - start_date).days + 1
            if days is not None and days != span:
                raise BadRequestError('days must match the inclusive date range.', error_code='INVALID_ARGUMENT')
            days = span
        elif previous:
            start_date = date.fromisoformat(previous['start'])
            end_date = date.fromisoformat(previous['end'])
            validate_range(start_date, end_date, 28)
            days = days if days is not None else previous['days']
            if type(days) is not int or days != (end_date - start_date).days + 1:
                raise BadRequestError('Cursor window does not match days.', error_code='INVALID_ARGUMENT')
        else:
            days = days if days is not None else 7
        result = facts_v2.read_training(db, user_id, days=days, limit=limit, cursor=cursor,
                                        start_date=start_date, end_date=end_date)
    except McpSafeError as exc:
        raise _translate(exc) from None
    return MobileTraining(**{**result.model_dump(), 'as_of': facts_v2.local_today()}, facts_collected_at=collected_at)


def read_training_detail(db: Session, user_id: int, record_ref: str,
                         activity_ref: str | None = None) -> facts_v2.McpTrainingDetail:
    try:
        return facts_v2.read_training_detail(db, user_id, record_ref, activity_ref)
    except McpSafeError as exc:
        raise _translate(exc) from None


def read_series(db: Session, user_id: int, start_date: date, end_date: date) -> MobileSeries:
    validate_range(start_date, end_date, 31)
    collected_at = datetime.now(timezone.utc)
    buckets = {start_date + timedelta(days=n): [] for n in range((end_date-start_date).days+1)}
    for log, plan in _query_logs(db, user_id, start_date, end_date):
        if log.status_normalized in COMPLETED_STATUSES:
            day = recorded_date(log, plan)
            if day in buckets:
                buckets[day].append(recorded_distance(log.actual_distance_km))
    items = []
    for day, distances in buckets.items():
        missing = sum(value is None for value in distances)
        items.append(MobileSeriesDay(date=day,
            distance_km=None if missing else round(sum(distances), 5),
            session_count=len(distances), missing_distance_count=missing,
            status='RECORDED_TRAINING' if distances else 'NO_RECORDED_TRAINING'))
    unresolved = count_unresolved_activities(db, user_id, start_date, end_date)
    gaps = []
    if any(item.missing_distance_count for item in items):
        gaps.append('MISSING_RECORDED_DISTANCE')
    if any(not item.session_count for item in items):
        gaps.append('NO_RECORDED_TRAINING')
    if unresolved:
        gaps.append('UNRESOLVED_ACTIVITIES_EXCLUDED')
    return MobileSeries(as_of=facts_v2.local_today(), range_start=start_date, range_end=end_date, facts_collected_at=collected_at,
                        items=items, gaps=gaps, unresolved_activity_count=unresolved)


def _value(value):
    return getattr(value, 'value', value)


def read_activities(
    db: Session,
    user_id: int,
    *,
    days: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = 100,
) -> MobileActivitiesRead:
    """Return individual running activities without merging independent same-day runs."""
    collected_at = datetime.now(timezone.utc)
    if ((start_date is None) != (end_date is None) or
            (days is not None and (type(days) is not int or not 1 <= days <= 90)) or
            (type(limit) is not int or not 1 <= limit <= 200)):
        raise BadRequestError('Invalid mobile activities query parameters.', error_code='INVALID_ARGUMENT')
    today = facts_v2.local_today()
    if start_date is not None and end_date is not None:
        validate_range(start_date, end_date, 90)
        resolved_start, resolved_end = start_date, end_date
    else:
        span = days if days is not None else 7
        resolved_end = today
        resolved_start = today - timedelta(days=span - 1)

    log_rows = [
        (log, plan)
        for log, plan in _query_logs(db, user_id, resolved_start, resolved_end)
        if log.status_normalized in COMPLETED_STATUSES
    ]

    # Fetch all non-deleted, non-ignored external activities in range plus any linked to logs in range.
    ext_in_range = list(
        db.scalars(
            select(ExternalActivity)
            .where(
                ExternalActivity.user_id == user_id,
                ExternalActivity.activity_date >= resolved_start,
                ExternalActivity.activity_date <= resolved_end,
                ExternalActivity.source_deleted.is_(False),
                ExternalActivity.processing_status != 'ignored',
            )
            .order_by(ExternalActivity.activity_date.desc(), ExternalActivity.start_time_local.asc(), ExternalActivity.id.asc())
        )
    )
    ext_by_id: dict[int, ExternalActivity] = {int(act.id): act for act in ext_in_range}
    ext_by_provider_id: dict[str, ExternalActivity] = {
        act.external_activity_id: act for act in ext_in_range if act.external_activity_id
    }

    log_ids = [int(log.id) for log, _ in log_rows]
    links_by_log: dict[int, set[int]] = defaultdict(set)
    if log_ids:
        link_rows = list(
            db.execute(
                select(WorkoutLogExternalActivity.workout_log_id, WorkoutLogExternalActivity.external_activity_id)
                .where(
                    WorkoutLogExternalActivity.user_id == user_id,
                    WorkoutLogExternalActivity.workout_log_id.in_(log_ids),
                )
            ).all()
        )
        missing_act_ids: set[int] = set()
        for log_id, act_id in link_rows:
            links_by_log[int(log_id)].add(int(act_id))
            if int(act_id) not in ext_by_id:
                missing_act_ids.add(int(act_id))
        if missing_act_ids:
            extra_acts = list(
                db.scalars(
                    select(ExternalActivity).where(
                        ExternalActivity.user_id == user_id,
                        ExternalActivity.id.in_(missing_act_ids),
                        ExternalActivity.source_deleted.is_(False),
                        ExternalActivity.processing_status != 'ignored',
                    )
                )
            )
            for act in extra_acts:
                ext_by_id[int(act.id)] = act
                if act.external_activity_id:
                    ext_by_provider_id[act.external_activity_id] = act

    for act in ext_by_id.values():
        if act.workout_log_id is not None and int(act.workout_log_id) in log_ids:
            links_by_log[int(act.workout_log_id)].add(int(act.id))

    items: list[MobileActivityItem] = []
    emitted_act_ids: set[int] = set()

    for log, plan in log_rows:
        log_id = int(log.id)
        log_date = recorded_date(log, plan)
        planned_type = str(_value(plan.main_type_normalized)) if plan else None
        actual_type = actual_training_type(log)
        is_unplanned = bool(log.is_unplanned or plan is None)
        assoc = 'unplanned_log' if is_unplanned else 'linked_to_plan'

        matched_ids: set[int] = set(links_by_log.get(log_id, set()))
        if log.external_activity_id and log.external_activity_id in ext_by_provider_id:
            matched_ids.add(int(ext_by_provider_id[log.external_activity_id].id))

        linked_acts = sorted(
            [ext_by_id[aid] for aid in matched_ids if aid in ext_by_id],
            key=lambda a: (a.start_time_local or datetime.max, a.id),
        )
        if linked_acts:
            # Emit one independent item per distinct linked device activity (never merge warm-up/main/cooldown).
            for act in linked_acts:
                emitted_act_ids.add(int(act.id))
                dist_raw = recorded_distance(act.distance_m)
                dist_km = round(dist_raw / 1000, 2) if dist_raw is not None else None
                act_rpe_val = activity_rpe(act).get('value')
                eff_rpe = (
                    act_rpe_val
                    if isinstance(act_rpe_val, int) and 0 <= act_rpe_val <= 10
                    else (
                        effective_log_rpe(log, linked_activity_count=len(linked_acts))
                        if len(linked_acts) == 1
                        else None
                    )
                )
                items.append(
                    MobileActivityItem(
                        id=f'log:{log_id}:act:{act.id}',
                        record_ref=f'workout_log:{log_id}',
                        activity_ref=f'external_activity:{act.id}',
                        workout_log_id=log_id,
                        planned_workout_id=plan.id if plan else None,
                        date=act.activity_date or log_date,
                        start_time_local=act.start_time_local.isoformat() if act.start_time_local else None,
                        timezone=act.timezone,
                        title=act.activity_name or log.title,
                        training_type=actual_type or (plan.main_type_normalized.value if plan else 'unknown'),
                        planned_training_type=planned_type,
                        distance_km=dist_km,
                        duration_seconds=act.duration_seconds,
                        moving_time_seconds=act.moving_time_seconds,
                        elapsed_time_seconds=act.elapsed_time_seconds,
                        average_pace_seconds_per_km=act.average_pace_seconds_per_km,
                        average_heart_rate=act.average_heart_rate_bpm,
                        rpe=eff_rpe if eff_rpe is not None and 0 <= eff_rpe <= 10 else None,
                        source=_safe_source(act.provider),
                        association_status=assoc,
                        is_unplanned=is_unplanned,
                        linked_activity_count=len(linked_acts),
                    )
                )
        else:
            raw_rpe = effective_log_rpe(log)
            dist_km = recorded_distance(log.actual_distance_km)
            items.append(
                MobileActivityItem(
                    id=f'log:{log_id}',
                    record_ref=f'workout_log:{log_id}',
                    activity_ref=None,
                    workout_log_id=log_id,
                    planned_workout_id=plan.id if plan else None,
                    date=log_date,
                    start_time_local=None,
                    timezone='Asia/Shanghai',
                    title=log.title or (plan.planned_content if plan else None),
                    training_type=actual_type or (plan.main_type_normalized.value if plan else 'unknown'),
                    planned_training_type=planned_type,
                    distance_km=round(dist_km, 2) if dist_km is not None else None,
                    duration_seconds=log.actual_duration_seconds,
                    moving_time_seconds=log.moving_time_seconds,
                    elapsed_time_seconds=log.elapsed_time_seconds,
                    average_pace_seconds_per_km=log.avg_pace_seconds_per_km,
                    average_heart_rate=log.avg_heart_rate,
                    rpe=raw_rpe if raw_rpe is not None and 0 <= raw_rpe <= 10 else None,
                    source=_safe_source(log.source_type),
                    association_status=assoc,
                    is_unplanned=is_unplanned,
                    linked_activity_count=1,
                )
            )

    # Emit unlinked non-deleted, non-ignored external activities inside the range (never silently hidden).
    for act in ext_in_range:
        if int(act.id) in emitted_act_ids:
            continue
        dist_raw = recorded_distance(act.distance_m)
        dist_km = round(dist_raw / 1000, 2) if dist_raw is not None else None
        act_rpe_val = activity_rpe(act).get('value')
        items.append(
            MobileActivityItem(
                id=f'act:{act.id}',
                record_ref=f'external_activity:{act.id}',
                activity_ref=f'external_activity:{act.id}',
                workout_log_id=None,
                planned_workout_id=act.planned_workout_id,
                date=act.activity_date,
                start_time_local=act.start_time_local.isoformat() if act.start_time_local else None,
                timezone=act.timezone,
                title=act.activity_name,
                training_type=act.activity_type or 'unknown',
                planned_training_type=None,
                distance_km=dist_km,
                duration_seconds=act.duration_seconds,
                moving_time_seconds=act.moving_time_seconds,
                elapsed_time_seconds=act.elapsed_time_seconds,
                average_pace_seconds_per_km=act.average_pace_seconds_per_km,
                average_heart_rate=act.average_heart_rate_bpm,
                rpe=act_rpe_val if isinstance(act_rpe_val, int) and 0 <= act_rpe_val <= 10 else None,
                source=_safe_source(act.provider),
                association_status='needs_review' if act.processing_status == 'needs_review' else 'unlinked_activity',
                is_unplanned=True,
                linked_activity_count=1,
            )
        )

    # Sort: newest date first, within the same day chronologically (morning -> evening / warm-up -> main -> cooldown)
    items.sort(
        key=lambda item: (
            -item.date.toordinal(),
            0 if item.start_time_local else 1,
            item.start_time_local or '',
            item.id,
        )
    )

    distances = [item.distance_km for item in items if item.distance_km is not None]
    unresolved = count_unresolved_activities(db, user_id, resolved_start, resolved_end)
    training_days = len({item.date for item in items})
    planned_completed_sessions = sum(1 for log, plan in log_rows if not (log.is_unplanned or plan is None))
    unplanned_sessions = len(log_rows) - planned_completed_sessions
    summary = MobileActivitiesSummary(
        total_activities=len(items),
        completed_workout_logs=len(log_rows),
        total_distance_km=round(sum(distances), 2) if distances else None,
        unresolved_activity_count=unresolved,
        training_days=training_days,
        planned_completed_sessions=planned_completed_sessions,
        unplanned_sessions=unplanned_sessions,
    )
    return MobileActivitiesRead(
        as_of=today,
        range_start=resolved_start,
        range_end=resolved_end,
        facts_collected_at=collected_at,
        items=items[:limit],
        summary=summary,
    )
