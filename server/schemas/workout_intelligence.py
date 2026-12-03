from typing import Literal

from pydantic import BaseModel, Field


class WorkoutMetric(BaseModel):
    metric_id: str
    value: float | int
    unit: str
    source_refs: list[str]
    method: str
    scope: str
    observed_date: str | None = None
    coverage: int | None = None


class EvaluatedSegment(BaseModel):
    index: int
    role: str
    distance_m: float
    duration_s: float
    pace_s_per_km: float
    heart_rate_bpm: float | None = None


class EvaluatedActivitySummary(BaseModel):
    scope: str
    source_ref: str
    metrics: list[WorkoutMetric]
    limitations: list[str]


class WorkoutEvaluation(BaseModel):
    scope: Literal['SELECTED_ACTIVITY', 'WORKOUT_LOG_SUMMARY']
    source_ref: str
    metrics: list[WorkoutMetric]
    segments: list[EvaluatedSegment]
    limitations: list[str]
    linked_activity_summaries: list[EvaluatedActivitySummary] = Field(default_factory=list)
    basis: Literal['DETERMINISTIC_STORED_FACTS'] = 'DETERMINISTIC_STORED_FACTS'
    plan_record_status: Literal['PLANNED', 'UNPLANNED', 'UNKNOWN']
    actual_structure_type: str
    structure_evidence: str | None = None
    physiological_intensity: Literal['UNKNOWN'] = 'UNKNOWN'


class ComparableSample(BaseModel):
    source_refs: list[str]
    date: str
    distance_km: float
    duration_seconds: float
    average_heart_rate_bpm: float | None
    actual_type_confirmation: str


class ActivityComparison(BaseModel):
    sample_count: int
    samples: list[ComparableSample]
    method: str | None = None
    limitations: list[str]
