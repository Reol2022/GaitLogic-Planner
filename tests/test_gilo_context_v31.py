import asyncio
from datetime import datetime
from time import perf_counter
from types import SimpleNamespace as NS

import pytest
from sqlalchemy import select

from planner_core.database.models import CoachConversation
from server.agent.context import AgentContextBuilder
from server.agent.enums import AgentIntent
from server.agent.providers.native_stream import fold_chat_stream
from server.agent.providers.openai_compatible import provider_context_payload
from server.agent.schemas import AgentConversationMessage, AgentRequest
from server.agent.turn_io import TurnCancelled, TurnIO, bind_turn_io
from server.schemas.coach_conversation import CoachConversationCreate, CoachConversationMessageCreate
from server.services.coach_conversation_service import CoachConversationService
from server.services.coach_history_recall import compaction_target
from server.services.coach_sse import stream_coach_turn
from tests.test_coach_conversation_service import FakeCoach, _session


def test_stored_history_does_not_consume_the_canonical_facts_character_cap():
    rows = [AgentConversationMessage(role="user", content="合成对话内容" * 25) for _ in range(365)]
    with pytest.raises(ValueError):
        AgentRequest(user_id=1, message="合成测试", intent=AgentIntent.CASUAL_CONVERSATION,
                     conversation_context=rows)
    trusted = AgentRequest(user_id=1, message="合成测试", intent=AgentIntent.CASUAL_CONVERSATION,
                           stored_history=True, conversation_context=rows)
    context = AgentContextBuilder().build(trusted)
    assert len(context.conversation_context) == 365
    assert "stored_history" not in provider_context_payload(context)


def test_compaction_checks_at_eighty_percent_and_does_not_repeat():
    rows = [NS(sequence_no=i, content="合" * 100) for i in range(1, 9)]
    assert compaction_target(rows[:-1], budget=1000, fraction=.8, covered=0) is None
    assert compaction_target(rows, budget=1000, fraction=.8, covered=0) == 2
    assert compaction_target(rows, budget=1000, fraction=.8, covered=2) is None


def test_stream_and_json_share_ai_admission(monkeypatch):
    from server.security import admission

    charges, leases = [], []
    monkeypatch.setattr(admission, "get_settings", lambda: NS(security_controls_enabled=True, security_rate_limits={}))
    monkeypatch.setattr(admission, "factory_for", lambda request: None)
    monkeypatch.setattr(admission, "consume", lambda factory, entries: charges.append(entries))
    monkeypatch.setattr(admission, "acquire", lambda factory, entries: leases.append(entries) or ["lease"])
    for endpoint in ("messages", "stream"):
        request = NS(method="POST", url=NS(path=f"/api/coach/conversations/synthetic/{endpoint}"), scope={})
        admission.user_admission(request, 7)
        admission.user_admission(request, 7)
    assert charges == [[("coach_minute", "user:7"), ("coach_day", "user:7")]] * 2
    assert leases == [[("ai:user:7", 1), ("ai:global", 10)]] * 2


def test_current_goal_comparison_passes_original_separately_even_inside_raw_window():
    class Capture(FakeCoach):
        seen = []

        def query(self, *, user_id, payload):
            Capture.seen.append(payload)
            return super().query(user_id=user_id, payload=payload)

    with _session() as db:
        service = CoachConversationService(db, coach_service_factory=Capture)
        main = service.get_or_create_default(user_id=1)
        service.send_message(user_id=1, conversation_id=main.id, payload=CoachConversationMessageCreate(
            client_turn_id="historical-seed", message="之前候选半马目标是88分钟。",
        ))
        service.send_message(user_id=1, conversation_id=main.id, payload=CoachConversationMessageCreate(
            client_turn_id="historical-compare", message="还记得之前讨论的半马吗？与当前正式目标相比呢？",
        ))
    assert Capture.seen[-1].intent == AgentIntent.PERSONAL_TRAINING_ANALYSIS
    assert "88分钟" in Capture.seen[-1].historical_recall


def test_natural_goal_recall_quotes_the_users_own_prior_statement():
    with _session() as db:
        service = CoachConversationService(db, coach_service_factory=FakeCoach)
        topic = service.get_or_create_default(user_id=1)
        service.send_message(user_id=1, conversation_id=topic.id, payload=CoachConversationMessageCreate(
            client_turn_id="goal-source", message="我此前的半马目标是合成的88分钟。",
        ))
        result = service.send_message(user_id=1, conversation_id=topic.id, payload=CoachConversationMessageCreate(
            client_turn_id="goal-recall", message="我之前告诉过你我的目标是什么？",
        ))
        assert result.response.provider_status == "NOT_CALLED"
        assert "半马目标是合成的88分钟" in result.response.answer


def _piece(*, content=None, calls=(), finish=None, usage=None):
    return NS(model="synthetic", usage=usage, choices=[NS(
        delta=NS(content=content, tool_calls=calls), finish_reason=finish,
    )])


class Stream:
    def __init__(self, *chunks):
        self.chunks = chunks
        self.closed = False

    def __iter__(self):
        return iter(self.chunks)

    def close(self):
        self.closed = True


