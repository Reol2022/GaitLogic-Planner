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
