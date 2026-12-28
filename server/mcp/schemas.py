"""Strict public response contracts for read-only MCP tools."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator, model_serializer

from server.mcp.errors import McpErrorCode
from server.mcp.catalog import MCP_SERVER_VERSION
from server.schemas.smart_sync import SyncFreshness
from server.schemas.native_training_load import NativeActivityLoadWindow


class McpContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class McpVersionedData(McpContractModel):
    mcp_server_version: str = Field(default=MCP_SERVER_VERSION, max_length=80)


class McpNotice(McpContractModel):
    code: str = Field(min_length=1, max_length=80, pattern=r"^[A-Z0-9_]+$")
    message: str = Field(min_length=1, max_length=300)


class McpError(McpContractModel):
    code: McpErrorCode
    message: str = Field(min_length=1, max_length=160)


class McpDataQuality(McpContractModel):
    level: str = Field(min_length=1, max_length=40)
    completeness: float = Field(ge=0, le=1)
    missing_fields: list[str] = Field(default_factory=list, max_length=30)


class McpEvidence(McpContractModel):
    metric: str = Field(max_length=80)
    value: float | int | str | None = None
    threshold: float | int | str | None = None
    unit: str | None = Field(default=None, max_length=32)
    window: str = Field(max_length=32)
    source: str = Field(max_length=80)
    used: bool


class McpTodayPlan(McpVersionedData):
    data_status: str = Field(min_length=1, max_length=32)
    workout_status: Literal["PLANNED", "REST_DAY", "NO_PLAN", "CYCLE_NOT_ACTIVE", "UNKNOWN"]
    date: date
    training_type: str | None = Field(default=None, max_length=80)
    title: str | None = Field(default=None, max_length=160)
    distance_or_duration_target: str | None = Field(default=None, max_length=160)
    pace_target: str | None = Field(default=None, max_length=160)
    completion_status: str | None = Field(default=None, max_length=80)
    limitations: list[McpNotice] = Field(default_factory=list, max_length=20)


class McpRecentTrainingItem(McpContractModel):
    """Public training fact, deliberately excluding free-text workout reviews."""

    record_ref: str | None = Field(default=None, max_length=80)
    date: date
    training_type: str = Field(max_length=80)
    planned_or_unplanned: str = Field(max_length=32)
    completion_status: str = Field(max_length=80)
    distance_km: float | None = None
    duration_seconds: int | None = None
    average_pace_seconds_per_km: int | None = None
    average_heart_rate: int | None = None
    rpe: int | None = Field(default=None, ge=0, le=10)
    rpe_metadata: dict[str, str | int | None] = Field(default_factory=dict)
    source: str = Field(max_length=32)
    planned_training_type: str | None = Field(default=None, max_length=80)
    actual_training_type: str | None = Field(default=None, max_length=80)
    classification_basis: str | None = Field(default=None, max_length=40)
    actual_type_source: str = 'UNKNOWN'
    actual_type_confirmation: str = 'UNCONFIRMED'
    origin_source: str = Field(default="UNKNOWN", max_length=32)
    record_source: Literal["WORKOUT_LOG"] = "WORKOUT_LOG"
    verification_status: Literal["RECORDED_NOT_INDEPENDENTLY_VERIFIED"] = "RECORDED_NOT_INDEPENDENTLY_VERIFIED"


class McpRecentTrainingSummary(McpContractModel):
    unresolved_activity_count: int = Field(default=0, ge=0)
    total_sessions: int = Field(ge=0)
    total_distance_km: float | None = Field(default=None, ge=0)
    completed_key_sessions: int = Field(ge=0, description='Count based on recorded actual types, not planned types. Zero is not proof of no quality workouts when classification coverage is incomplete.')
    classified_sessions: int | None = Field(default=None, ge=0)
    unclassified_sessions: int | None = Field(default=None, ge=0)
    classification_coverage: float | None = Field(default=None, ge=0, le=1, description='Actual type availability across the full completed-session window; not classification accuracy or physiological confidence.')
    key_session_count_status: Literal['COMPLETE','PARTIAL','UNKNOWN'] = 'UNKNOWN'
    rest_days: int = Field(ge=0)
    session_count_basis: Literal['COMPLETED_WORKOUT_LOGS'] = 'COMPLETED_WORKOUT_LOGS'


class McpTrainingFactIssue(McpContractModel):
    code: str = Field(max_length=80)
    message: str = Field(max_length=300)
    affected_metrics: list[str] = Field(default_factory=list, max_length=20)


class McpRecentTraining(McpVersionedData):
    data_status: str = Field(min_length=1, max_length=32)
    as_of: date
    items: list[McpRecentTrainingItem] = Field(default_factory=list, max_length=20)
    details_complete: bool | None = None
    range_start: date | None = None
    range_end: date | None = None
    fact_issues: list[McpTrainingFactIssue] = Field(default_factory=list, max_length=20)
    summary: McpRecentTrainingSummary
    data_quality: McpDataQuality
    missing_reasons: list[str] = Field(default_factory=list, max_length=20)
    next_cursor: str | None = Field(default=None, max_length=2048)
    summary_scope: Literal["FULL_QUERY_WINDOW"] = "FULL_QUERY_WINDOW"
    planned_rest_days: int | None = Field(default=None, ge=0)


class McpRunnerState(McpVersionedData):
    native_training_load: NativeActivityLoadWindow | None = None
    sync_provenance: SyncFreshness | None = None
    data_status: str = Field(min_length=1, max_length=32)
    as_of_date: date
    overall_state: str = Field(max_length=80)
    risk_level: str = Field(max_length=40)
    data_quality: McpDataQuality
    metrics: dict[str, float | int | str | None]
    evidence: list[McpEvidence] = Field(default_factory=list, max_length=15)
    warnings: list[McpNotice] = Field(default_factory=list, max_length=20)
    limitations: list[McpNotice] = Field(default_factory=list, max_length=20)
    assessment_status: Literal["ASSESSED", "PARTIALLY_ASSESSED", "INSUFFICIENT_DATA"] = "PARTIALLY_ASSESSED"
    missing_evidence: list[str] = Field(default_factory=list, max_length=40)
    training_date_basis: Literal['ACTIVITY_DATE_WITH_PLAN_FALLBACK'] = 'ACTIVITY_DATE_WITH_PLAN_FALLBACK'
    training_window_end: date | None = None
    training_window_start_7d: date | None = None
    training_window_start_28d: date | None = None
    metric_definitions: dict[str, str] = Field(default_factory=dict, max_length=15)
    assessment_scope: Literal['TRAINING_RULES_ONLY'] = 'TRAINING_RULES_ONLY'
    training_load_risk_level: str = Field(default='UNKNOWN', max_length=40)
    recovery_evidence_status: Literal['UNKNOWN', 'PARTIAL'] = 'UNKNOWN'
    risk_interpretation: str = Field(default='Training-rule risk is not medical clearance or proof of adequate recovery.', max_length=200)

    @model_serializer(mode="wrap")
    def omit_unavailable_native_load(self, handler):
        value = handler(self)
        if self.native_training_load is None:
            value.pop("native_training_load", None)
        return value


class _McpToolResult(McpContractModel):
    status: Literal["SUCCEEDED", "FAILED"]
    error: McpError | None = None
    freshness: SyncFreshness | None = None

    @model_serializer(mode='wrap')
    def omit_unused_freshness(self, handler):
        value = handler(self)
        if self.freshness is None:
            value.pop('freshness', None)
        return value

    @model_validator(mode="after")
    def validate_error_state(self) -> "_McpToolResult":
        if self.status == "SUCCEEDED" and self.error is not None:
            raise ValueError("successful result cannot include an error")
        if self.status == "FAILED" and self.error is None:
            raise ValueError("failed result requires a safe error")
        return self


class McpTodayPlanResult(_McpToolResult):
    data: McpTodayPlan | None = None

    @model_validator(mode="after")
    def validate_data(self) -> "McpTodayPlanResult":
        if (self.status == "SUCCEEDED") != (self.data is not None):
            raise ValueError("result data must match status")
        return self


class McpRecentTrainingResult(_McpToolResult):
    data: McpRecentTraining | None = None

    @model_validator(mode="after")
    def validate_data(self) -> "McpRecentTrainingResult":
        if (self.status == "SUCCEEDED") != (self.data is not None):
            raise ValueError("result data must match status")
        return self


class McpRunnerStateResult(_McpToolResult):
    data: McpRunnerState | None = None

    @model_validator(mode="after")
    def validate_data(self) -> "McpRunnerStateResult":
        if (self.status == "SUCCEEDED") != (self.data is not None):
            raise ValueError("result data must match status")
        return self


class McpKnowledgeReference(McpContractModel):
    reference_id: str = Field(pattern=r"^knowledge_[1-9][0-9]*$", max_length=32)
    document_id: str = Field(min_length=1, max_length=160)
    title: str = Field(min_length=1, max_length=200)
    section: str = Field(min_length=1, max_length=200)
    source: str = Field(min_length=1, max_length=300)
    version: str = Field(min_length=1, max_length=80)
    evidence_level: str = Field(min_length=1, max_length=40)
    excerpt: str = Field(min_length=1, max_length=600)
    limitations: list[str] = Field(default_factory=list, max_length=20)


class McpKnowledgeRetrieval(McpVersionedData):
    query_status: Literal["SUCCEEDED", "EMPTY"]
    references: list[McpKnowledgeReference] = Field(default_factory=list, max_length=6)
    limitations: list[str] = Field(default_factory=list, max_length=20)
    # RAG 2.0 optional additive enrichment (defaults keep legacy clients 100% compatible)
    applicability_notes: list[str] = Field(default_factory=list, max_length=12)
    conflict_notices: list[str] = Field(default_factory=list, max_length=12)
    source_metadata: list[dict[str, object]] = Field(default_factory=list, max_length=12)


class McpKnowledgeRetrievalResult(_McpToolResult):
    data: McpKnowledgeRetrieval | None = None

    @model_validator(mode="after")
    def validate_data(self) -> "McpKnowledgeRetrievalResult":
        if (self.status == "SUCCEEDED") != (self.data is not None):
            raise ValueError("result data must match status")
        return self