def test_native_tool_deltas_join_and_do_not_publish_payload():
    events = []
    io = TurnIO(True, lambda: False, lambda kind, body: events.append((kind, body)))
    stream = Stream(
        _piece(calls=[NS(index=0, id="provider-7", function=NS(name="read", arguments='{"x":'))]),
        _piece(calls=[NS(index=0, id=None, function=NS(name=None, arguments='42}'))]),
        _piece(finish="tool_calls", usage=NS(prompt_tokens=20)),
    )
    with bind_turn_io(io):
        response = fold_chat_stream(stream, io, output_limit=300, started=perf_counter())
    assert response.choices[0].message.tool_calls[0].function.arguments == '{"x":42}'
    assert [kind for kind, _ in events] == ["provider_first_delta", "usage", "provider_finished"]
    assert "provider-7" not in str(events) and '42}' not in str(events)
    assert stream.closed


def test_native_cancel_closes_stream_without_final():
    events = []
    io = TurnIO(True, lambda: bool(events), lambda kind, body: events.append(kind))
    stream = Stream(_piece(content="unverified"), _piece(finish="stop"))
    with bind_turn_io(io), pytest.raises(TurnCancelled):
        fold_chat_stream(stream, io, output_limit=300, started=perf_counter())
    assert stream.closed and events == ["provider_first_delta"]


def test_sse_end_to_end_local_recall_and_publication(tmp_path):
    # The HTTP adapter uses a separate worker-owned Session; use an owned
    # file SQLite database so it actually hits that boundary.
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from sqlalchemy.schema import CreateTable
    from planner_core.database.models import CoachMessage, UserAccount

    engine = create_engine("sqlite:///" + (tmp_path / "coal.db").as_posix())
    with engine.begin() as conn:
        for table in (UserAccount.__table__, CoachConversation.__table__, CoachMessage.__table__):
            ddl = str(CreateTable(table).compile(dialect=engine.dialect)).replace(" ON UPDATE CURRENT_TIMESTAMP", "")
            conn.exec_driver_sql(ddl)
    with Session(engine) as session:
        session.add(UserAccount(id=1, username="synthetic-native", password_hash="unused", status="active"))
        session.commit()
        service = CoachConversationService(session, coach_service_factory=FakeCoach, now=lambda: datetime(2026, 10, 12))
        default = service.get_or_create_default(user_id=1)
        service.send_message(user_id=1, conversation_id=default.id, payload=CoachConversationMessageCreate(
            client_turn_id="initial-hm-01", message="上次半马赛后讨论，下次先休息，再做轻松跑。",
        ))

    def worker(emit, cancelled):
        with Session(engine) as session:
            return CoachConversationService(session, coach_service_factory=FakeCoach, now=lambda: datetime(2026, 11, 15)).send_message(
                user_id=1, conversation_id=default.id, emit=emit, disconnected=cancelled,
                payload=CoachConversationMessageCreate(client_turn_id="recall-hm-001", message="还记得上个月讨论的半马吗？"),
            )

    async def collect():
        return [item async for item in stream_coach_turn(worker)]

    events = asyncio.run(collect())
    assert events[0].startswith("event: stage")
    assert "半马赛后讨论" not in "".join(events[:-1])
    assert events[-1].startswith("event: final") and "不是当前训练事实" in events[-1] and "半马赛后讨论" in events[-1]
    engine.dispose()


def test_erasure_invalidates_summary_and_echoes_without_reusing_sequence():
    with _session() as db:
        service = CoachConversationService(db, coach_service_factory=FakeCoach)
        primary = service.get_or_create_default(user_id=1)
        service.send_message(user_id=1, conversation_id=primary.id, payload=CoachConversationMessageCreate(
            client_turn_id="erase-source1", message="间歇训练用合成标识 RECALL-ERASE",
        ))
        original = service.cursor_messages(user_id=1, conversation_id=primary.id, limit=4, before=None).items[0]
        service.send_message(user_id=1, conversation_id=primary.id, payload=CoachConversationMessageCreate(
            client_turn_id="erase-echo0001", message="回查对话：RECALL-ERASE",
        ))
        conversation = db.scalar(select(CoachConversation).where(CoachConversation.public_id == primary.id))
        service._refresh_context_summary(conversation_id=conversation.id, through=2)
        assert conversation.context_summary_version > 0
        service.erase_message(user_id=1, conversation_id=primary.id, message_id=original.id)
        db.refresh(conversation)
        assert conversation.context_summary_json is None and conversation.context_summary_lease_id is None
        remaining = service.cursor_messages(user_id=1, conversation_id=primary.id, limit=10, before=None).items
        assert all(row.role != "assistant" for row in remaining)
        result = service.send_message(user_id=1, conversation_id=primary.id, payload=CoachConversationMessageCreate(
            client_turn_id="after-erasure", message="还记得之前讨论的间歇吗？",
        ))
        assert "没找到" in result.content
        assert max(row.sequence_no for row in service.cursor_messages(
            user_id=1, conversation_id=primary.id, limit=10, before=None,
        ).items) > 4
