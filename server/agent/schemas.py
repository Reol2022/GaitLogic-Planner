from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from server.agent.context_budget import logical_context_chars
from server.agent.enums import AgentIntent, AgentRiskLevel, AgentRunStatus, AgentToolStatus
from server.agent.errors import AgentErrorCode
from server.domain.decision_readiness import DomainReadiness
from server.domain.evidence import EvidenceAssessment, ReflectSummary

MAX_MESSAGE_LENGTH = 4000
MAX_CONVERSATION_ITEMS = 50
MAX_CONVERSATION_ITEM_LENGTH = 2000
MAX_CONVERSATION_CHARS = 12000
MAX_STORED_HISTORY_ITEMS = 512
MAX_STORED_HISTORY_CHARS = 280000
MAX_CONVERSATION_SUMMARY_CHARS = 4800
MAX_CONTEXT_ITEMS = 50
MAX_CONTEXT_JSON_CHARS = 50000
MAX_MODEL_TOOL_CALLS = 50
MAX_NOTICES = 20


class AgentContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AgentConversationMessage(AgentContractModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_CONVERSATION_ITEM_LENGTH)
    occurred_at: datetime | None = None


from server.domain.decision_context import DecisionContext


class AgentRequest(AgentContractModel):
    """Internal request. Authentication code must inject ``user_id``."""

    user_id: int = Field(gt=0)
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    intent: AgentIntent
    conversation_context: list[AgentConversationMessage] = Field(
        default_factory=list,
        max_length=MAX_STORED_HISTORY_ITEMS,
    )
    conversation_summary: str | None = Field(default=None, max_length=MAX_CONVERSATION_SUMMARY_CHARS)
    stored_history: bool = False
    historical_recall: str | None = Field(default=None, max_length=1600)
    decision_context: DecisionContext | None = None
    request_id: UUID = Field(default_factory=uuid4)

    @model_validator(mode="after")
    def validate_conversation_size(self) -> "AgentRequest":
        total = sum(len(item.content) for item in self.conversation_context)
        cap = MAX_STORED_HISTORY_CHARS if self.stored_history else MAX_CONVERSATION_CHARS
        if total > cap or (not self.stored_history and len(self.conversation_context) > MAX_CONVERSATION_ITEMS):
            raise ValueError("conversation context is too large")
        return self

    @classmethod
    def for_authenticated_user(
        cls,
        *,
        user_id: int,
        message: str,
        intent: AgentIntent,
        conversation_context: list[AgentConversationMessage] | None = None,
        conversation_summary: str | None = None,
        stored_history: bool = False,
        historical_recall: str | None = None,
        decision_context: DecisionContext | None = None,
    ) -> "AgentRequest":
        return cls(
            user_id=user_id,
            message=message,
            intent=intent,
            conversation_context=conversation_context or [],
            conversation_summary=conversation_summary,
            stored_history=stored_history,
            historical_recall=historical_recall,
            decision_context=decision_context if stored_history else None,
            request_id=uuid4(),
        )


class AgentNotice(AgentContractModel):
    code: str = Field(min_length=1, max_length=80, pattern=r"^[A-Z0-9_]+$")
    message: str = Field(min_length=1, max_length=300)


class AgentToolDefinition(AgentContractModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9_]*$")
    description: str = Field(min_length=1, max_length=500)
    input_schema: dict[str, JsonValue]
    output_schema: dict[str, JsonValue]
    read_only: bool = True
    requires_confirmation: bool = False
    allowed_intents: list[AgentIntent] = Field(min_length=1, max_length=len(AgentIntent))
    provided_fact_domains: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def validate_unique_intents(self) -> "AgentToolDefinition":
        if len(self.allowed_intents) != len(set(self.allowed_intents)):
            raise ValueError("allowed_intents must be unique")
        return self


class AgentToolInvocation(AgentContractModel):
    tool_call_id: UUID = Field(default_factory=uuid4)
    tool_name: str = Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9_]*$")
    arguments: dict[str, JsonValue] = Field(default_factory=dict)


class AgentToolResult(AgentContractModel):
    tool_call_id: UUID
    tool_name: str
    status: AgentToolStatus
    data: JsonValue | None = None
    safe_error_code: AgentErrorCode | None = None
    warnings: list[AgentNotice] = Field(default_factory=list, max_length=MAX_NOTICES)


