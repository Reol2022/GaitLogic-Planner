import asyncio
from datetime import datetime, time, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import pytest
from mcp import Client
from sqlalchemy import select, func

from planner_core.config import get_settings
from planner_core.database.models import ExternalAccountConnection, ExternalActivity, ExternalSyncJob, McpOAuthGrant, WorkoutLog
from planner_core.enums import WorkoutStatusNormalized
from server.common.exceptions import ConflictError
from server.mcp.catalog import EXPLICIT_SYNC_SCOPE
from server.mcp.context import McpExecutionContext, McpRequestIdentity
from server.mcp.server import create_mcp_server
from server.services.explicit_sync_service import request_activity_sync
from tests.test_mcp_training_plan_write import lab  # noqa: F401


def test_runner_uses_actual_data_and_never_reads_recovery_without_scope(lab, monkeypatch):
    _, factory, _, future, uid, _, _ = lab
    today = future-timedelta(days=1)
    with factory.begin() as db:
        db.add(WorkoutLog(user_id=uid, activity_date=today, is_unplanned=True,
                         status_normalized=WorkoutStatusNormalized.completed_normal,
                         actual_distance_km=12, actual_duration_seconds=3600))
        connection = ExternalAccountConnection(user_id=uid, provider='garmin')
        db.add(connection)
        db.flush()
        db.add(ExternalActivity(user_id=uid, connection_id=connection.id, external_activity_id='synthetic-native',
                 connector_version='synthetic', provider='garmin', activity_date=today, activity_type='running',
                 start_time_local=datetime.combine(today, time(8)), garmin_training_load=0))
    from server.services import runner_intelligence_service as module
    calls = []
    original = module.read_recovery

    def track(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(module, 'read_recovery', track)

    async def scenario(scopes):
        ctx = McpExecutionContext(identity_provider=lambda: McpRequestIdentity(uid, scopes=frozenset(scopes)),
                                  session_factory=factory)
        async with Client(create_mcp_server(ctx, enable_training_intelligence=True)) as client:
            result = await client.call_tool('get_runner_intelligence', {'as_of': today.isoformat()})
            assert not result.is_error, result
            return result.structured_content['dimensions']

    basic = asyncio.run(scenario({'mcp:read'}))
    assert len(basic) == 8
    assert basic['volume_load']['facts']['distance_km'] == 12
    assert basic['intensity_load']['facts']['recorded_session_rpe_au'] is None
    native = basic['intensity_load']['facts']['native_load_by_source']
    assert native['garmin_epoc']['items'][0]['exercise_load'] == 0
    assert native['coros_native']['status'] == 'NOT_ENABLED' and not native['coros_native']['items']
    assert basic['readiness']['status'] == 'UNKNOWN'
    assert not calls and basic['recovery']['status'] == 'NOT_AUTHORIZED'
    recovery = asyncio.run(scenario({'mcp:read', 'mcp:recovery:read'}))['recovery']
    assert calls == [1] and recovery['status'] == 'UNKNOWN'
    assert recovery['facts']['hrv_baseline_median_ms'] is None


def test_explicit_sync_mysql_queue_only_and_idempotent(lab, monkeypatch):
    engine, factory, _, future, uid, _, _ = lab
    end = future-timedelta(days=1)
    clock = datetime.combine(end, time(10), ZoneInfo('Asia/Shanghai')).astimezone(timezone.utc)
    for name in ('MCP_EXPLICIT_SYNC_ENABLED', 'GARMIN_SMART_SYNC_ENABLED'):
        monkeypatch.setenv(name, 'true')
    monkeypatch.setenv('GARMIN_SYNC_ROLLOUT_MODE', 'all')
    get_settings.cache_clear()
    with factory.begin() as db:
        db.add(ExternalAccountConnection(user_id=uid, provider='garmin', status='connected', auto_sync_enabled=True))
        grant_id = db.scalar(select(McpOAuthGrant.id).where(McpOAuthGrant.user_id == uid))

    async def denied():
        ctx = McpExecutionContext(identity_provider=lambda: McpRequestIdentity(uid), session_factory=factory)
        async with Client(create_mcp_server(ctx, enable_explicit_sync=True)) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert not tools['request_training_sync'].annotations.read_only_hint
            result = await client.call_tool('request_training_sync', dict(provider='garmin', scope='activities',
                start_date=end.isoformat(), end_date=end.isoformat(), client_request_id='verify-key'))
            assert result.is_error and 'INSUFFICIENT_PERMISSION' in str(result.content)

    asyncio.run(denied())
    if engine.dialect.name != 'mysql':
        with pytest.raises(ConflictError, match='requires MySQL'), factory.begin() as db:
            request_activity_sync(db, uid, end, end, 'verify-key', clock=clock)
        return

    def request():
        with factory.begin() as db:
            return request_activity_sync(db, uid, end, end, 'verify-key', grant_row_id=grant_id, clock=clock)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(lambda _: request(), range(2)))
    assert {first.submission_status, second.submission_status} == {'QUEUED', 'REPLAYED'}
    assert first.job.job_id == second.job.job_id and first.job.scope == 'activities'
    assert first.last_success_at_utc is None and first.data_freshness == 'UNKNOWN'
    with factory.begin() as db:
        assert db.scalar(select(func.count()).select_from(ExternalSyncJob)) == 1
        with pytest.raises(ConflictError) as reuse:
            request_activity_sync(db, uid, end-timedelta(days=1), end, 'verify-key', grant_row_id=grant_id, clock=clock)
        assert reuse.value.error_code == 'REQUEST_ID_REUSED'
        assert request_activity_sync(db, uid, end, end, 'other-key', grant_row_id=grant_id, clock=clock).submission_status == 'BUSY'
        db.get(ExternalSyncJob, first.job.job_id).status = 'failed'
    with factory.begin() as db:
        assert request_activity_sync(db, uid, end, end, 'other-key', grant_row_id=grant_id, clock=clock).submission_status == 'BACKOFF'
        db.get(ExternalSyncJob, first.job.job_id).status = 'queued'
        db.get(McpOAuthGrant, grant_id).revoked_at = clock.replace(tzinfo=None)
    from server.services.garmin_smart_sync_service import acquire
    with factory() as db:
        assert acquire(db, first.job.job_id, now=clock.replace(tzinfo=None)) is None
        assert db.get(ExternalSyncJob, first.job.job_id).error_code == 'SYNC_PERMISSION_REVOKED'


def test_v21_oauth_explicit_opt_in(lab, monkeypatch):
    from server.api.routes.mcp_oauth import _consented_scopes

    for flag in ('MCP_EXPLICIT_SYNC_ENABLED', 'GARMIN_SMART_SYNC_ENABLED'):
        monkeypatch.setenv(flag, 'true')
    get_settings.cache_clear()
    params = {'scope': f'mcp:read {EXPLICIT_SYNC_SCOPE}', 'approve': 'yes'}
    assert _consented_scopes(params) is None
    assert EXPLICIT_SYNC_SCOPE in _consented_scopes({**params, 'approve_training_sync': 'yes'})
