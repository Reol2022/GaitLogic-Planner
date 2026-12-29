from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import BigInteger, DefaultClause, create_engine, func, select, text
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker

from planner_core.database.base import Base
from planner_core.database.models import CoachConversation, CoachMessage, UserAccount
from server.agent.enums import AgentIntent, AgentRiskLevel
from server.common.exceptions import ConflictError, NotFoundError
from server.observability.tracing import InMemoryTraceSink, SafeTracer
from server.schemas.coach_agent import CoachQueryResponse
from server.schemas.coach_conversation import (
    CoachConversationCreate,
    CoachConversationMessageCreate,
)
from server.services.coach_conversation_service import CoachConversationService
from server.services.conversation_context_builder import ConversationContextBuilder
from server.services.conversation_summary import ConversationSummary
from server.services.coach_turn_progress import CoachTurnStage


@compiles(BigInteger, "sqlite")
def _compile_big_integer_as_integer(_type, _compiler, **_kwargs):
    return "INTEGER"


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    with engine.begin() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
    mysql_only_defaults = []
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if column.server_default is not None and "ON UPDATE" in str(column.server_default.arg):
                mysql_only_defaults.append((column, column.server_default))
                column.server_default = DefaultClause(text("CURRENT_TIMESTAMP"))
    try:
        Base.metadata.create_all(engine)
    finally:
        for column, default in mysql_only_defaults:
            column.server_default = default
    db = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)()
    db.add_all(
        [
            UserAccount(id=1, username="fictional-chat-user", password_hash="x", status="active"),
            UserAccount(id=2, username="fictional-other-user", password_hash="x", status="active"),
        ]
    )
    db.commit()
    return db


class FakeCoach:
    responses: list[str] = ["completed"]
    seen_contexts: list[list[tuple[str, str]]] = []
    seen_summaries: list[str | None] = []

    def __init__(self, _db, *, tracer) -> None:
        self.tracer = tracer

    def query(self, *, user_id: int, payload):
        assert user_id == 1
        self.__class__.seen_contexts.append([(item.role, item.content) for item in payload.conversation_context])
        self.__class__.seen_summaries.append(getattr(payload, "conversation_summary", None))
        state = self.__class__.responses.pop(0) if self.__class__.responses else "completed"
        if state == "unavailable":
            return CoachQueryResponse(
                request_id=uuid4(),
                trace_id=uuid4(),
                status="UNAVAILABLE",
                intent=AgentIntent.GENERAL_TRAINING_QUESTION,
                risk_level=AgentRiskLevel.UNKNOWN,
                provider_status="FAILED",
                generated_at=datetime.now(timezone.utc),
            )
        return CoachQueryResponse(
            request_id=uuid4(),
            trace_id=uuid4(),
            status="SUCCEEDED",
            intent=AgentIntent.GENERAL_TRAINING_QUESTION,
            answer="Fictional safe Coach answer.",
            summary="Fictional summary.",
            risk_level=AgentRiskLevel.LOW,
            provider_status="SUCCEEDED",
            generated_at=datetime.now(timezone.utc),
        )


def _service(db: Session, *, sink: InMemoryTraceSink | None = None) -> CoachConversationService:
    FakeCoach.responses = ["completed"]
    FakeCoach.seen_contexts = []
    FakeCoach.seen_summaries = []
    return CoachConversationService(
        db,
        coach_service_factory=FakeCoach,
        context_builder=ConversationContextBuilder(max_messages=8, token_budget=800),
        tracer=SafeTracer(sink) if sink else None,
    )