class AgentContextSeed(AgentContractModel):
    runner_state: dict[str, JsonValue] | None = None
    runner_state_history: dict[str, JsonValue] | None = None
    recent_training: dict[str, JsonValue] | None = None
    today_workout: dict[str, JsonValue] | None = None
    current_cycle: dict[str, JsonValue] | None = None
    plan_window: dict[str, JsonValue] | None = None
    today_evaluation: dict[str, JsonValue] | None = None
    applicable_rules: list[dict[str, JsonValue]] = Field(
        default_factory=list,
        max_length=MAX_CONTEXT_ITEMS,
    )
    data_quality: dict[str, JsonValue] | None = None
    missing_reasons: dict[str, str] = Field(default_factory=dict, max_length=MAX_CONTEXT_ITEMS)
    limitations: list[AgentNotice] = Field(default_factory=list, max_length=MAX_NOTICES)


class AgentContext(AgentContractModel):
    decision_context: DecisionContext | None = None
    today_review: dict[str, JsonValue] | None = None
    stored_history: bool = False
    historical_recall: str | None = Field(default=None, max_length=1600)
    runner_memory: list[dict[str, JsonValue]] = Field(default_factory=list, max_length=4)
    workout_detail: dict[str, JsonValue] | None = None
    analysis_task: str | None = None
    analysis_profile: dict[str, JsonValue] | None = None
    training_analysis: list[dict[str, JsonValue]] = Field(default_factory=list, max_length=3)
    historical_comparison: dict[str, JsonValue] | None = None
    runner_pace_reference: dict[str, JsonValue] | None = None
    runner_ability: dict[str, JsonValue] | None = None
    request_id: UUID
    user_id: int = Field(gt=0)
    intent: AgentIntent
    current_time: datetime
    timezone: str = Field(min_length=1, max_length=64)
    conversation_context: list[AgentConversationMessage] = Field(
        default_factory=list,
        max_length=MAX_STORED_HISTORY_ITEMS,
    )
    conversation_summary: str | None = Field(default=None, max_length=MAX_CONVERSATION_SUMMARY_CHARS)
    runner_state: dict[str, JsonValue] | None = None
    runner_state_history: dict[str, JsonValue] | None = None
    recent_training: dict[str, JsonValue] | None = None
    today_workout: dict[str, JsonValue] | None = None
    current_cycle: dict[str, JsonValue] | None = None
    plan_window: dict[str, JsonValue] | None = None
    today_evaluation: dict[str, JsonValue] | None = None
    applicable_rules: list[dict[str, JsonValue]] = Field(
        default_factory=list,
        max_length=MAX_CONTEXT_ITEMS,
    )
    data_quality: dict[str, JsonValue] | None = None
    tool_results: list[AgentToolResult] = Field(default_factory=list, max_length=MAX_CONTEXT_ITEMS)
    missing_reasons: dict[str, str] = Field(default_factory=dict, max_length=MAX_CONTEXT_ITEMS)
    limitations: list[AgentNotice] = Field(default_factory=list, max_length=MAX_NOTICES)
    evidence_assessments: list[EvidenceAssessment] = Field(default_factory=list, max_length=30)
    decision_readiness: list[DomainReadiness] = Field(default_factory=list, max_length=30)
    reflect_summary: ReflectSummary = Field(default_factory=ReflectSummary)

    @model_validator(mode="after")
    def validate_context_size(self) -> "AgentContext":
        values = self.model_dump(mode="json")
        if self.stored_history:
            values.pop("conversation_context")
            if sum(len(item.content) for item in self.conversation_context) > MAX_STORED_HISTORY_CHARS:
                raise ValueError("stored conversation context is too large")
        if logical_context_chars(values) > MAX_CONTEXT_JSON_CHARS:
            raise ValueError("agent context is too large")
        if self.current_time.tzinfo is None or self.current_time.utcoffset() is None:
            raise ValueError("current_time must be timezone-aware")
        return self


class AgentTodayRecommendation(AgentContractModel):
    decision: Literal[
        "PROCEED",
        "PROCEED_WITH_CAUTION",
        "CONSIDER_ADJUSTMENT",
        "REST_OR_RECOVERY",
        "UNKNOWN",
    ]
    planned_workout_status: Literal[
        "PLANNED",
        "REST_DAY",
        "NO_PLAN",
        "CYCLE_NOT_ACTIVE",
        "UNKNOWN",
    ]
    headline: str = Field(min_length=1, max_length=300)
    key_evidence: list[str] = Field(default_factory=list, max_length=10)
    data_quality: str = Field(min_length=1, max_length=40)


