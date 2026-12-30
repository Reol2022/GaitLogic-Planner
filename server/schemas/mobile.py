"""REST-only read contracts; shared training DTOs retain their factual limits."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from server.mcp.schemas import McpRecentTraining


class MobileTraining(McpRecentTraining):
    facts_collected_at: datetime
    collection_basis: Literal['STORED_FACTS_READ_NOT_SYNC_PROOF'] = 'STORED_FACTS_READ_NOT_SYNC_PROOF'


class MobileSeriesDay(BaseModel):
    date: date
    distance_km: float | None
    session_count: int = Field(ge=0)
    missing_distance_count: int = Field(ge=0)
    status: Literal['RECORDED_TRAINING', 'NO_RECORDED_TRAINING']


class MobileSeries(BaseModel):
    as_of: date
    range_start: date
    range_end: date
    timezone: Literal['Asia/Shanghai'] = 'Asia/Shanghai'
    facts_collected_at: datetime
    collection_basis: Literal['STORED_FACTS_READ_NOT_SYNC_PROOF'] = 'STORED_FACTS_READ_NOT_SYNC_PROOF'
    items: list[MobileSeriesDay] = Field(max_length=31)
    gaps: list[str]
    unresolved_activity_count: int = Field(ge=0)
    limitations: list[str] = Field(default_factory=lambda: [
        'Completed stored logs only; linked activities are not counted again.',
        'No recorded training is not confirmed rest. Missing distance is not zero.',
        'Collection time is a database read cutoff, not evidence of provider sync or completeness.',
    ])


class MobileActivityItem(BaseModel):
    id: str
    record_ref: str
    activity_ref: str | None = None
    workout_log_id: int | None = None
    planned_workout_id: int | None = None
    date: date
    start_time_local: str | None = None
    timezone: str | None = None
    title: str | None = None
    training_type: str | None = None
    planned_training_type: str | None = None
    distance_km: float | None = None
    duration_seconds: int | None = None
    moving_time_seconds: int | None = None
    elapsed_time_seconds: int | None = None
    average_pace_seconds_per_km: int | None = None
    average_heart_rate: int | None = None
    rpe: int | None = None
    source: str
    association_status: Literal['linked_to_plan', 'unplanned_log', 'unlinked_activity', 'needs_review']
    is_unplanned: bool = False
    linked_activity_count: int = 1


class MobileActivitiesSummary(BaseModel):
    total_activities: int = Field(ge=0)
    completed_workout_logs: int = Field(ge=0)
    total_distance_km: float | None = None
    unresolved_activity_count: int = Field(ge=0)
    training_days: int = Field(default=0, ge=0)
    planned_completed_sessions: int = Field(default=0, ge=0)
    unplanned_sessions: int = Field(default=0, ge=0)


class MobileActivitiesRead(BaseModel):
    as_of: date
    range_start: date
    range_end: date
    timezone: Literal['Asia/Shanghai'] = 'Asia/Shanghai'
    facts_collected_at: datetime
    items: list[MobileActivityItem]
    summary: MobileActivitiesSummary
