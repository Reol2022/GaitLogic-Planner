"""Queue only bounded activity sync; never contact a provider inline."""
import hashlib
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import select

from planner_core.config import get_settings
from planner_core.database.models import ExternalAccountConnection, ExternalSyncJob, GarminSmartSyncState, McpExplicitSyncGrant, McpOAuthGrant, UserAccount
from server.common.exceptions import BadRequestError, ConflictError
from server.schemas.smart_sync import SyncJobSnapshot
from server.services.feature_access_service import assert_garmin_sync_available
from server.services.garmin_smart_sync_service import _job_receipt


class ExplicitSyncReceipt(BaseModel):
    provider: str = 'garmin'
    scope: str = 'activities'
    submission_status: str
    job: SyncJobSnapshot | None = None
    last_success_at_utc: datetime | None = None
    data_freshness: str
    retry_after_seconds: int | None = None


def request_activity_sync(db, uid, start: date, end: date, key: str, *, grant_row_id=None, clock=None):
    settings = get_settings()
    if not settings.mcp_explicit_sync_enabled or not settings.garmin_smart_sync_enabled:
        raise ConflictError('Activity sync is disabled.', error_code='SYNC_DISABLED')
    if db.get_bind().dialect.name != 'mysql':
        raise ConflictError('Shared sync locking requires MySQL.', error_code='SYNC_UNAVAILABLE')
    if grant_row_id is None or db.scalar(select(McpOAuthGrant.id).where(
            McpOAuthGrant.id == grant_row_id, McpOAuthGrant.user_id == uid, McpOAuthGrant.revoked_at.is_(None))) is None:
        raise ConflictError('A valid OAuth grant is required.', error_code='SYNC_GRANT_REQUIRED')
    now = clock or datetime.now(timezone.utc)
    tz = ZoneInfo('Asia/Shanghai')
    today = now.astimezone(tz).date()
    if not (today-timedelta(days=27) <= start <= end <= today and (end-start).days < 7):
        raise BadRequestError('Specify up to seven dates within the last 28 days.', error_code='INVALID_DATE_RANGE')
    user = db.get(UserAccount, uid)
    if user is None or user.status != 'active':
        raise ConflictError('Activity sync is not available.', error_code='SYNC_UNAVAILABLE')
    assert_garmin_sync_available(db, user)
    connection = db.scalar(select(ExternalAccountConnection).where(ExternalAccountConnection.user_id == uid,
        ExternalAccountConnection.provider == 'garmin', ExternalAccountConnection.status != 'disconnected')
        .with_for_update().execution_options(populate_existing=True))
    if connection is None or connection.status != 'connected':
        raise ConflictError('Connect Garmin or reauthorize before syncing.', error_code='REAUTHENTICATION_REQUIRED')
    if not connection.auto_sync_enabled:
        raise ConflictError('The device owner has disabled background sync.', error_code='BACKGROUND_SYNC_DISABLED')

    now_utc = now.astimezone(timezone.utc).replace(tzinfo=None, microsecond=0)
    start_utc = datetime.combine(start, time.min, tz).astimezone(timezone.utc).replace(tzinfo=None)
    end_utc = datetime.combine(end, time(23, 59, 59), tz).astimezone(timezone.utc).replace(tzinfo=None)
    job_query = select(ExternalSyncJob).where(ExternalSyncJob.connection_id == connection.id,
        ExternalSyncJob.user_id == uid, ExternalSyncJob.provider == 'garmin')
    key_hash = 'mcp-activity-v1:' + hashlib.sha256(key.encode()).hexdigest()
    origin = 'mcp_explicit'

    def receipt(status, job=None, retry=None):
        success = connection.last_successful_sync_at
        return ExplicitSyncReceipt(submission_status=status, job=_job_receipt(job), retry_after_seconds=retry,
            last_success_at_utc=success.replace(tzinfo=timezone.utc) if success else None,
            data_freshness='UNKNOWN' if success is None or success > now_utc else
                           'FRESH' if now_utc-success < timedelta(minutes=15) else 'STALE')

    prior = db.scalar(job_query.where(ExternalSyncJob.idempotency_key == key_hash).with_for_update())
    if prior:
        if (prior.trigger_source != origin or prior.data_scope != 'activities' or prior.requested_start != start_utc
                or prior.requested_end is None):
            raise ConflictError('Request ID was used for another operation.', error_code='REQUEST_ID_REUSED')
        prior_end_date = prior.requested_end.replace(tzinfo=timezone.utc).astimezone(tz).date()
        if prior_end_date != end:
            raise ConflictError('Request ID was used for another window.', error_code='REQUEST_ID_REUSED')
        return receipt('REPLAYED', prior)
    active = db.scalar(job_query.where(ExternalSyncJob.status.in_(['queued', 'running']))
                       .order_by(ExternalSyncJob.id.desc()).limit(1).with_for_update())
    if active is not None:
        return receipt('BUSY', retry=60)
    state = db.scalar(select(GarminSmartSyncState).where(GarminSmartSyncState.connection_id == connection.id,
                      GarminSmartSyncState.user_id == uid).with_for_update())
    last = db.scalar(job_query.where(ExternalSyncJob.trigger_source == origin)
                     .order_by(ExternalSyncJob.id.desc()).limit(1).with_for_update())
    hold_until = max([t for t in [state.next_retry_at if state else None,
        last.created_at+timedelta(minutes=15) if last else None] if t is not None], default=None)
    if hold_until and hold_until > now_utc:
        return receipt('BACKOFF', retry=int((hold_until-now_utc).total_seconds()))
    job = ExternalSyncJob(user_id=uid, connection_id=connection.id, provider='garmin', sync_mode='custom_range',
        data_scope='activities', trigger_source=origin, requested_start=start_utc, requested_end=min(end_utc, now_utc),
        idempotency_key=key_hash, created_at=now_utc, status='queued')
    db.add(job)
    db.flush()
    db.add(McpExplicitSyncGrant(job_id=job.id, grant_row_id=grant_row_id))
    return receipt('QUEUED', job)
