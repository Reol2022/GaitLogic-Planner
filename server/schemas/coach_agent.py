from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator
from pydantic_core import PydanticCustomError

from server.agent.enums import AgentIntent, AgentRiskLevel, AgentToolStatus
from server.agent.errors import AgentErrorCode
from server.agent.schemas import (
    AgentContractModel,
    AgentConversationMessage,
    AgentNotice,
    AgentKnowledgeReference,
    AgentTodayRecommendation,
    MAX_CONVERSATION_ITEMS,
    MAX_CONVERSATION_CHARS,
    MAX_CONVERSATION_SUMMARY_CHARS,
    MAX_MESSAGE_LENGTH,
    MAX_STORED_HISTORY_CHARS,
    MAX_STORED_HISTORY_ITEMS,
)


class CoachQueryRequest(AgentContractModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    intent: AgentIntent | None = None
    conversation_context: list[AgentConversationMessage] = Field(
        default_factory=list,
        max_length=MAX_CONVERSATION_ITEMS,
    )
    conversation_summary: str | None = Field(default=None, max_length=MAX_CONVERSATION_SUMMARY_CHARS)

    @model_validator(mode="after")
    def validate_conversation_size(self) -> "CoachQueryRequest":
        if sum(len(item.content) for item in self.conversation_context) > MAX_CONVERSATION_CHARS:
            raise PydanticCustomError(
                "conversation_context_too_large",
                "conversation context is too large",
            )
        return self


from server.domain.decision_context import DecisionContext


class StoredCoachQueryRequest(CoachQueryRequest):
    """Server-built from owner-checked storage; not accepted by /coach/query."""
    conversation_context: list[AgentConversationMessage] = Field(default_factory=list, max_length=MAX_STORED_HISTORY_ITEMS)
    historical_recall: str | None = Field(default=None, max_length=1600)
    decision_context: DecisionContext | None = None

    @model_validator(mode="after")
    def validate_conversation_size(self) -> "StoredCoachQueryRequest":
        if sum(len(item.content) for item in self.conversation_context) > MAX_STORED_HISTORY_CHARS:
            raise ValueError("stored conversation context is too large")
        return self


class CoachToolCallRead(AgentContractModel):
    tool_name: str
    status: AgentToolStatus
    safe_error_code: AgentErrorCode | None = None


class CoachKnowledgeReferenceRead(AgentKnowledgeReference):
    pass


class CoachTrainingFactContextRead(AgentContractModel):
    range_start: date
    range_end: date
    range_label: str = Field(max_length=80)
    as_of: date
    sources: list[str] = Field(default_factory=list, max_length=10)
    gaps: list[str] = Field(default_factory=list, max_length=20)
    issues: list[AgentNotice] = Field(default_factory=list, max_length=20)


from server.schemas.coach_presentation import CoachPresentation
from server.schemas.coaching_decision import CoachingDecision
from server.schemas.personal_training_response import PersonalResponseReport


class CoachQueryResponse(AgentContractModel):
    request_id: UUID
    trace_id: UUID
    status: Literal["SUCCEEDED", "DEGRADED", "VALIDATION_FAILED", "REJECTED", "UNAVAILABLE"]
    intent: AgentIntent
    answer: str | None = None
    summary: str | None = None
    risk_level: AgentRiskLevel
    plan_job_id: int | None = Field(default=None, gt=0)
    plan_needs_input: bool = False
    today_recommendation: AgentTodayRecommendation | None = None
    tool_calls: list[CoachToolCallRead] = Field(default_factory=list, max_length=50)
    warnings: list[AgentNotice] = Field(default_factory=list, max_length=20)
    limitations: list[AgentNotice] = Field(default_factory=list, max_length=20)
    knowledge_references: list[CoachKnowledgeReferenceRead] = Field(
        default_factory=list,
        max_length=6,
    )
    training_fact_context: CoachTrainingFactContextRead | None = None
    provider_status: Literal[
        "SUCCEEDED",
        "DISABLED",
        "UNCONFIGURED",
        "FAILED",
        "NOT_CALLED",
    ]
    generated_at: datetime
    presentation: CoachPresentation | None = None
    decision_context: DecisionContext | None = None
    coaching_decision: CoachingDecision | None = None
    shadow_observation: bool = False
    personal_response_shadow: PersonalResponseReport | None = None
