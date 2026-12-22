"""Mobile reads only: no MCP transport, provider calls or persistence."""
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from server.common.exceptions import (
    BadRequestError, ConflictError, ForbiddenError, NotFoundError,
    ServiceUnavailableError, UnauthorizedError,
)
from server.mcp import facts_v2
from server.mcp.errors import McpErrorCode, McpSafeError
from server.schemas.mobile import MobileSeries, MobileSeriesDay, MobileTraining
from server.services.training_fact_policy import recorded_date, recorded_distance
from server.services.training_load_service import _query_logs, count_unresolved_activities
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