def test_plan_followup_reads_both_sessions_again_and_persists_text(monkeypatch):
    from planner_core.config import Settings
    from planner_core.database.models import TrainingCycle, TrainingBlock, PlannedWorkout
    from server.services.coach_agent_query_service import CoachAgentQueryService
    from tests.agent_tool_fakes import NOW

    config = Settings(_env_file=None, COACH_AGENT_ENABLED=False, COACH_AGENT_COOLDOWN_SECONDS=0)
    from server.services import training_cycle_lifecycle_service
    from datetime import date

    class FixedDate(date):
        @classmethod
        def today(cls):
            return NOW.date()
    monkeypatch.setattr(training_cycle_lifecycle_service, "date", FixedDate)
    with _session() as db:
        day = NOW.date()
        cycle = TrainingCycle(user_id=1, active_user_id=1, status="active", name="synthetic",
                              start_date=day, end_date=day + timedelta(days=6))
        db.add(cycle)
        db.flush()
        block = TrainingBlock(user_id=1, cycle_id=cycle.id, block_name="synthetic", block_type="week",
                              sort_order=1, start_date=day, end_date=cycle.end_date)
        db.add(block)
        db.flush()
        for index, title in enumerate(("上午轻松跑", "下午恢复跑"), 1):
            workout = PlannedWorkout(user_id=1, cycle_id=cycle.id, block_id=block.id, workout_date=day,
                                     session_index=index, sort_order=index, planned_content=title,
                                     main_type_normalized="easy", planned_distance_km=6, target_pace_text="5:00/km")
            db.add(workout)
        db.commit()
        service = CoachConversationService(
            db, now=lambda: NOW.astimezone(timezone.utc).replace(tzinfo=None),
            coach_service_factory=lambda db, tracer: CoachAgentQueryService(
                db, settings=config, tracer=tracer, clock=lambda: NOW),
        )
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        for idx, message in enumerate(("今天的正式课表是什么", "那原计划是什么啊")):
            if idx:
                workout.planned_content = "下午调整为慢跑"
                db.commit()
            turn = service.send_message(user_id=1, conversation_id=conversation.id,
                payload=CoachConversationMessageCreate(client_turn_id=f"plan_turn_00{idx}", message=message))
            assert turn.status == "completed"
            assert "上午轻松跑" in turn.content and "6.00 km" in turn.content and "5:00/km" in turn.content
            assert ("下午调整为慢跑" if idx else "下午恢复跑") in turn.content
            assert "PROCEED" not in turn.content
        messages = service.list_messages(user_id=1, conversation_id=conversation.id, page=1, page_size=50)
        assert len(messages.items) == 4 and messages.items[-1].content == turn.content


def test_persists_turns_replays_idempotently_and_builds_history() -> None:
    db = _session()
    try:
        service = _service(db)
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        first = service.send_message(
            user_id=1,
            conversation_id=conversation.id,
            payload=CoachConversationMessageCreate(client_turn_id="turn_one_001", message="昨天间歇练得怎么样？"),
        )
        replay = service.send_message(
            user_id=1,
            conversation_id=conversation.id,
            payload=CoachConversationMessageCreate(client_turn_id="turn_one_001", message="昨天间歇练得怎么样？"),
        )
        second = service.send_message(
            user_id=1,
            conversation_id=conversation.id,
            payload=CoachConversationMessageCreate(client_turn_id="turn_two_002", message="那周四还能练节奏吗？"),
        )

        assert first.status == replay.status == second.status == "completed"
        assert len(FakeCoach.seen_contexts) == 2
        assert FakeCoach.seen_contexts[0] == []
        assert FakeCoach.seen_contexts[1] == [
            ("user", "昨天间歇练得怎么样？"),
            ("assistant", "Fictional safe Coach answer."),
        ]
        messages = service.list_messages(user_id=1, conversation_id=conversation.id, page=1, page_size=50)
        assert [item.role for item in messages.items] == ["user", "assistant", "user", "assistant"]
        assert messages.total == 4
    finally:
        db.close()


def test_user_isolation_delete_and_pending_turn_conflict() -> None:
    db = _session()
    try:
        service = _service(db)
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        with pytest.raises(NotFoundError):
            service.get(user_id=2, conversation_id=conversation.id)
        row = db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id))
        assert row is not None
        row.processing_turn_id = "existing_turn"
        row.processing_started_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
        with pytest.raises(ConflictError):
            service.send_message(
                user_id=1,
                conversation_id=conversation.id,
                payload=CoachConversationMessageCreate(client_turn_id="other_turn_002", message="今天怎么练？"),
            )
        row.processing_started_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=10)
        db.commit()
        recovered = service.send_message(
            user_id=1,
            conversation_id=conversation.id,
            payload=CoachConversationMessageCreate(client_turn_id="other_turn_002", message="今天怎么练？"),
        )
        assert recovered.status == "completed"
        service.delete(user_id=1, conversation_id=conversation.id)
        assert db.scalar(select(CoachConversation).where(CoachConversation.id == row.id)) is None
        assert db.scalar(select(CoachMessage).where(CoachMessage.conversation_id == row.id)) is None
    finally:
        db.close()