class AgentKnowledgeReference(AgentContractModel):
    document_id: str = Field(min_length=1, max_length=160)
    title: str = Field(min_length=1, max_length=200)
    section: str = Field(min_length=1, max_length=200)
    source_id: str = Field(min_length=1, max_length=160)
    source_title: str = Field(min_length=1, max_length=300)
    knowledge_version: str = Field(min_length=1, max_length=80)
    evidence_level: str = Field(min_length=1, max_length=40)
    excerpt: str = Field(min_length=1, max_length=600)
    limitations: list[str] = Field(default_factory=list, max_length=20)


class AgentModelOutput(AgentContractModel):
    answer: str | None = Field(default=None, max_length=12000)
    summary: str | None = Field(default=None, max_length=1000)
    intent: AgentIntent
    tool_calls: list[AgentToolInvocation] = Field(
        default_factory=list,
        max_length=MAX_MODEL_TOOL_CALLS,
    )
    risk_level: AgentRiskLevel = AgentRiskLevel.UNKNOWN
    warnings: list[AgentNotice] = Field(default_factory=list, max_length=MAX_NOTICES)
    limitations: list[AgentNotice] = Field(default_factory=list, max_length=MAX_NOTICES)
    used_tool_call_ids: list[UUID] = Field(default_factory=list, max_length=MAX_CONTEXT_ITEMS)
    knowledge_reference_ids: list[str] = Field(default_factory=list, max_length=6)
    today_recommendation: AgentTodayRecommendation | None = None

    @model_validator(mode="after")
    def validate_tool_call_ids(self) -> "AgentModelOutput":
        ids = [item.tool_call_id for item in self.tool_calls]
        if len(ids) != len(set(ids)):
            raise ValueError("tool_call_id must be unique")
        if len(self.used_tool_call_ids) != len(set(self.used_tool_call_ids)):
            raise ValueError("used_tool_call_ids must be unique")
        if len(self.knowledge_reference_ids) != len(set(self.knowledge_reference_ids)):
            raise ValueError("knowledge_reference_ids must be unique")
        if any(
            not item
            or item.strip() != item
            or not item.startswith("knowledge_")
            or not item.removeprefix("knowledge_").isdigit()
            or item.removeprefix("knowledge_").startswith("0")
            for item in self.knowledge_reference_ids
        ):
            raise ValueError("knowledge_reference_ids contains an invalid request-local ID")
        return self


class AgentToolCallSummary(AgentContractModel):
    tool_call_id: UUID
    tool_name: str
    status: AgentToolStatus
    safe_error_code: AgentErrorCode | None = None


class AgentResponse(AgentContractModel):
    request_id: UUID
    status: AgentRunStatus
    intent: AgentIntent
    answer: str | None = None
    summary: str | None = None
    risk_level: AgentRiskLevel
    tool_calls: list[AgentToolCallSummary] = Field(default_factory=list, max_length=MAX_CONTEXT_ITEMS)
    warnings: list[AgentNotice] = Field(default_factory=list, max_length=MAX_NOTICES)
    limitations: list[AgentNotice] = Field(default_factory=list, max_length=MAX_NOTICES)
    knowledge_references: list[AgentKnowledgeReference] = Field(
        default_factory=list,
        max_length=6,
    )
    trace_id: UUID
    today_recommendation: AgentTodayRecommendation | None = None


class AgentValidationResult(AgentContractModel):
    valid: bool
    errors: list[AgentErrorCode] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list, max_length=32)


class AgentLimits(AgentContractModel):
    max_model_calls: int = Field(default=4, ge=1, le=8)
    max_execution_seconds: float = Field(default=150, gt=0, le=1800)
    max_run_input_tokens: int = Field(default=256000, ge=1024, le=2000000)
    max_run_output_tokens: int = Field(default=65536, ge=256, le=524288)
    max_tool_rounds: int = Field(default=3, ge=0, le=7)
    max_tool_calls: int = Field(default=6, ge=0, le=20)
    max_same_tool_calls: int = Field(default=2, ge=1, le=6)
    max_message_length: int = Field(default=MAX_MESSAGE_LENGTH, ge=1, le=12000)
    max_context_items: int = Field(default=MAX_CONTEXT_ITEMS, ge=1, le=200)
    max_context_chars: int = Field(
        default=MAX_CONTEXT_JSON_CHARS,
        ge=5000,
        le=384000,
    )
    max_recent_training_items: int = Field(default=20, ge=1, le=50)
    max_history_items: int = Field(default=7, ge=1, le=14)
    max_evidence_items: int = Field(default=5, ge=1, le=20)
    max_rule_items: int = Field(default=20, ge=1, le=50)
    max_answer_length: int = Field(default=6000, ge=1, le=12000)
    max_reflect_rounds: int = Field(default=1, ge=0, le=2)
