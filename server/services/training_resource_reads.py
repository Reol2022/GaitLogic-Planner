"""Bounded read projections for cycle, provider and load consumers."""
from datetime import date
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select

from planner_core.config import get_settings
from planner_core.database.models import TrainingBlock, TrainingCycle
from server.common.exceptions import BadRequestError
from server.integrations.activity_sync.registry import get_provider_registry
from server.services.garmin_sync_service import get_connection_status
from server.services.training_cycle_service import get_training_cycle
from server.services.training_load_service import build_daily_training_loads
from server.services.weekly_review_stats_service import local_today


class CycleSummary(BaseModel):
    cycle_id: int
    name: str
    stored_status: str
    start_date: date | None
    end_date: date | None
    revision: str


class CycleList(BaseModel):
    cycles: list[CycleSummary]
    next_before_id: int | None


class PhaseSummary(BaseModel):
    block_id: int
    phase_name: str | None
    block_name: str
    start_date: date | None
    end_date: date | None
    sort_order: int
    revision: str
    archived: bool = False


class CycleDetail(BaseModel):
    cycle: CycleSummary
    blocks: list[PhaseSummary]
    blocks_truncated: bool
    target_race_name: str | None = None
    target_race_date: date | None = None
    target_result: str | None = None


class ProviderRead(BaseModel):
    key: str
    state: str
    connection_status: str
    manual_sync_supported_by_backend: bool
    incremental_sync_supported_by_backend: bool
    supported_sync_modes: list[str]
    automatic_sync_opt_in: bool | None = None


class ProviderReadList(BaseModel):
    providers: list[ProviderRead]
    mcp_explicit_sync_request_available: bool = False


class SessionLoadDay(BaseModel):
    day: date
    completed_session_count: int
    srpe_recorded_completed_count: int
    recorded_srpe_au: float | None


class TrainingLoadTrend(BaseModel):
    start_date: date
    end_date: date
    source: Literal['GaitLogic'] = 'GaitLogic'
    method: Literal['SUM_OF_RECORDED_SESSION_RPE_TIMES_DURATION_MINUTES'] = 'SUM_OF_RECORDED_SESSION_RPE_TIMES_DURATION_MINUTES'
    items: list[SessionLoadDay]
    limitations: list[str]


def _cycle(cycle):
    from server.services.plan_changes_service import revision
    return CycleSummary(cycle_id=cycle.id, name=cycle.name, stored_status=cycle.status.value,
                        start_date=cycle.actual_start_date or cycle.start_date, end_date=cycle.actual_end_date or cycle.end_date,
                        revision=revision("cycle", cycle))


def list_cycles(db, user_id: int, limit: int = 10, before_id: int | None = None) -> CycleList:
    if not 1 <= limit <= 20 or (before_id is not None and before_id < 1):
        raise BadRequestError('Invalid cycle page.', error_code='INVALID_ARGUMENT')
    query = select(TrainingCycle).where(TrainingCycle.user_id == user_id)
    if before_id is not None:
        query = query.where(TrainingCycle.id < before_id)
    rows = list(db.scalars(query.order_by(TrainingCycle.id.desc()).limit(limit+1)))
    return CycleList(cycles=[_cycle(item) for item in rows[:limit]], next_before_id=rows[limit-1].id if len(rows)>limit else None)


def read_cycle(db, user_id: int, cycle_id: int) -> CycleDetail:
    from server.services.plan_changes_service import revision
    cycle = get_training_cycle(db, cycle_id, user_id)
    rows = list(db.scalars(select(TrainingBlock).where(TrainingBlock.user_id == user_id, TrainingBlock.cycle_id == cycle.id)
                           .order_by(TrainingBlock.sort_order, TrainingBlock.id).limit(33)))
    return CycleDetail(cycle=_cycle(cycle), blocks=[PhaseSummary(block_id=item.id, phase_name=item.phase_name,
            block_name=item.block_name, start_date=item.start_date, end_date=item.end_date, sort_order=item.sort_order,
            revision=revision("phase", item), archived=item.archived)
        for item in rows[:32]], blocks_truncated=len(rows)>32, target_race_name=cycle.target_race_name,
        target_race_date=cycle.target_race_date, target_result=cycle.target_result)


def read_providers(db, user_id: int, *, sync_scope=False) -> ProviderReadList:
    items = []
    for descriptor in get_provider_registry().list_descriptors():
        status = 'NOT_AVAILABLE_FOR_USER_QUERY'
        opted_in = None
        if descriptor.key == 'garmin':
            connection = get_connection_status(db, user_id)
            status = connection.status or ('connected' if connection.connected else 'not_connected')
            opted_in = connection.auto_sync_enabled
        items.append(ProviderRead(key=descriptor.key, state=descriptor.status, connection_status=status,
                                  manual_sync_supported_by_backend=descriptor.capabilities.manual_sync,
                                  incremental_sync_supported_by_backend=descriptor.capabilities.incremental_sync,
                                  supported_sync_modes=descriptor.supported_sync_modes, automatic_sync_opt_in=opted_in))
    settings = get_settings()
    available = (sync_scope and settings.mcp_explicit_sync_enabled and settings.garmin_smart_sync_enabled
                 and db.get_bind().dialect.name == 'mysql'
                 and any(item.key == 'garmin' and item.connection_status == 'connected' and item.automatic_sync_opt_in for item in items))
    if available:
        from planner_core.database.models import UserAccount
        from server.common.exceptions import AppError
        from server.services.feature_access_service import assert_garmin_sync_available
        user = db.get(UserAccount, user_id)
        if user is None or user.status != 'active':
            available = False
        else:
            try:
                assert_garmin_sync_available(db, user)
            except AppError:
                available = False
    return ProviderReadList(providers=items, mcp_explicit_sync_request_available=available)


def read_load_trend(db, user_id: int, start_date: date, end_date: date) -> TrainingLoadTrend:
    if not 0 <= (end_date-start_date).days < 90 or end_date > local_today():
        raise BadRequestError('Load trend requires a non-future 1–90 day window.', error_code='INVALID_ARGUMENT')
    days = build_daily_training_loads(db, user_id, start_date, end_date)
    return TrainingLoadTrend(start_date=start_date, end_date=end_date,
        items=[SessionLoadDay(day=d.load_date, completed_session_count=d.training_session_count,
                             srpe_recorded_completed_count=d.srpe_recorded_completed_count,
                             recorded_srpe_au=d.srpe_load_au if d.srpe_recorded_completed_count else None) for d in days],
        limitations=['SESSION_RPE_MAY_COVER_ONLY_A_SUBSET_OF_COMPLETED_TRAINING', 'NOT_VENDOR_LOAD', 'NOT_READINESS_OR_RECOVERY'])