def test_unavailable_turn_is_retained_and_same_client_turn_can_retry() -> None:
    db = _session()
    try:
        service = _service(db)
        FakeCoach.responses = ["unavailable", "completed"]
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        payload = CoachConversationMessageCreate(client_turn_id="retry_turn_01", message="看看我的状态")
        failed = service.send_message(user_id=1, conversation_id=conversation.id, payload=payload)
        completed = service.send_message(user_id=1, conversation_id=conversation.id, payload=payload)
        messages = service.list_messages(user_id=1, conversation_id=conversation.id, page=1, page_size=20)

        assert failed.status == "failed"
        assert completed.status == "completed"
        assert [item.role for item in messages.items] == ["user", "assistant"]
        assert messages.items[-1].content == "Fictional safe Coach answer."
    finally:
        db.close()


def test_conversation_trace_does_not_export_chat_content() -> None:
    db = _session()
    try:
        sink = InMemoryTraceSink()
        service = _service(db, sink=sink)
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        secret = "fictional private chat text"
        service.send_message(
            user_id=1,
            conversation_id=conversation.id,
            payload=CoachConversationMessageCreate(client_turn_id="trace_turn_01", message=secret),
        )
        rendered = str([(item.metadata, item.error_code) for item in sink.spans])
        assert secret not in rendered
        assert any(item.operation == "message.submit" for item in sink.spans)
        assert any(item.operation == "context.build" for item in sink.spans)
    finally:
        db.close()


def test_duplicate_pending_turn_is_rejected_without_creating_more_messages() -> None:
    db = _session()
    try:
        service = _service(db)
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        payload = CoachConversationMessageCreate(client_turn_id="pending_turn_01", message="今天怎么练？")
        _user, _assistant, replay, _lease_id = service._reserve_turn(
            user_id=1, conversation_id=conversation.id, payload=payload
        )
        assert replay is False
        with pytest.raises(ConflictError):
            service._reserve_turn(user_id=1, conversation_id=conversation.id, payload=payload)
        count = db.scalar(
            select(func.count()).select_from(CoachMessage).where(
                CoachMessage.conversation_id == db.scalar(
                    select(CoachConversation.id).where(CoachConversation.public_id == conversation.id)
                )
            )
        )
        assert count == 2
    finally:
        db.close()


def test_turn_progress_is_read_only_user_scoped_and_uses_real_counts() -> None:
    db = _session()
    try:
        service = _service(db)
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        payload = CoachConversationMessageCreate(client_turn_id="progress_turn_01", message="分析最近训练")
        _user, assistant, _replay, lease_id = service._reserve_turn(
            user_id=1, conversation_id=conversation.id, payload=payload
        )
        assert service._update_turn_progress(
            assistant_message_id=assistant.id,
            client_turn_id=payload.client_turn_id,
            lease_id=lease_id,
            stage=CoachTurnStage.FACTS_READY,
            summary=[{"code": "TRAINING_RECORDS", "message": "已读取训练记录", "count": 18}],
        )
        status = service.get_turn_status(
            user_id=1, conversation_id=conversation.id, client_turn_id=payload.client_turn_id
        )
        assert status.message_status == "pending"
        assert status.progress.stage == "FACTS_READY"
        assert status.progress.summary[0].count == 18
        assert status.progress.sequence >= 1
        with pytest.raises(NotFoundError):
            service.get_turn_status(
                user_id=2, conversation_id=conversation.id, client_turn_id=payload.client_turn_id
            )
    finally:
        db.close()


def test_old_lease_cannot_write_progress_after_a_new_turn_starts() -> None:
    db = _session()
    try:
        service = _service(db)
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        first_payload = CoachConversationMessageCreate(client_turn_id="progress_old_01", message="first")
        _first_user, first_assistant, _replay, first_lease = service._reserve_turn(
            user_id=1, conversation_id=conversation.id, payload=first_payload
        )
        row = db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id))
        assert row is not None
        row.processing_started_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=10)
        db.commit()
        next_payload = CoachConversationMessageCreate(client_turn_id="progress_new_02", message="second")
        _next_user, next_assistant, _replay, next_lease = service._reserve_turn(
            user_id=1, conversation_id=conversation.id, payload=next_payload
        )
        assert not service._update_turn_progress(
            assistant_message_id=first_assistant.id,
            client_turn_id=first_payload.client_turn_id,
            lease_id=first_lease,
            stage=CoachTurnStage.GENERATING,
        )
        current = service.get_turn_status(
            user_id=1, conversation_id=conversation.id, client_turn_id=next_payload.client_turn_id
        )
        assert current.message_id == next_assistant.public_id
        assert current.progress.stage == "QUEUED"
        assert next_lease is not None
    finally:
        db.close()


