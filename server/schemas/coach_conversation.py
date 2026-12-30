from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from server.agent.schemas import AgentContractModel
from server.schemas.coach_agent import (
    CoachKnowledgeReferenceRead,
    CoachQueryResponse,
    CoachToolCallRead,
    CoachTrainingFactContextRead,
)

from server.schemas.coach_presentation import CoachPresentation, FollowUpRef
from server.domain.decision_context import DecisionContext
from server.schemas.coaching_decision import CoachingDecision

ConversationStatus = Literal["active", "archived"]
MessageRole = Literal["user", "assistant"]
MessageStatus = Literal["pending", "completed", "failed"]
CoachTurnStage = Literal[
    "QUEUED",
    "CONTEXT_LOADING",
    "FACTS_LOADING",
    "FACTS_READY",
    "GENERATING",
    "VALIDATING",
    "COMPLETED",
    "FAILED",
]


class CoachConversationCreate(AgentContractModel):
    title: str | None = Field(default=None, max_length=160)


class CoachConversationUpdate(AgentContractModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    status: ConversationStatus | None = None


class CoachConversationRead(AgentContractModel):
    id: str
    title: str
    status: ConversationStatus
    created_at: datetime
    updated_at: datetime
    last_message_at: datetime | None = None
    message_count: int = Field(ge=0)
    is_default: bool = False


class CoachProgressItem(AgentContractModel):
    code: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=120)
    count: int | None = Field(default=None, ge=0)


class CoachTurnProgressRead(AgentContractModel):
    stage: CoachTurnStage
    sequence: int = Field(ge=0)
    updated_at: datetime | None = None
    summary: list[CoachProgressItem] = Field(default_factory=list)
    terminal: bool


class CoachMessageRead(AgentContractModel):
    id: str
    role: MessageRole
    content: str | None = None
    status: MessageStatus
    sequence_no: int = Field(ge=1)
    response_kind: str | None = None
    evidence_refs: list[CoachKnowledgeReferenceRead] = Field(default_factory=list)
    proposal_ref: str | None = None
    trace_id: str | None = None
    created_at: datetime
    completed_at: datetime | None = None
    warnings: list[dict[str, str]] = Field(default_factory=list)
    limitations: list[dict[str, str]] = Field(default_factory=list)
    tool_calls: list[CoachToolCallRead] = Field(default_factory=list)
    today_recommendation: dict | None = None
    training_fact_context: CoachTrainingFactContextRead | None = None
    presentation: CoachPresentation | None = None
    plan_job_id: int | None = Field(default=None, gt=0)
    follow_up: FollowUpRef | None = None
    decision_context: DecisionContext | None = None
    coaching_decision: CoachingDecision | None = None
    progress: CoachTurnProgressRead | None = None
    lifecycle: Literal["pending", "running", "cancelling", "cancelled", "completed", "failed"] | None = None


class CoachConversationPage(AgentContractModel):
    items: list[CoachConversationRead]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=50)
    total: int = Field(ge=0)


class CoachMessagePage(AgentContractModel):
    items: list[CoachMessageRead]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total: int = Field(ge=0)


class CoachMessageCursorPage(AgentContractModel):
    items: list[CoachMessageRead]
    next_before: int | None = Field(default=None, ge=1)
    active_turn_id: str | None = None


class CoachHistorySearch(AgentContractModel):
    keyword: str = Field(min_length=2, max_length=80)
    since: datetime | None = None
    until: datetime | None = None
    before: int | None = Field(default=None, ge=1)
    limit: int = Field(default=20, ge=1, le=50)


class CoachContextRef(AgentContractModel):
    kind: Literal["workout", "training_cycle", "weekly_review", "proposal", "adaptive_proposal"]
    id: str = Field(min_length=1, max_length=64)


class CoachConversationMessageCreate(AgentContractModel):
    client_turn_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    message: str = Field(min_length=1, max_length=4000)
    context_ref: CoachContextRef | None = None
    follow_up: FollowUpRef | None = None


class CoachConversationMessageResult(AgentContractModel):
    conversation_id: str
    message_id: str
    status: MessageStatus
    content: str | None = None
    response: CoachQueryResponse | None = None
    lifecycle: Literal["pending", "running", "cancelling", "cancelled", "completed", "failed"] | None = None


class CoachConversationTurnStatusRead(AgentContractModel):
    conversation_id: str
    message_id: str
    message_status: MessageStatus
    client_turn_id: str
    progress: CoachTurnProgressRead
    lifecycle: Literal["pending", "running", "cancelling", "cancelled", "completed", "failed"] | None = None
    remote_stopped: bool | None = None
