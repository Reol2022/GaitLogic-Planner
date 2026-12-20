"""Versioned, read-only training response observations."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

ResponseType = Literal["long_run_recovery", "threshold_completion", "consecutive_load_fatigue",
                       "weekly_volume_completion", "race_pacing", "workout_type_feedback"]
ResponseStatus = Literal["CANDIDATE", "SUPPORTED", "UNCERTAIN", "INVALIDATED", "STALE"]


class ResponseObservation(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    date: date
    direction: Literal["SUPPORT", "CONTRADICT", "NEUTRAL"]
    evidence_refs: list[str] = Field(min_length=1, max_length=100)
    values: dict[str, float | int | str | None]
    conditions: dict[str, float | int | str | None] = Field(default_factory=dict)


class PersonalResponseHypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hypothesis_type: ResponseType
    statement: str
    status: ResponseStatus
    sample_count: int
    supporting_evidence_refs: list[str]
    contradicting_evidence_refs: list[str]
    observation_window: dict[str, date]
    conditions: dict[str, str | int | float | None]
    limitations: list[str]
    observations: list[ResponseObservation]
    summary_metrics: dict[str, JsonValue] = Field(default_factory=dict)
    last_evaluated_at: datetime
    version: Literal[1] = 1
    evaluation_id: str
    previous_status: ResponseStatus | None = None
    previous_evaluation_id: str | None = None


class TrainingFeedbackLink(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal_ref: str
    version_ref: str
    planned_workout_ref: str
    plan_version: int
    planned_date: date
    planned_distance_km: float | None
    actual_record_ref: str | None
    actual_distance_km: float | None
    distance_difference_km: float | None
    completion_status: str | None
    recovery_ref: str | None
    fatigue_next_day: int | None
    expectation: str | None
    rationale: str | None = None
    original_evidence_refs: list[str] = Field(default_factory=list)
    actual_source: str | None = None
    actual_duration_seconds: int | None = None
    subjective_rpe: int | None = None
    status: Literal["OBSERVED", "AWAITING_OBSERVATION", "VERSION_CHANGED"]
    limitations: list[str]


class PersonalResponseReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["1.0"] = "1.0"
    mode: Literal["SHADOW"] = "SHADOW"
    decision_use_allowed: Literal[False] = False
    as_of: date
    status: Literal["AVAILABLE", "INSUFFICIENT_DATA", "DISABLED"]
    phase_ref: str | None = None
    phase_name: str | None = None
    observation_window: dict[str, date] | None = None
    hypotheses: list[PersonalResponseHypothesis] = Field(default_factory=list)
    feedback_links: list[TrainingFeedbackLink] = Field(default_factory=list)
    suppressed_types: list[ResponseType] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