def test_expired_lease_cannot_overwrite_newer_turn_or_clear_its_lock() -> None:
    db = _session()
    try:
        service = _service(db)
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        first_payload = CoachConversationMessageCreate(client_turn_id="expired_turn_01", message="第一条问题")
        first_user, first_assistant, _replay, first_lease_id = service._reserve_turn(
            user_id=1, conversation_id=conversation.id, payload=first_payload
        )
        row = db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id))
        assert row is not None
        row.processing_started_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=10)
        db.commit()

        second_payload = CoachConversationMessageCreate(client_turn_id="newer_turn_002", message="第二条问题")
        _second_user, second_assistant, _replay, second_lease_id = service._reserve_turn(
            user_id=1, conversation_id=conversation.id, payload=second_payload
        )
        assert second_lease_id is not None

        late = service._complete_turn(
            assistant_message_id=first_assistant.id,
            client_turn_id=first_payload.client_turn_id,
            lease_id=first_lease_id,
            response=FakeCoach(db, tracer=None).query(
                user_id=1, payload=SimpleNamespace(conversation_context=[])
            ),
        )
        assert late is False
        db.expire_all()
        refreshed = db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id))
        old_assistant = db.get(CoachMessage, first_assistant.id)
        assert refreshed is not None
        assert refreshed.processing_turn_id == second_payload.client_turn_id
        assert refreshed.processing_lease_id == second_lease_id
        assert old_assistant is not None and old_assistant.status == "failed"

        assert service._complete_turn(
            assistant_message_id=second_assistant.id,
            client_turn_id=second_payload.client_turn_id,
            lease_id=second_lease_id,
            response=FakeCoach(db, tracer=None).query(
                user_id=1, payload=SimpleNamespace(conversation_context=[])
            ),
        )
        db.expire_all()
        assert db.get(CoachMessage, second_assistant.id).status == "completed"
    finally:
        db.close()


def test_provider_exception_preserves_question_marks_reply_failed_and_allows_retry() -> None:
    class RaisingCoach:
        calls = 0

        def __init__(self, _db, *, tracer) -> None:
            self.tracer = tracer

        def query(self, *, user_id: int, payload):
            del user_id, payload
            self.__class__.calls += 1
            if self.__class__.calls == 1:
                raise TimeoutError("synthetic provider timeout")
            return FakeCoach(db, tracer=None).query(
                user_id=1, payload=SimpleNamespace(conversation_context=[])
            )

    db = _session()
    try:
        RaisingCoach.calls = 0
        service = CoachConversationService(
            db,
            coach_service_factory=RaisingCoach,
            context_builder=ConversationContextBuilder(max_messages=8, token_budget=800),
        )
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        payload = CoachConversationMessageCreate(client_turn_id="timeout_turn_01", message="超时后可重试吗？")
        with pytest.raises(TimeoutError):
            service.send_message(user_id=1, conversation_id=conversation.id, payload=payload)
        failed_messages = service.list_messages(user_id=1, conversation_id=conversation.id, page=1, page_size=20)
        assert [(item.role, item.status) for item in failed_messages.items] == [
            ("user", "completed"),
            ("assistant", "failed"),
        ]
        retried = service.send_message(user_id=1, conversation_id=conversation.id, payload=payload)
        assert retried.status == "completed"
    finally:
        db.close()


def test_late_result_after_delete_cannot_recreate_conversation_or_messages() -> None:
    db = _session()
    try:
        service = _service(db)
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        payload = CoachConversationMessageCreate(client_turn_id="delete_turn_01", message="删除中的会话")
        _user, assistant, _replay, lease_id = service._reserve_turn(
            user_id=1, conversation_id=conversation.id, payload=payload
        )
        assistant_id = assistant.id
        service.delete(user_id=1, conversation_id=conversation.id)
        assert service._complete_turn(
            assistant_message_id=assistant_id,
            client_turn_id=payload.client_turn_id,
            lease_id=lease_id,
            response=FakeCoach(db, tracer=None).query(
                user_id=1, payload=SimpleNamespace(conversation_context=[])
            ),
        ) is False
        assert db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id)) is None
        assert db.scalar(select(CoachMessage).where(CoachMessage.id == assistant_id)) is None
    finally:
        db.close()


