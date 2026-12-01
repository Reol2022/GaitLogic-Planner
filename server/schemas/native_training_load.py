from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


NativeLoadSource = Literal["garmin_epoc", "coros_native"]


class NativeActivityLoad(BaseModel):
    activity_ref: str
    activity_date: date
    exercise_load: float | None = Field(default=None, ge=0)
    aerobic_effect: float | None = Field(default=None, ge=0, le=5)
    anaerobic_effect: float | None = Field(default=None, ge=0, le=5)
    completeness: Literal["COMPLETE", "PARTIAL"]
    metric_synced_at: dict[str, datetime] = Field(default_factory=dict)


class NativeActivityLoadWindow(BaseModel):
    source: NativeLoadSource
    activity_load_unit: Literal["device_score"] = "device_score"
    scope: Literal["PER_ACTIVITY"] = "PER_ACTIVITY"
    snapshot_status: Literal["NOT_VERIFIED"] = "NOT_VERIFIED"
    status: Literal["AVAILABLE", "NO_DATA", "NOT_ENABLED"]
    start_date: date
    end_date: date
    items: list[NativeActivityLoad] = Field(default_factory=list)
    truncated: bool = False


class NativeDailyLoadSnapshot(BaseModel):
    """Storage/ingestion contract, not populated by the activity adapter."""

    source: NativeLoadSource
    snapshot_date: date
    device_ref: str
    synced_at: datetime
    acute_load: float | None = Field(default=None, ge=0)
    chronic_load: float | None = Field(default=None, ge=0)
    load_ratio: float | None = Field(default=None, ge=0)
    optimal_lower: float | None = Field(default=None, ge=0)
    optimal_upper: float | None = Field(default=None, ge=0)
    low_aerobic: float | None = Field(default=None, ge=0)
    high_aerobic: float | None = Field(default=None, ge=0)
    anaerobic: float | None = Field(default=None, ge=0)
