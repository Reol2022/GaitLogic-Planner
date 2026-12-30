from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import ceil
from time import perf_counter
import re
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from planner_core.database.models import (
    CoachConversation,
    CoachMessage,
    PlanAdjustmentDraft,
    PlannedWorkout,
    TrainingCycle,
    WeeklyReviewReport,
)
from planner_core.config import get_settings
from server.common.exceptions import BadRequestError, ConflictError, NotFoundError
from server.observability.tracing import NOOP_TRACER, SafeTracer, active_trace_handle
from server.schemas.coach_agent import StoredCoachQueryRequest, CoachQueryResponse
from server.schemas.coach_conversation import (
    CoachConversationCreate,
    CoachConversationMessageCreate,
    CoachConversationMessageResult,
    CoachConversationPage,
    CoachConversationRead,
    CoachConversationTurnStatusRead,
    CoachConversationUpdate,
    CoachMessagePage,
    CoachMessageCursorPage,
    CoachHistorySearch,
    CoachMessageRead,
    CoachProgressItem,
    CoachTurnProgressRead,
)
from server.services.coach_agent_query_service import CoachAgentQueryService
from server.services.conversation_context_builder import ConversationContextBuilder
from server.services.conversation_summary import ConversationSummarizer, ConversationSummary
from server.services.coach_turn_progress import CoachTurnStage, safe_facts_summary, stage_is_terminal
from server.agent.model_contract import model_capabilities
from server.agent.enums import AgentIntent, AgentRiskLevel
from server.agent.turn_io import TurnCancelled, TurnIO, bind_turn_io, check_turn_cancelled
from server.agent.coach_task_classifier import CoachTaskClassifier
from server.agent.coach_analysis_task import is_history_control_message, is_non_owner_training_subject
from server.services.coach_history_recall import compaction_target, history_budget as choose_history_budget, recall_query
from server.agent.schemas import MAX_STORED_HISTORY_ITEMS
from server.model_tasks import coach_intent_model_profile


from server.schemas.coaching_decision import read_coaching_decision
from server.schemas.coach_presentation import read_presentation
from server.domain.decision_context import read_decision, resolve_decision
from server.services.runner_memory_extraction import eligible as memory_statement, extract_after_turn
from server.services.runner_memory import generation as memory_generation
from server.services.coach_presentation import attach_proposal
from server.services.personal_response_presentation import is_shadow_request
from server.services import gilo_training_planner
from planner_core.database.models import TrainingAdjustmentDraft

MAX_TITLE_CHARS = 36
_RECALL = re.compile(r"^(?:请)?(?:回查对话|搜索历史对话)[：:]\s*(.{2,80})$", re.S)