def test_ten_turn_history_is_bounded_and_remains_in_stable_sequence_order() -> None:
    db = _session()
    try:
        service = CoachConversationService(
            db,
            coach_service_factory=FakeCoach,
            context_builder=ConversationContextBuilder(max_messages=4, token_budget=800),
        )
        FakeCoach.responses = ["completed"] * 10
        FakeCoach.seen_contexts = []
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        for index in range(10):
            result = service.send_message(
                user_id=1,
                conversation_id=conversation.id,
                payload=CoachConversationMessageCreate(
                    client_turn_id=f"ten_turn_{index:04d}", message=f"合成连续问题 {index}"
                ),
            )
            assert result.status == "completed"
        messages = service.list_messages(user_id=1, conversation_id=conversation.id, page=1, page_size=50)
        assert [item.sequence_no for item in messages.items] == list(range(1, 21))
        assert len(FakeCoach.seen_contexts) == 10
        assert all(len(context) <= 4 for context in FakeCoach.seen_contexts)
        assert FakeCoach.seen_contexts[-1][0][1] == "合成连续问题 7"
    finally:
        db.close()


def test_incremental_summary_preserves_user_corrections_without_treating_coach_advice_as_action() -> None:
    db = _session()
    try:
        service = CoachConversationService(
            db,
            coach_service_factory=FakeCoach,
            context_builder=ConversationContextBuilder(
                max_messages=4, token_budget=300, summary_token_budget=220
            ),
        )
        FakeCoach.responses = ["completed"] * 30
        FakeCoach.seen_contexts = []
        FakeCoach.seen_summaries = []
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        prompts = [
            "我的目标是半马比赛，请围绕这个目标讨论。",
            "我每周只能跑五天，不要自动修改课表。",
            "请给一个训练建议。",
            "我不同意刚才增加强度的建议。",
            "我改成10公里比赛目标，半马目标不再适用。",
        ] + [f"合成连续追问 {index}？" for index in range(25)]
        for index, message in enumerate(prompts):
            result = service.send_message(
                user_id=1,
                conversation_id=conversation.id,
                payload=CoachConversationMessageCreate(
                    client_turn_id=f"summary_turn_{index:04d}", message=message
                ),
            )
            assert result.status == "completed"

        row = db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id))
        assert row is not None
        summary = ConversationSummary.from_json(row.context_summary_json)
        rendered = summary.render()
        assert summary.version > 0
        assert summary.through_sequence > 0
        assert "10公里比赛目标" in (summary.current_goal or "")
        assert "不同意" in rendered
        assert "Coach proposal only; not confirmed or executed" in rendered
        assert any(item is not None for item in FakeCoach.seen_summaries)
        assert all(len(context) <= 4 for context in FakeCoach.seen_contexts)
    finally:
        db.close()


def test_summary_failure_keeps_recent_context_and_does_not_block_chat() -> None:
    class FailingSummarizer:
        def summarize(self, **_kwargs):
            raise RuntimeError("synthetic summary failure")

    db = _session()
    try:
        service = CoachConversationService(
            db,
            coach_service_factory=FakeCoach,
            context_builder=ConversationContextBuilder(
                max_messages=2, token_budget=200, summary_token_budget=100
            ),
            summarizer=FailingSummarizer(),
        )
        FakeCoach.responses = ["completed"] * 5
        FakeCoach.seen_contexts = []
        FakeCoach.seen_summaries = []
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        for index in range(5):
            assert service.send_message(
                user_id=1,
                conversation_id=conversation.id,
                payload=CoachConversationMessageCreate(
                    client_turn_id=f"failure_turn_{index:04d}", message=f"合成问题 {index}"
                ),
            ).status == "completed"
        row = db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id))
        assert row is not None
        assert row.context_summary_status == "FAILED"
        assert FakeCoach.seen_summaries[-1] is None
        assert len(FakeCoach.seen_contexts[-1]) <= 2
    finally:
        db.close()


def test_stale_summary_lease_is_recovered_without_regressing_watermark() -> None:
    db = _session()
    try:
        service = _service(db)
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        row = db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id))
        assert row is not None
        messages = []
        for sequence_no in range(1, 7):
            message = CoachMessage(
                conversation_id=row.id,
                role="user" if sequence_no % 2 else "assistant",
                content=f"synthetic completed context {sequence_no}",
                status="completed",
                sequence_no=sequence_no,
                client_turn_id=f"summary-stale-{sequence_no}" if sequence_no % 2 else None,
            )
            db.add(message)
            messages.append(message)
        row.context_summary_status = "GENERATING"
        row.context_summary_lease_id = "expired-summary-lease"
        row.context_summary_started_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=10)
        db.commit()

        summary, generated, failed = service._refresh_context_summary(
            conversation_id=row.id,
            messages=messages[:4],
        )
        assert generated is True
        assert failed is False
        assert summary.through_sequence == 4
        db.expire_all()
        refreshed = db.get(CoachConversation, row.id)
        assert refreshed is not None
        assert refreshed.context_summary_status == "IDLE"
        assert refreshed.context_summary_lease_id is None
        assert refreshed.context_summary_through_sequence == 4

        duplicate, generated, failed = service._refresh_context_summary(
            conversation_id=row.id,
            messages=messages[:4],
        )
        assert generated is False
        assert failed is False
        assert duplicate.through_sequence == 4
    finally:
        db.close()


def test_failed_summary_can_recover_without_advancing_watermark_on_failure() -> None:
    class FailingSummarizer:
        def summarize(self, **_kwargs):
            raise RuntimeError("synthetic summary failure")

    db = _session()
    try:
        conversation = CoachConversation(user_id=1, title="synthetic", status="active")
        db.add(conversation)
        db.flush()
        messages = []
        for sequence_no in range(1, 5):
            message = CoachMessage(
                conversation_id=conversation.id,
                role="user" if sequence_no % 2 else "assistant",
                content=f"synthetic recovery context {sequence_no}",
                status="completed",
                sequence_no=sequence_no,
                client_turn_id=f"summary-failure-{sequence_no}" if sequence_no % 2 else None,
            )
            db.add(message)
            messages.append(message)
        db.commit()
        failing = CoachConversationService(
            db,
            coach_service_factory=FakeCoach,
            summarizer=FailingSummarizer(),
        )
        previous, generated, failed = failing._refresh_context_summary(
            conversation_id=conversation.id, messages=messages
        )
        assert previous.through_sequence == 0
        assert generated is False
        assert failed is True
        db.expire_all()
        after_failure = db.get(CoachConversation, conversation.id)
        assert after_failure is not None
        assert after_failure.context_summary_status == "FAILED"
        assert after_failure.context_summary_through_sequence == 0

        recovered, generated, failed = _service(db)._refresh_context_summary(
            conversation_id=conversation.id, messages=messages
        )
        assert generated is True
        assert failed is False
        assert recovered.through_sequence == 4
    finally:
        db.close()


def test_get_turn_status_reconciles_expired_lease_only() -> None:
    db = _session()
    try:
        service = _service(db)
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        active_payload = CoachConversationMessageCreate(client_turn_id="active_lease_01", message="我今天跑什么")
        _user, assistant, _replay, _lease_id = service._reserve_turn(
            user_id=1, conversation_id=conversation.id, payload=active_payload
        )
        # Active non-expired lease must NOT be released
        active_status = service.get_turn_status(
            user_id=1, conversation_id=conversation.id, client_turn_id=active_payload.client_turn_id
        )
        assert active_status.message_status == "pending"
        assert active_status.progress.terminal is False
        assert active_status.lifecycle == "pending"

        # Expire lease past processing_timeout
        row = db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id))
        assert row is not None
        row.processing_started_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=10)
        db.commit()

        expired_status = service.get_turn_status(
            user_id=1, conversation_id=conversation.id, client_turn_id=active_payload.client_turn_id
        )
        assert expired_status.message_status == "failed"
        assert expired_status.progress.terminal is True
        assert expired_status.progress.stage == "FAILED"
        assert expired_status.lifecycle == "failed"

        db.expire_all()
        refreshed = db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id))
        refreshed_msg = db.get(CoachMessage, assistant.id)
        assert refreshed is not None and refreshed.processing_turn_id is None and refreshed.processing_lease_id is None
        assert refreshed_msg is not None and refreshed_msg.status == "failed" and refreshed_msg.response_kind == "INTERRUPTED"
    finally:
        db.close()