class CoachConversationService:
    """Persistent, user-isolated orchestration around the existing read-only Coach."""

    def __init__(
        self,
        db: Session,
        *,
        coach_service_factory=CoachAgentQueryService,
        context_builder: ConversationContextBuilder | None = None,
        summarizer: ConversationSummarizer | None = None,
        tracer: SafeTracer | None = None,
        now=None,
    ) -> None:
        self.db = db
        self.coach_service_factory = coach_service_factory
        settings = get_settings()
        self.settings = settings
        self.adaptive_context = context_builder is None
        self.context_builder = context_builder or ConversationContextBuilder(
            max_messages=MAX_STORED_HISTORY_ITEMS,
            token_budget=settings.coach_conversation_history_token_budget,
            summary_token_budget=settings.coach_conversation_summary_token_budget,
            raw_first=True,
        )
        self.summarizer = summarizer or ConversationSummarizer()
        self.processing_timeout = timedelta(
            seconds=settings.coach_conversation_turn_timeout_seconds
        )
        self.tracer = tracer or NOOP_TRACER
        self.now = now or (lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    def create(self, *, user_id: int, payload: CoachConversationCreate) -> CoachConversationRead:
        title = (payload.title or "新对话").strip() or "新对话"
        conversation = CoachConversation(user_id=user_id, title=title, status="active")
        self.db.add(conversation)
        self.db.commit()
        self.db.refresh(conversation)
        return self._conversation_read(conversation, message_count=0)

    def get_or_create_default(self, *, user_id: int) -> CoachConversationRead:
        lookup = select(CoachConversation).where(
            CoachConversation.user_id == user_id, CoachConversation.default_owner_id == user_id,
        )
        conversation = self.db.scalar(lookup)
        if conversation is None:
            conversation = CoachConversation(user_id=user_id, default_owner_id=user_id, title="持续教练对话")
            self.db.add(conversation)
            try:
                self.db.commit()
            except IntegrityError:
                self.db.rollback()
                conversation = self.db.scalar(lookup)
                if conversation is None:
                    raise
        return self.get(user_id=user_id, conversation_id=conversation.public_id)

    def list(
        self, *, user_id: int, page: int, page_size: int, status: str | None = None
    ) -> CoachConversationPage:
        stmt = select(CoachConversation).where(CoachConversation.user_id == user_id)
        count_stmt = select(func.count()).select_from(CoachConversation).where(CoachConversation.user_id == user_id)
        if status:
            stmt = stmt.where(CoachConversation.status == status)
            count_stmt = count_stmt.where(CoachConversation.status == status)
        total = int(self.db.scalar(count_stmt) or 0)
        conversations = list(
            self.db.scalars(
                stmt.order_by(CoachConversation.last_message_at.desc(), CoachConversation.updated_at.desc(), CoachConversation.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        ids = [item.id for item in conversations]
        counts: dict[int, int] = {}
        if ids:
            counts = dict(
                self.db.execute(
                    select(CoachMessage.conversation_id, func.count())
                    .where(CoachMessage.conversation_id.in_(ids), self._visible())
                    .group_by(CoachMessage.conversation_id)
                ).all()
            )
        return CoachConversationPage(
            items=[self._conversation_read(item, message_count=int(counts.get(item.id, 0))) for item in conversations],
            page=page,
            page_size=page_size,
            total=total,
        )

    def get(self, *, user_id: int, conversation_id: str) -> CoachConversationRead:
        conversation = self._get_conversation(user_id=user_id, public_id=conversation_id)
        count = int(self.db.scalar(select(func.count()).select_from(CoachMessage).where(CoachMessage.conversation_id == conversation.id, self._visible())) or 0)
        return self._conversation_read(conversation, message_count=count)

    def update(
        self, *, user_id: int, conversation_id: str, payload: CoachConversationUpdate
    ) -> CoachConversationRead:
        conversation = self._get_conversation(user_id=user_id, public_id=conversation_id, lock=True)
        if payload.title is not None:
            conversation.title = payload.title.strip()
        if payload.status is not None:
            if conversation.default_owner_id is not None and payload.status != "active":
                raise BadRequestError("The default Coach conversation cannot be archived.")
            conversation.status = payload.status
        self.db.commit()
        self.db.refresh(conversation)
        count = int(self.db.scalar(select(func.count()).select_from(CoachMessage).where(CoachMessage.conversation_id == conversation.id)) or 0)
        return self._conversation_read(conversation, message_count=count)

    def delete(self, *, user_id: int, conversation_id: str) -> None:
        conversation = self._get_conversation(user_id=user_id, public_id=conversation_id, lock=True)
        self.db.delete(conversation)
        self.db.commit()

    def cancel_turn(self, *, user_id: int, conversation_id: str, client_turn_id: str) -> CoachConversationTurnStatusRead:
        conversation = self._get_conversation(user_id=user_id, public_id=conversation_id, lock=True)
        if conversation.processing_turn_id == client_turn_id:
            self._expire_stale_turn(conversation=conversation, now=self.now(), error_code="COACH_TURN_CANCELLED")
            self.db.commit()
        return self.get_turn_status(user_id=user_id, conversation_id=conversation_id, client_turn_id=client_turn_id)

    def erase_message(self, *, user_id: int, conversation_id: str, message_id: str) -> None:
        conversation = self._get_conversation(user_id=user_id, public_id=conversation_id, lock=True)
        if conversation.processing_turn_id:
            if not self._is_stale_processing(conversation, self.now()):
                raise ConflictError("Stop the active answer before deleting a message.")
            self._expire_stale_turn(conversation=conversation, now=self.now())
        match = self.db.scalar(select(CoachMessage).where(
            CoachMessage.conversation_id == conversation.id, CoachMessage.public_id == message_id, self._visible(),
        ))
        if match is None:
            raise NotFoundError("Coach conversation message not found.")
        user_message_id = match.id if match.role == "user" else match.reply_to_message_id
        for row in self.db.scalars(select(CoachMessage).where(
            CoachMessage.conversation_id == conversation.id,
            or_(CoachMessage.id == match.id, CoachMessage.id == user_message_id,
                CoachMessage.reply_to_message_id == user_message_id if user_message_id is not None else False,
                CoachMessage.response_kind == "HISTORICAL_QUOTE"),
        )):
            # Keep only the tombstone and sequence/idempotency keys.
            row.content = row.response_metadata_json = row.evidence_refs_json = row.progress_summary_json = None
            row.trace_id = row.proposal_ref = None
            row.status = "failed"
            row.response_kind = "DELETED"
            row.progress_stage = CoachTurnStage.FAILED.value
        conversation.context_summary_json = None
        conversation.context_summary_version = 0
        conversation.context_summary_through_sequence = 0
        conversation.context_summary_status = "IDLE"
        conversation.context_summary_lease_id = conversation.context_summary_started_at = None
        conversation.context_summary_updated_at = None
        self.db.commit()

    @staticmethod
    def _visible():
        return or_(CoachMessage.response_kind.is_(None), CoachMessage.response_kind != "DELETED")

    def list_messages(
        self, *, user_id: int, conversation_id: str, page: int, page_size: int
    ) -> CoachMessagePage:
        conversation = self._get_conversation(user_id=user_id, public_id=conversation_id)
        if self._is_stale_processing(conversation, self.now()):
            self._reconcile_stale_turn(conversation_id=conversation.id)
            conversation = self._get_conversation(user_id=user_id, public_id=conversation_id)
        total = int(self.db.scalar(select(func.count()).select_from(CoachMessage).where(
            CoachMessage.conversation_id == conversation.id, self._visible()
        )) or 0)
        page_count = ceil(total / page_size) if total else 0
        # Chat clients need the newest bounded window first. Items within each
        # page remain chronological, so older pages can be prepended safely.
        offset = max(total - page * page_size, 0)
        messages = []
        if page <= page_count:
            messages = list(
                self.db.scalars(
                    select(CoachMessage)
                    .where(CoachMessage.conversation_id == conversation.id, self._visible())
                    .order_by(CoachMessage.sequence_no)
                    .offset(offset)
                    .limit(page_size)
                )
            )
        return CoachMessagePage(
            items=[self._message_read(item) for item in messages],
            page=page,
            page_size=page_size,
            total=total,
        )

    def cursor_messages(self, *, user_id: int, conversation_id: str, limit: int, before: int | None) -> CoachMessageCursorPage:
        conversation = self._get_conversation(user_id=user_id, public_id=conversation_id)
        if self._is_stale_processing(conversation, self.now()):
            self._reconcile_stale_turn(conversation_id=conversation.id)
            conversation = self._get_conversation(user_id=user_id, public_id=conversation_id)
        query = select(CoachMessage).where(CoachMessage.conversation_id == conversation.id, self._visible())
        page = self._cursor_page(query, before=before, limit=limit, chronological=True)
        if before is None and conversation.processing_turn_id and not self._is_stale_processing(conversation, self.now()):
            return page.model_copy(update={"active_turn_id": conversation.processing_turn_id})
        return page

    def search_history(self, *, user_id: int, conversation_id: str, payload: CoachHistorySearch) -> CoachMessageCursorPage:
        conversation = self._get_conversation(user_id=user_id, public_id=conversation_id)
        keyword = payload.keyword.strip()
        if len(keyword) < 2:
            raise BadRequestError("A history search needs at least two characters.")
        def utc(value):
            return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value
        start = utc(payload.since) if payload.since else None
        end = utc(payload.until) if payload.until else None
        if start is not None and end is not None and start >= end:
            raise BadRequestError("The history search range is invalid.")
        query = select(CoachMessage).where(
            CoachMessage.conversation_id == conversation.id,
            CoachMessage.status == "completed",
            or_(CoachMessage.response_kind.is_(None), CoachMessage.response_kind != "HISTORICAL_QUOTE"),
            CoachMessage.content.contains(keyword, autoescape=True),
        )
        if start is not None:
            query = query.where(CoachMessage.completed_at >= start)
        if end is not None:
            query = query.where(CoachMessage.completed_at < end)
        return self._cursor_page(query, before=payload.before, limit=payload.limit, chronological=False)

    def around_message(self, *, user_id: int, conversation_id: str, message_id: str) -> CoachMessageCursorPage:
        conversation = self._get_conversation(user_id=user_id, public_id=conversation_id)
        base = select(CoachMessage).where(CoachMessage.conversation_id == conversation.id, self._visible())
        anchor = self.db.scalar(base.where(CoachMessage.public_id == message_id))
        if anchor is None:
            raise NotFoundError("Coach conversation message not found.")
        nearby = list(self.db.scalars(
            base.where(CoachMessage.sequence_no > anchor.sequence_no).order_by(CoachMessage.sequence_no).limit(5)
        ))
        page = self._cursor_page(base, before=anchor.sequence_no + 1, limit=6, chronological=True)
        return page.model_copy(update={"items": [*page.items, *(self._message_read(row) for row in nearby)]})

    def _cursor_page(self, query, *, before, limit, chronological):
        if before is not None:
            query = query.where(CoachMessage.sequence_no < before)
        rows = list(self.db.scalars(query.order_by(CoachMessage.sequence_no.desc()).limit(limit + 1)))
        next_before = rows[limit - 1].sequence_no if len(rows) > limit else None
        page = rows[:limit]
        if chronological:
            page.reverse()
        return CoachMessageCursorPage(items=[self._message_read(item) for item in page], next_before=next_before)

    def get_turn_status(
        self, *, user_id: int, conversation_id: str, client_turn_id: str
    ) -> CoachConversationTurnStatusRead:
        """Read a stored turn snapshot, reconciling genuinely expired or orphaned placeholders."""
        conversation = self._get_conversation(user_id=user_id, public_id=conversation_id)
        user_message = self.db.scalar(
            select(CoachMessage).where(
                CoachMessage.conversation_id == conversation.id,
                CoachMessage.client_turn_id == client_turn_id,
                CoachMessage.role == "user",
            )
        )
        if user_message is None or user_message.response_kind == "DELETED":
            raise NotFoundError("Coach conversation turn not found.")
        assistant_message = self.db.scalar(
            select(CoachMessage)
            .where(CoachMessage.reply_to_message_id == user_message.id)
            .order_by(CoachMessage.sequence_no.desc())
        )
        if assistant_message is None:
            raise NotFoundError("Coach conversation turn not found.")
        if assistant_message.status == "pending":
            now = self.now()
            if conversation.processing_turn_id == client_turn_id and self._is_stale_processing(conversation, now):
                self._reconcile_stale_turn(conversation_id=conversation.id)
                self.db.expire_all()
                assistant_message = self.db.get(CoachMessage, assistant_message.id)
            elif conversation.processing_turn_id != client_turn_id:
                locked_conv = self.db.scalar(
                    select(CoachConversation)
                    .where(CoachConversation.id == conversation.id)
                    .with_for_update()
                )
                locked_msg = self.db.scalar(
                    select(CoachMessage)
                    .where(CoachMessage.id == assistant_message.id)
                    .with_for_update()
                )
                if (
                    locked_conv is not None
                    and locked_msg is not None
                    and locked_msg.status == "pending"
                    and locked_conv.processing_turn_id != client_turn_id
                ):
                    now = self.now()
                    locked_msg.status = "failed"
                    locked_msg.response_kind = "INTERRUPTED"
                    locked_msg.response_metadata_json = {"error_code": "COACH_TURN_LEASE_EXPIRED"}
                    locked_msg.completed_at = now
                    locked_msg.progress_stage = CoachTurnStage.FAILED.value
                    locked_msg.progress_sequence = int(locked_msg.progress_sequence or 0) + 1
                    locked_msg.progress_updated_at = now
                    self.db.commit()
                    self.db.refresh(locked_msg)
                    assistant_message = locked_msg
                else:
                    self.db.rollback()
                    self.db.expire_all()
                    assistant_message = self.db.get(CoachMessage, assistant_message.id)
            if assistant_message is None:
                raise NotFoundError("Coach conversation turn not found.")
        return CoachConversationTurnStatusRead(
            conversation_id=conversation_id,
            message_id=assistant_message.public_id,
            message_status=assistant_message.status,
            client_turn_id=client_turn_id,
            progress=self._progress_read(assistant_message),
            lifecycle=self._lifecycle(assistant_message),
        )

    def send_message(
        self,
        *,
        user_id: int,
        conversation_id: str,
        payload: CoachConversationMessageCreate,
        schedule_summary=None,
        emit=None,
        disconnected=None,
    ) -> CoachConversationMessageResult:
        self._verify_context_ref(user_id=user_id, context_ref=payload.context_ref)
        handle = active_trace_handle() or self.tracer.start_trace()
        with self.tracer.span(
            handle,
            component="conversation",
            operation="message.submit",
            metadata={"conversation_status": "active", "message_role": "user"},
            root=active_trace_handle() is None,
        ) as span:
            user_message, assistant_message, replay, lease_id = self._reserve_turn(
                user_id=user_id, conversation_id=conversation_id, payload=payload
            )
            if replay:
                return self._result_from_message(conversation_id, assistant_message)
            send_event = emit or (lambda *_: None)
            bind = self.db.get_bind()
            row_id = user_message.conversation_id
            last_check = -1.0
            lease_active = True

            def cancelled():
                nonlocal last_check, lease_active
                if disconnected and disconnected():
                    return True
                now = perf_counter()
                if now - last_check >= .35:
                    with Session(bind=bind) as probe:
                        lease_active = probe.scalar(select(CoachConversation.id).where(
                            CoachConversation.id == row_id,
                            CoachConversation.processing_lease_id == lease_id,
                        )) is not None
                    last_check = now
                return not lease_active

            try:
                send_event("stage", {"stage": "CONTEXT_LOADING"})
                self._update_turn_progress(
                    assistant_message_id=assistant_message.id,
                    client_turn_id=payload.client_turn_id,
                    lease_id=lease_id,
                    stage=CoachTurnStage.CONTEXT_LOADING,
                )
                conversation = self.db.get(CoachConversation, user_message.conversation_id)
                if conversation is None:
                    raise NotFoundError("Conversation was deleted before context could be built.")
                existing_summary = ConversationSummary.from_json(conversation.context_summary_json)
                query = select(CoachMessage).where(
                    CoachMessage.conversation_id == user_message.conversation_id,
                    CoachMessage.sequence_no < user_message.sequence_no,
                    CoachMessage.status == "completed",
                    or_(CoachMessage.response_kind.is_(None), CoachMessage.response_kind.notin_(("HISTORICAL_QUOTE", "SHADOW_OBSERVATION"))),
                )
                if self.adaptive_context:
                    rows = list(self.db.scalars(query.order_by(CoachMessage.sequence_no.desc()).limit(MAX_STORED_HISTORY_ITEMS + 1)))
                    history = list(reversed(rows))
                    intent = CoachTaskClassifier.classify(user_message.content or "")
                    profile = coach_intent_model_profile(self.settings, intent)
                    capabilities = model_capabilities(self.settings, profile.model)
                    history_budget = choose_history_budget(self.settings, capabilities, profile.max_output_tokens, user_message.content or "")
                else:
                    history = list(self.db.scalars(query.where(
                        CoachMessage.sequence_no > existing_summary.through_sequence
                    ).order_by(CoachMessage.sequence_no)))
                    history_budget = None
                with self.tracer.span(
                    handle,
                    component="conversation",
                    operation="context.build",
                    metadata={"message_count_bucket": self._bucket(len(history))},
                ) as context_span:
                    working_history = history
                    if self.settings.runner_memory_enabled:
                        suppressed={row.id for row in history if row.role=="user" and
                            ((row.response_metadata_json or {}).get("memory_statement") or memory_statement(row.content or ""))}
                        working_history=[row for row in history if row.id not in suppressed and row.reply_to_message_id not in suppressed]
                    context = self.context_builder.build(
                        working_history,
                        summary_content=existing_summary.render() if existing_summary.version else None,
                        summary_through=existing_summary.through_sequence,
                        token_budget=history_budget,
                    )
                    summary_generated = False
                    summary_failed = False
                    if self.adaptive_context and schedule_summary:
                        through = compaction_target(history, budget=history_budget,
                                                    fraction=self.settings.coach_history_compaction_fraction,
                                                    covered=existing_summary.through_sequence)
                        if through is not None:
                            schedule_summary(refresh_conversation_summary, self.db.get_bind(), user_message.conversation_id, through)
                    elif not self.adaptive_context and context.omitted_messages:
                        refreshed_summary, summary_generated, summary_failed = self._refresh_context_summary(
                            conversation_id=user_message.conversation_id,
                            messages=context.omitted_messages,
                        )
                        context = self.context_builder.build(
                            working_history,
                            summary_content=refreshed_summary.render()
                            if refreshed_summary.version
                            else None,
                        )
                    context_span.add_metadata(
                        context_token_count=context.total_estimated_tokens,
                        conversation_recent_message_count=len(context.messages),
                        conversation_recent_token_count=context.estimated_tokens,
                        conversation_summary_used=bool(context.summary_content),
                        conversation_summary_token_count=context.summary_estimated_tokens,
                        conversation_summary_generated=summary_generated,
                        conversation_summary_failed=summary_failed,
                    )
                with self.tracer.span(handle, component="conversation", operation="coach.execute"):
                    recall = recall_query(user_message.content or "", self.now())
                    quotes = self._historical_quotes(
                        conversation.id, (context.first_sequence or user_message.sequence_no) if recall.compare_current else user_message.sequence_no,
                        recall,
                    ) if recall else []
                    if recall and recall.compare_current and not quotes:
                        quotes = self._historical_quotes(conversation.id, user_message.sequence_no, recall)
                    coach_payload = StoredCoachQueryRequest(
                        message=user_message.content or "",
                        intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS if recall and recall.compare_current else None,
                        conversation_context=context.messages,
                        conversation_summary=context.summary_content,
                        historical_recall="\n".join(quotes) if recall and recall.compare_current and quotes else None,
                        decision_context=read_decision((user_message.response_metadata_json or {}).get("decision_context"),
                            self._decision_now()),

                    )
                    def progress_callback(stage, results=None):
                        summary = safe_facts_summary(results or []) if stage == CoachTurnStage.FACTS_READY.value else None
                        changed = self._update_turn_progress(
                            assistant_message_id=assistant_message.id, client_turn_id=payload.client_turn_id,
                            lease_id=lease_id, stage=CoachTurnStage(stage), summary=summary,
                        )
                        if changed:
                            send_event("stage", {"stage": stage, "summary": summary or []})
                    coach_service = self.coach_service_factory(self.db, tracer=self.tracer)
                    try:
                        local_response = self._local_history_response(user_id, conversation_id, coach_payload.message)
                        if local_response is None and recall and not recall.compare_current:
                            local_response = self._local_quote_response(
                                "以下仅是本话题的历史讨论，不是当前训练事实：\n" + "\n".join(quotes)
                                if quotes else "在本话题指定时间内没找到相关历史讨论。"
                            )
                        response = local_response
                        if local_response is None:
                            with bind_turn_io(TurnIO(native_stream=emit is not None, cancelled=cancelled, emit=send_event)):
                                check_turn_cancelled()
                                response = self._try_training_plan(
                                    user_id=user_id, message=user_message, history=history,
                                )
                                if response is None:
                                    response = coach_service.query(
                                        user_id=user_id, payload=coach_payload, progress_callback=progress_callback,
                                    )
                                check_turn_cancelled()
                    except TypeError as exc:
                        # Keep third-party/offline test adapters written before
                        # v1.2.5 compatible; the production service always
                        # accepts the callback. Do not swallow unrelated errors.
                        if "progress_callback" not in str(exc):
                            raise
                        response = coach_service.query(user_id=user_id, payload=coach_payload)
                if response.status in {"SUCCEEDED", "DEGRADED"} and response.answer and response.answer.strip():
                    proposal_ref=response.decision_context.current_proposal_ref if response.decision_context and not response.shadow_observation else None
                    if not response.shadow_observation and not proposal_ref and payload.context_ref and payload.context_ref.kind=="adaptive_proposal":
                        proposal_ref=f"adaptive_proposal:{payload.context_ref.id}"
                    if proposal_ref and re.fullmatch(r"adaptive_proposal:[1-9][0-9]{0,17}",proposal_ref):
                        proposal = self.db.scalar(select(TrainingAdjustmentDraft).where(
                            TrainingAdjustmentDraft.id == int(proposal_ref.split(":")[1]),
                            TrainingAdjustmentDraft.user_id == user_id,
                        ).execution_options(populate_existing=True))
                        response.presentation = attach_proposal(response.presentation, proposal, user_id)
                        if (response.coaching_decision and proposal and response.presentation
                                and any(action.proposal_id == proposal.id for action in response.presentation.actions)):
                            response.coaching_decision=response.coaching_decision.model_copy(update={"proposal_ref":proposal_ref})
                        if response.decision_context:
                            if proposal is None or proposal.status!="pending_approval" or proposal.applied_at or not (response.presentation and any(action.proposal_id == proposal.id for action in response.presentation.actions)):
                                response.decision_context=response.decision_context.model_copy(update={
                                    "current_proposal_ref":None,"plan_version":None,
                                    "unresolved_questions":["原草案已不可用，请重新核对正式计划。"]})
                            else:
                                changes=(proposal.adjustment_json or {}).get("changes") or []
                                base=changes[0].get("base_plan_version") if len(changes)==1 and isinstance(changes[0],dict) else None
                                if type(base) is int and base>0:
                                    response.decision_context=response.decision_context.model_copy(update={"plan_version":base})
                    finalized = self._complete_turn(
                        assistant_message_id=assistant_message.id,
                        client_turn_id=payload.client_turn_id,
                        lease_id=lease_id,
                        response=response,
                        response_kind=("HISTORICAL_QUOTE" if local_response is not None else
                                       "SHADOW_OBSERVATION" if response.shadow_observation else None),
                    )
                else:
                    finalized = self._fail_turn(
                        assistant_message_id=assistant_message.id,
                        client_turn_id=payload.client_turn_id,
                        lease_id=lease_id,
                        response=response,
                    )
                    span.set_status("FAILED", error_code="COACH_RESPONSE_UNAVAILABLE")
                self.db.expire_all()
                fresh = self.db.get(CoachMessage, assistant_message.id)
                if fresh is None:
                    raise NotFoundError("Conversation was deleted before the response could be saved.")
                if not finalized:
                    span.set_status("FAILED", error_code="CONVERSATION_TURN_SUPERSEDED")
                elif (fresh.status == "completed" and not response.shadow_observation and schedule_summary is not None
                      and response.intent != AgentIntent.TRAINING_PLAN_DRAFT):
                    epoch=(user_message.response_metadata_json or {}).get("memory_generation")
                    if self.settings.runner_memory_enabled and type(epoch) is int:
                        schedule_summary(extract_after_turn,bind,user_id,user_message.public_id,
                            self._decision_now().date(),epoch,self.settings)
                return self._result_from_message(conversation_id, fresh)
            except TurnCancelled:
                self.db.rollback()
                active = self.db.scalar(select(CoachConversation).where(CoachConversation.id == row_id).with_for_update())
                if active is not None and active.processing_lease_id == lease_id:
                    self._expire_stale_turn(conversation=active, now=self.now(), error_code="COACH_TURN_CANCELLED")
                    self.db.commit()
                else:
                    self.db.rollback()
                self.db.expire_all()
                fresh = self.db.get(CoachMessage, assistant_message.id)
                if fresh is None:
                    raise NotFoundError("Coach conversation was deleted.")
                return self._result_from_message(conversation_id, fresh)
            except Exception:
                self._fail_turn(
                    assistant_message_id=assistant_message.id,
                    client_turn_id=payload.client_turn_id,
                    lease_id=lease_id,
                    response=None,
                )
                span.set_status("FAILED", error_code="CONVERSATION_EXECUTION_FAILED")
                raise

    def _try_training_plan(self, *, user_id: int, message: CoachMessage, history: list[CoachMessage]) -> CoachQueryResponse | None:
        if not (self.settings.coach_agent_enabled and self.settings.gilo_training_planner_enabled):
            return None
        text = message.content or ""
        if is_shadow_request(text):
            return None
        creating_plan = gilo_training_planner.is_full_plan_request(text)
        if not creating_plan and gilo_training_planner.is_planning_action(text):
            recent_job_id = next((
                metadata["plan_job_id"]
                for row in reversed(history)
                if row.role == "assistant"
                and (metadata := row.response_metadata_json or {}).get("intent") == AgentIntent.TRAINING_PLAN_DRAFT.value
                and type(metadata.get("plan_job_id")) is int
            ), None)
            return gilo_training_planner.act_on_plan(
                self.db, user_id, text, now=self._decision_now(),
                coach_message_id=message.public_id, recent_job_id=recent_job_id,
            )
        parts = [text]
        if not creating_plan:
            if not gilo_training_planner.is_planning_detail(text):
                return None
            # A normal answer or a missing/deleted turn closes the clarification chain.
            next_sequence = message.sequence_no
            for index in range(len(history) - 1, 0, -2):
                assistant, question = history[index], history[index - 1]
                if (assistant.role != "assistant" or question.role != "user"
                        or assistant.reply_to_message_id != question.id
                        or assistant.sequence_no + 1 != next_sequence
                        or question.sequence_no + 1 != assistant.sequence_no
                        or not (assistant.response_metadata_json or {}).get("plan_needs_input")):
                    return None
                parts.append(question.content or "")
                next_sequence = question.sequence_no
                if gilo_training_planner.is_full_plan_request(parts[-1]):
                    break
            else:
                return None
        return gilo_training_planner.submit_from_conversation(
            self.db, user_id, "。".join(reversed(parts)), now=self._decision_now(),
            coach_message_id=message.public_id, use_memory=self.settings.runner_memory_enabled,
        )

    def _local_history_response(self, user_id: int, conversation_id: str, message: str) -> CoachQueryResponse | None:
        match = _RECALL.fullmatch(message.strip())
        if match and len(match[1].strip()) >= 2:
            # Exclude the current request itself; it contains the search term.
            conversation = self._get_conversation(user_id=user_id, public_id=conversation_id)
            pending_sequence = self.db.scalar(select(func.max(CoachMessage.sequence_no)).where(
                CoachMessage.conversation_id == conversation.id, CoachMessage.role == "user",
            ))
            page = self.search_history(user_id=user_id, conversation_id=conversation_id,
                                       payload=CoachHistorySearch(keyword=match[1], before=pending_sequence, limit=3))
            lines = [
                f"· {row.completed_at:%Y-%m-%d} UTC 原话：{(row.content or '')[:300]}"
                if row.completed_at else f"· 日期时区未核实，原话：{(row.content or '')[:300]}"
                for row in page.items
            ]
            answer = "以下是本话题保存的历史原话，不是当前训练事实：\n" + "\n".join(lines) if lines else "本话题里没找到匹配的历史原话。"
        elif is_non_owner_training_subject(message):
            answer = "这是其他跑者或假设案例，我不会套用你的训练数据。请先提供可分享、不含身份信息的训练背景，再讨论。"
        else:
            return None
        return self._local_quote_response(answer)

    def _local_quote_response(self, answer: str) -> CoachQueryResponse:
        return CoachQueryResponse(request_id=uuid4(), trace_id=uuid4(), status="SUCCEEDED",
                                  intent=AgentIntent.CASUAL_CONVERSATION, risk_level=AgentRiskLevel.UNKNOWN,
                                  answer=answer, provider_status="NOT_CALLED", generated_at=self.now())

    def _historical_quotes(self, conversation_id: int, before: int, query) -> list[str]:
        base = select(CoachMessage).where(
            CoachMessage.conversation_id == conversation_id, CoachMessage.sequence_no < before,
            CoachMessage.completed_at >= query.since, CoachMessage.completed_at < query.until,
            CoachMessage.status == "completed",
            or_(CoachMessage.response_kind.is_(None), CoachMessage.response_kind.notin_(("HISTORICAL_QUOTE", "SHADOW_OBSERVATION"))),
        )
        if query.terms:
            base = base.where(or_(*(CoachMessage.content.contains(term, autoescape=True) for term in query.terms)))
        candidates = self.db.scalars(base.order_by(CoachMessage.sequence_no.desc()).limit(24))
        eligible = [row for row in candidates if row.content and not is_history_control_message(row.content)
                    and not is_non_owner_training_subject(row.content)]
        eligible.sort(key=lambda row: (-sum(term in row.content for term in query.terms), -row.sequence_no))
        return [f"{row.completed_at:%Y-%m-%d} UTC [{row.public_id}] {row.role} 原话：{row.content[:240]}"
                for row in eligible[:3]]

    def _refresh_context_summary(
        self,
        *,
        conversation_id: int,
        messages: list[CoachMessage] | None = None,
        through: int | None = None,
    ) -> tuple[ConversationSummary, bool, bool]:
        """Incrementally summarize only completed messages leaving the window.

        The summary lease mirrors turn leases: a delayed summary can neither
        overwrite a newer one nor recreate a conversation deleted in between.
        Summary errors deliberately fall back to the existing recent window.
        """
        if not messages and through is None:
            return ConversationSummary(), False, False
        target_sequence = through if through is not None else max(item.sequence_no for item in messages or [])
        conversation = self.db.scalar(
            select(CoachConversation)
            .where(CoachConversation.id == conversation_id)
            .with_for_update()
        )
        if conversation is None:
            return ConversationSummary(), False, True
        previous = ConversationSummary.from_json(conversation.context_summary_json)
        if conversation.context_summary_lease_id:
            if not self._is_stale_summary_lease(conversation, self.now()):
                return previous, False, False
            # A summarizer may have crashed after it persisted its lease. The
            # next bounded refresh takes over with a new lease; the late old
            # worker can no longer pass the final lease comparison below.
            conversation.context_summary_lease_id = None
            conversation.context_summary_started_at = None
            conversation.context_summary_status = "IDLE"
        source_messages = list(
            self.db.scalars(
                select(CoachMessage)
                .where(
                    CoachMessage.conversation_id == conversation.id,
                    CoachMessage.status == "completed",
                    or_(CoachMessage.response_kind.is_(None), CoachMessage.response_kind.notin_(("HISTORICAL_QUOTE", "SHADOW_OBSERVATION"))),
                    CoachMessage.sequence_no > previous.through_sequence,
                    CoachMessage.sequence_no <= target_sequence,
                )
                .order_by(CoachMessage.sequence_no)
                .limit(128)
            )
        )
        if not source_messages:
            return previous, False, False
        lease_id = str(uuid4())
        conversation.context_summary_status = "GENERATING"
        conversation.context_summary_lease_id = lease_id
        conversation.context_summary_started_at = self.now()
        self.db.commit()
        started = perf_counter()
        try:
            generated = self.summarizer.summarize(
                previous=previous,
                messages=source_messages,
                token_budget=self.context_builder.summary_token_budget,
            )
        except Exception:
            self._mark_summary_failed(conversation_id=conversation_id, lease_id=lease_id)
            return previous, False, True
        conversation = self.db.scalar(
            select(CoachConversation)
            .where(CoachConversation.id == conversation_id)
            .with_for_update()
        )
        if conversation is None or conversation.context_summary_lease_id != lease_id:
            self.db.rollback()
            return previous, False, True
        conversation.context_summary_json = generated.to_json()
        conversation.context_summary_version = generated.version
        conversation.context_summary_through_sequence = generated.through_sequence
        conversation.context_summary_updated_at = self.now()
        conversation.context_summary_status = "IDLE"
        conversation.context_summary_lease_id = None
        conversation.context_summary_started_at = None
        self.db.commit()
        # This trace carries only bounded counts/timing, never summary text.
        handle = active_trace_handle()
        if handle is not None:
            with self.tracer.span(
                handle,
                component="conversation",
                operation="summary.refresh",
                metadata={
                    "conversation_summary_generated": True,
                    "conversation_summary_token_count": self.context_builder._tokens(generated.render()),
                    "latency": (perf_counter() - started) * 1000,
                },
            ):
                pass
        return generated, True, False

    def _mark_summary_failed(self, *, conversation_id: int, lease_id: str) -> None:
        conversation = self.db.scalar(
            select(CoachConversation)
            .where(CoachConversation.id == conversation_id)
            .with_for_update()
        )
        if conversation is None or conversation.context_summary_lease_id != lease_id:
            self.db.rollback()
            return
        conversation.context_summary_status = "FAILED"
        conversation.context_summary_lease_id = None
        conversation.context_summary_started_at = None
        self.db.commit()

    def _is_stale_summary_lease(self, conversation: CoachConversation, now: datetime) -> bool:
        if not conversation.context_summary_lease_id:
            return False
        if conversation.context_summary_started_at is None:
            return True
        return now - conversation.context_summary_started_at >= self.processing_timeout

    def _decision_now(self):
        from zoneinfo import ZoneInfo
        now = self.now()
        return (now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now).astimezone(ZoneInfo("Asia/Shanghai"))

    def _previous_decision(self, conversation_id: int, now, message: str = ""):
        # Latest user turn is the boundary. A failed assistant cannot revive an
        # older task, and deleted source messages cannot be reused.
        latest = self.db.scalar(select(CoachMessage).where(
            CoachMessage.conversation_id == conversation_id, CoachMessage.role == "user",
            CoachMessage.status == "completed",
        ).order_by(CoachMessage.sequence_no.desc()).limit(1))
        if latest is None or latest.response_kind == "DELETED":
            return None
        assistant = self.db.scalar(select(CoachMessage).where(
            CoachMessage.conversation_id == conversation_id, CoachMessage.reply_to_message_id == latest.id,
            CoachMessage.role == "assistant", CoachMessage.status == "completed",
        ).order_by(CoachMessage.sequence_no.desc()).limit(1))
        def visible(value):
            state=read_decision(value,now)
            if state:
                origin=self.db.scalar(select(CoachMessage.id).where(CoachMessage.conversation_id==conversation_id,
                    CoachMessage.role=="user",CoachMessage.client_turn_id==state.source_turn_id,
                    or_(CoachMessage.response_kind.is_(None),CoachMessage.response_kind!="DELETED")))
                if origin is None:
                    return None
            return state
        if assistant is not None and assistant.response_kind != "DELETED":
            value = (assistant.response_metadata_json or {}).get("decision_context")
            if value:
                return visible(value)
        value=(latest.response_metadata_json or {}).get("decision_context")
        if value:
            return visible(value)
        # Explicit historical reopening may cross unrelated turns, but never
        # cross a cancelled/ambiguous or deleted activity decision.
        if re.search(r"继续(?:分析|复盘|评价).*上一堂课|继续分析上一(?:次|堂)",message):
            recent=list(self.db.scalars(select(CoachMessage).where(
                CoachMessage.conversation_id==conversation_id,CoachMessage.status=="completed",
                CoachMessage.role=="assistant").order_by(CoachMessage.sequence_no.desc()).limit(60)))
            for old in recent:
                raw=(old.response_metadata_json or {}).get("decision_context")
                if isinstance(raw,dict) and raw.get("task_type")=="ACTIVITY":
                    return visible(raw) if old.response_kind!="DELETED" else None
        return None

    def _reserve_turn(
        self, *, user_id: int, conversation_id: str, payload: CoachConversationMessageCreate
    ) -> tuple[CoachMessage, CoachMessage, bool, str | None]:
        conversation = self._get_conversation(user_id=user_id, public_id=conversation_id, lock=True)
        if conversation.status != "active":
            raise BadRequestError("Archived conversations cannot receive new messages.")
        now = self.now()
        if self._is_stale_processing(conversation, now):
            self._expire_stale_turn(conversation=conversation, now=now)
        user_message = self.db.scalar(
            select(CoachMessage).where(
                CoachMessage.conversation_id == conversation.id,
                CoachMessage.client_turn_id == payload.client_turn_id,
            )
        )
        if user_message is not None:
            if (user_message.response_metadata_json or {}).get("request_metadata_version") == 1 and (user_message.response_metadata_json or {}).get("context_ref") != (payload.context_ref.model_dump(mode="json") if payload.context_ref else None):
                raise BadRequestError("client_turn_id cannot be reused with a different context reference.")
            if (user_message.response_metadata_json or {}).get("follow_up") != (payload.follow_up.model_dump(mode="json") if payload.follow_up else None):
                raise BadRequestError("client_turn_id cannot be reused with a different follow-up.")
            if user_message.response_kind == "DELETED":
                raise NotFoundError("The previous message was deleted.")
            if user_message.role != "user" or user_message.content != payload.message:
                raise BadRequestError("client_turn_id cannot be reused with a different message.")
            assistant_message = self.db.scalar(
                select(CoachMessage)
                .where(CoachMessage.reply_to_message_id == user_message.id)
                .order_by(CoachMessage.sequence_no.desc())
            )
            if assistant_message is not None and assistant_message.status == "completed":
                return user_message, assistant_message, True, None
            if conversation.processing_turn_id:
                raise ConflictError("This conversation is already generating a Coach response.")
            if assistant_message is None:
                assistant_message = CoachMessage(
                    conversation_id=conversation.id,
                    role="assistant",
                    status="pending",
                    sequence_no=user_message.sequence_no + 1,
                    reply_to_message_id=user_message.id,
                )
                self.db.add(assistant_message)
            else:
                assistant_message.status = "pending"
                assistant_message.content = None
                assistant_message.response_kind = None
                assistant_message.response_metadata_json = None
                assistant_message.evidence_refs_json = None
                assistant_message.trace_id = None
                assistant_message.completed_at = None
                assistant_message.progress_stage = CoachTurnStage.QUEUED.value
                assistant_message.progress_sequence = 0
                assistant_message.progress_summary_json = None
                assistant_message.progress_updated_at = now
            lease_id = str(uuid4())
            conversation.processing_turn_id = payload.client_turn_id
            conversation.processing_lease_id = lease_id
            conversation.processing_started_at = now
            self.db.commit()
            self.db.refresh(assistant_message)
            return user_message, assistant_message, False, lease_id
        if conversation.processing_turn_id:
            raise ConflictError("This conversation is already generating a Coach response.")
        if payload.follow_up:
            if conversation.default_owner_id != user_id:
                raise BadRequestError("Suggested questions must use the main conversation.")
            source = self.db.scalar(select(CoachMessage).join(CoachConversation).where(
                CoachConversation.user_id == user_id, CoachMessage.public_id == payload.follow_up.message_id,
                CoachMessage.role == "assistant", CoachMessage.status == "completed",
            ))
            presentation = read_presentation((source.response_metadata_json or {}).get("presentation")) if source and source.response_kind != "DELETED" else None
            if not presentation or not any(q.id == payload.follow_up.question_id and q.question == payload.message for q in presentation.suggested_questions):
                raise BadRequestError("Suggested question is unavailable.")
        decision_now = self._decision_now()
        decision = None if is_shadow_request(payload.message) else resolve_decision(payload.message, decision_now, payload.client_turn_id,
            self._previous_decision(conversation.id, decision_now,payload.message),
            proposal_ref=f"{payload.context_ref.kind}:{payload.context_ref.id}" if payload.context_ref and payload.context_ref.kind in {"proposal","adaptive_proposal"} else None)
        request_metadata = {"request_metadata_version": 1, **{key:value.model_dump(mode="json") for key,value in
            (("follow_up",payload.follow_up),("context_ref",payload.context_ref)) if value is not None}}
        if decision is not None:
            request_metadata["decision_context"] = decision.model_dump(mode="json")
        if self.settings.runner_memory_enabled and conversation.default_owner_id==user_id and memory_statement(payload.message):
            request_metadata["memory_statement"]=True
            try:
                epoch=memory_generation(self.db,user_id)
                if epoch is not None:
                    request_metadata["memory_generation"]=epoch
            except Exception:
                # Missing optional memory schema/configuration cannot block chat.
                pass
        max_sequence = int(
            self.db.scalar(
                select(func.max(CoachMessage.sequence_no)).where(CoachMessage.conversation_id == conversation.id)
            )
            or 0
        )
        user_message = CoachMessage(
            conversation_id=conversation.id,
            role="user",
            content=payload.message,
            status="completed",
            sequence_no=max_sequence + 1,
            client_turn_id=payload.client_turn_id,
            response_metadata_json=request_metadata,
            completed_at=now,
        )
        assistant_message = CoachMessage(
            conversation_id=conversation.id,
            role="assistant",
            status="pending",
            sequence_no=max_sequence + 2,
            progress_stage=CoachTurnStage.QUEUED.value,
            progress_sequence=0,
            progress_updated_at=now,
        )
        self.db.add_all([user_message, assistant_message])
        self.db.flush()
        assistant_message.reply_to_message_id = user_message.id
        lease_id = str(uuid4())
        conversation.processing_turn_id = payload.client_turn_id
        conversation.processing_lease_id = lease_id
        conversation.processing_started_at = now
        conversation.last_message_at = now
        if conversation.title == "新对话":
            conversation.title = self._title_for(payload.message)
        self.db.commit()
        self.db.refresh(user_message)
        self.db.refresh(assistant_message)
        return user_message, assistant_message, False, lease_id

    def _update_turn_progress(
        self,
        *,
        assistant_message_id: int,
        client_turn_id: str,
        lease_id: str | None,
        stage: CoachTurnStage,
        summary: list[dict[str, str | int]] | None = None,
    ) -> bool:
        """Atomically persist an in-flight stage only for the active lease.

        A separate GET request may read this committed snapshot while the
        original POST is blocked on a provider.  The same lease conditions used
        by finalization ensure a delayed attempt cannot overwrite a newer one.
        """
        if stage_is_terminal(stage):
            return False
        self.db.expire_all()
        conversation_id = self.db.scalar(select(CoachMessage.conversation_id).where(CoachMessage.id == assistant_message_id))
        if conversation_id is None:
            return False
        conversation = self.db.scalar(
            select(CoachConversation)
            .where(CoachConversation.id == conversation_id)
            .with_for_update()
        )
        message = self.db.scalar(select(CoachMessage).where(CoachMessage.id == assistant_message_id).with_for_update())
        if (
            conversation is None
            or message is None
            or message.status != "pending"
            or conversation.processing_turn_id != client_turn_id
            or conversation.processing_lease_id != lease_id
        ):
            self.db.rollback()
            return False
        message.progress_stage = stage.value
        message.progress_sequence = int(message.progress_sequence or 0) + 1
        if summary is not None:
            message.progress_summary_json = summary
        message.progress_updated_at = self.now()
        self.db.commit()
        return True

    def _complete_turn(
        self,
        *,
        assistant_message_id: int,
        client_turn_id: str,
        lease_id: str | None,
        response: CoachQueryResponse,
        response_kind: str | None = None,
    ) -> bool:
        return self._finalize_turn(
            assistant_message_id=assistant_message_id,
            client_turn_id=client_turn_id,
            lease_id=lease_id,
            response=response,
            succeeded=True,
            response_kind=response_kind,
        )

    def _fail_turn(
        self,
        *,
        assistant_message_id: int,
        client_turn_id: str,
        lease_id: str | None,
        response: CoachQueryResponse | None,
    ) -> bool:
        return self._finalize_turn(
            assistant_message_id=assistant_message_id,
            client_turn_id=client_turn_id,
            lease_id=lease_id,
            response=response,
            succeeded=False,
        )

    def _finalize_turn(
        self,
        *,
        assistant_message_id: int,
        client_turn_id: str,
        lease_id: str | None,
        response: CoachQueryResponse | None,
        succeeded: bool,
        response_kind: str | None = None,
    ) -> bool:
        # Re-read under database locks.  This makes the lease check effective
        # across multiple Gunicorn/Uvicorn workers, not just within one Python
        # process.  A delayed provider response is never allowed to clear a
        # newer turn's processing lock or overwrite its assistant message.
        self.db.expire_all()
        conversation_id = self.db.scalar(select(CoachMessage.conversation_id).where(CoachMessage.id == assistant_message_id))
        if conversation_id is None:
            return False
        conversation = self.db.scalar(
            select(CoachConversation)
            .where(CoachConversation.id == conversation_id)
            .with_for_update()
        )
        if conversation is None:
            return False
        message = self.db.scalar(select(CoachMessage).where(CoachMessage.id == assistant_message_id).with_for_update())
        if message is None:
            self.db.rollback()
            return False
        if (
            message.status != "pending"
            or conversation.processing_turn_id != client_turn_id
            or conversation.processing_lease_id != lease_id
        ):
            self.db.rollback()
            return False
        if self._is_stale_processing(conversation, self.now()):
            self._expire_stale_turn(conversation=conversation, now=self.now())
            self.db.commit()
            return False
        if succeeded and response is not None:
            message.content = response.answer
            message.status = "completed"
            message.response_kind = response_kind or response.status
            message.trace_id = str(response.trace_id)
            message.evidence_refs_json = [item.model_dump(mode="json") for item in response.knowledge_references]
            message.response_metadata_json = response.model_dump(
                mode="json", exclude={"answer", "knowledge_references"}
            )
        else:
            message.status = "failed"
            message.response_kind = response.status if response else "FAILED"
            message.trace_id = str(response.trace_id) if response else None
            message.response_metadata_json = (
                response.model_dump(mode="json", exclude={"answer", "knowledge_references"})
                if response
                else None
            )
        message.progress_stage = (
            CoachTurnStage.COMPLETED.value if succeeded else CoachTurnStage.FAILED.value
        )
        message.progress_sequence = int(message.progress_sequence or 0) + 1
        message.progress_updated_at = self.now()
        message.completed_at = self.now()
        if succeeded:
            conversation.last_message_at = message.completed_at
        conversation.processing_turn_id = None
        conversation.processing_lease_id = None
        conversation.processing_started_at = None
        self.db.commit()
        return True

    def _reconcile_stale_turn(self, *, conversation_id: int) -> bool:
        """Expire a conversation turn only after acquiring row lock and verifying timeout."""
        conversation = self.db.scalar(
            select(CoachConversation)
            .where(CoachConversation.id == conversation_id)
            .with_for_update()
        )
        now = self.now()
        if conversation is None or not self._is_stale_processing(conversation, now):
            self.db.rollback()
            return False
        self._expire_stale_turn(conversation=conversation, now=now, error_code="COACH_TURN_LEASE_EXPIRED")
        self.db.commit()
        return True

    def _expire_stale_turn(self, *, conversation: CoachConversation, now: datetime, error_code: str = "COACH_TURN_LEASE_EXPIRED") -> None:
        """Release an expired lease without silently leaving a pending reply."""
        stale_turn_id = conversation.processing_turn_id
        if stale_turn_id:
            user_message = self.db.scalar(
                select(CoachMessage).where(
                    CoachMessage.conversation_id == conversation.id,
                    CoachMessage.client_turn_id == stale_turn_id,
                    CoachMessage.role == "user",
                )
            )
            if user_message is not None:
                assistant_message = self.db.scalar(
                    select(CoachMessage)
                    .where(CoachMessage.reply_to_message_id == user_message.id)
                    .with_for_update()
                )
                if assistant_message is not None and assistant_message.status == "pending":
                    assistant_message.status = "failed"
                    assistant_message.response_kind = "INTERRUPTED"
                    assistant_message.response_metadata_json = {"error_code": error_code}
                    assistant_message.completed_at = now
                    assistant_message.progress_stage = CoachTurnStage.FAILED.value
                    assistant_message.progress_sequence = int(assistant_message.progress_sequence or 0) + 1
                    assistant_message.progress_updated_at = now
        conversation.processing_turn_id = None
        conversation.processing_lease_id = None
        conversation.processing_started_at = None

    def _is_stale_processing(self, conversation: CoachConversation, now: datetime) -> bool:
        if not conversation.processing_turn_id:
            return False
        if conversation.processing_started_at is None:
            return True
        return now - conversation.processing_started_at >= self.processing_timeout

    def _get_conversation(self, *, user_id: int, public_id: str, lock: bool = False) -> CoachConversation:
        stmt = select(CoachConversation).where(
            CoachConversation.public_id == public_id,
            CoachConversation.user_id == user_id,
        )
        if lock:
            stmt = stmt.with_for_update()
        conversation = self.db.scalar(stmt)
        if conversation is None:
            raise NotFoundError("Coach conversation not found.")
        return conversation

    def _verify_context_ref(self, *, user_id: int, context_ref) -> None:
        if context_ref is None:
            return
        try:
            resource_id = int(context_ref.id)
        except ValueError as exc:
            raise BadRequestError("Conversation context reference is invalid.") from exc
        model = {
            "workout": PlannedWorkout,
            "training_cycle": TrainingCycle,
            "weekly_review": WeeklyReviewReport,
            "proposal": PlanAdjustmentDraft,
            "adaptive_proposal": TrainingAdjustmentDraft,
        }[context_ref.kind]
        row = self.db.scalar(select(model.id).where(model.id == resource_id, model.user_id == user_id))
        if row is None:
            raise NotFoundError("Conversation context reference not found.")

    @staticmethod
    def _title_for(message: str) -> str:
        normalized = " ".join(message.split())
        return normalized[:MAX_TITLE_CHARS] or "新对话"

    @staticmethod
    def _bucket(value: int) -> str:
        if value == 0:
            return "0"
        if value <= 4:
            return "1_4"
        if value <= 10:
            return "5_10"
        return "11_plus"

    @staticmethod
    def _conversation_read(item: CoachConversation, *, message_count: int) -> CoachConversationRead:
        return CoachConversationRead(
            id=item.public_id,
            title=item.title,
            status=item.status,
            created_at=item.created_at,
            updated_at=item.updated_at,
            last_message_at=item.last_message_at,
            message_count=message_count,
            is_default=item.default_owner_id is not None,
        )

    @staticmethod
    def _message_read(item: CoachMessage) -> CoachMessageRead:
        metadata = item.response_metadata_json or {}
        return CoachMessageRead(
            id=item.public_id,
            role=item.role,
            content=item.content,
            status=item.status,
            sequence_no=item.sequence_no,
            response_kind=item.response_kind,
            evidence_refs=item.evidence_refs_json or [],
            proposal_ref=item.proposal_ref,
            trace_id=item.trace_id,
            created_at=item.created_at,
            completed_at=item.completed_at,
            lifecycle=CoachConversationService._lifecycle(item),
            warnings=metadata.get("warnings", []),
            limitations=metadata.get("limitations", []),
            tool_calls=metadata.get("tool_calls", []),
            today_recommendation=metadata.get("today_recommendation"),
            training_fact_context=metadata.get("training_fact_context"),
            presentation=read_presentation(metadata.get("presentation")) if item.role == "assistant" else None,
            plan_job_id=metadata.get("plan_job_id") if item.role == "assistant" else None,
            follow_up=metadata.get("follow_up") if item.role == "user" else None,
            decision_context=read_decision(metadata.get("decision_context"),datetime.now(timezone.utc)) if item.role=="assistant" else None,
            coaching_decision=read_coaching_decision(metadata.get("coaching_decision")) if item.role=="assistant" else None,
            progress=CoachConversationService._progress_read(item),
        )

    @staticmethod
    def _progress_read(item: CoachMessage) -> CoachTurnProgressRead:
        stage = CoachTurnStage(item.progress_stage or CoachTurnStage.QUEUED.value)
        raw_summary = item.progress_summary_json or []
        summary = [
            CoachProgressItem.model_validate(value)
            for value in raw_summary
            if isinstance(value, dict)
        ]
        return CoachTurnProgressRead(
            stage=stage.value,
            sequence=int(item.progress_sequence or 0),
            updated_at=item.progress_updated_at,
            summary=summary,
            terminal=stage_is_terminal(stage),
        )

    def _result_from_message(
        self, conversation_id: str, message: CoachMessage
    ) -> CoachConversationMessageResult:
        if message.status != "completed":
            return CoachConversationMessageResult(
                conversation_id=conversation_id,
                message_id=message.public_id,
                status=message.status,
                content=None,
                lifecycle=self._lifecycle(message),
            )
        payload: dict[str, Any] = dict(message.response_metadata_json or {})
        payload["answer"] = message.content
        payload["knowledge_references"] = message.evidence_refs_json or []
        payload["presentation"] = read_presentation(payload.get("presentation"))
        payload["decision_context"] = read_decision(payload.get("decision_context"),self._decision_now())
        return CoachConversationMessageResult(
            conversation_id=conversation_id,
            message_id=message.public_id,
            status="completed",
            content=message.content,
            response=CoachQueryResponse.model_validate(payload),
            lifecycle="completed",
        )

    @staticmethod
    def _lifecycle(message: CoachMessage) -> str:
        if (message.response_metadata_json or {}).get("error_code") == "COACH_TURN_CANCELLED":
            return "cancelled"
        if message.status == "pending":
            return "pending" if message.progress_stage == "QUEUED" else "running"
        return message.status


def refresh_conversation_summary(bind, conversation_id: int, through: int) -> None:
    # Store no message objects in the background task. Reload stored rows
    # under the existing lease, so deleted sessions stay deleted.
    with Session(bind=bind) as db:
        CoachConversationService(db)._refresh_context_summary(conversation_id=conversation_id, through=through)