def test_get_turn_status_finalizes_orphaned_pending_message() -> None:
    db = _session()
    try:
        service = _service(db)
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        payload = CoachConversationMessageCreate(client_turn_id="orphan_turn_01", message="今天练什么")
        _user, assistant, _replay, _lease_id = service._reserve_turn(
            user_id=1, conversation_id=conversation.id, payload=payload
        )
        # Simulate lock cleared / superseded by another turn while placeholder remained pending
        row = db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id))
        assert row is not None
        row.processing_turn_id = None
        row.processing_lease_id = None
        row.processing_started_at = None
        db.commit()

        status = service.get_turn_status(
            user_id=1, conversation_id=conversation.id, client_turn_id=payload.client_turn_id
        )
        assert status.message_status == "failed"
        assert status.progress.terminal is True
        assert status.progress.stage == "FAILED"
        db.expire_all()
        msg = db.get(CoachMessage, assistant.id)
        assert msg is not None and msg.status == "failed"
    finally:
        db.close()


def test_list_and_cursor_messages_reconcile_expired_lease() -> None:
    db = _session()
    try:
        service = _service(db)
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        payload = CoachConversationMessageCreate(client_turn_id="stale_list_01", message="我今天跑什么")
        service._reserve_turn(user_id=1, conversation_id=conversation.id, payload=payload)
        row = db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id))
        assert row is not None
        row.processing_started_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=10)
        db.commit()

        timeline = service.cursor_messages(user_id=1, conversation_id=conversation.id, limit=20, before=None)
        assert timeline.active_turn_id is None
        assistant_items = [m for m in timeline.items if m.role == "assistant"]
        assert len(assistant_items) == 1 and assistant_items[0].status == "failed"

        # Verify list_messages also handles expired leases directly
        payload2 = CoachConversationMessageCreate(client_turn_id="stale_list_02", message="再问一次")
        service._reserve_turn(user_id=1, conversation_id=conversation.id, payload=payload2)
        row = db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id))
        assert row is not None
        row.processing_started_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=10)
        db.commit()

        page = service.list_messages(user_id=1, conversation_id=conversation.id, page=1, page_size=20)
        assistant_items2 = [m for m in page.items if m.role == "assistant"]
        assert all(m.status == "failed" for m in assistant_items2)
    finally:
        db.close()


def test_cancel_turn_transitions_active_turn_to_cancelled() -> None:
    db = _session()
    try:
        service = _service(db)
        conversation = service.create(user_id=1, payload=CoachConversationCreate())
        payload = CoachConversationMessageCreate(client_turn_id="cancel_turn_01", message="帮我分析近期跑量")
        service._reserve_turn(user_id=1, conversation_id=conversation.id, payload=payload)

        cancelled = service.cancel_turn(
            user_id=1, conversation_id=conversation.id, client_turn_id=payload.client_turn_id
        )
        assert cancelled.lifecycle == "cancelled"
        assert cancelled.message_status == "failed"
        assert cancelled.progress.terminal is True
        db.expire_all()
        row = db.scalar(select(CoachConversation).where(CoachConversation.public_id == conversation.id))
        assert row is not None and row.processing_turn_id is None and row.processing_lease_id is None
    finally:
        db.close()


def test_stream_coach_turn_does_not_cancel_worker_on_client_disconnect() -> None:
    import asyncio
    from server.services.coach_sse import stream_coach_turn
    from server.schemas.coach_conversation import CoachConversationMessageResult

    observed_disconnected: list[bool] = []
    worker_finished = False

    def worker(emit, disconnected):
        nonlocal worker_finished
        observed_disconnected.append(bool(disconnected()))
        import time
        time.sleep(0.05)
        observed_disconnected.append(bool(disconnected()))
        worker_finished = True
        return CoachConversationMessageResult(
            conversation_id="conv-1",
            message_id="msg-1",
            status="completed",
            content="ok",
            lifecycle="completed",
        )

    async def consume_early_close():
        gen = stream_coach_turn(worker)
        first = await gen.__anext__()
        assert first.startswith("event: stage")
        await gen.aclose()
        # Allow threadpool worker to run past disconnect point
        await asyncio.sleep(0.12)

    asyncio.run(consume_early_close())
    assert worker_finished is True
    assert observed_disconnected == [False, False]
