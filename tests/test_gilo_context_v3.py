from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from planner_core.config import Settings
from server.agent.model_contract import canonical_transcript, context_budget, model_capabilities, observed_usage
from server.common.exceptions import BadRequestError, NotFoundError
from server.schemas.coach_conversation import CoachConversationCreate, CoachConversationMessageCreate, CoachConversationUpdate, CoachHistorySearch
from server.services.coach_conversation_service import CoachConversationService
from server.services.conversation_context_builder import ConversationContextBuilder
from tests.test_coach_conversation_service import FakeCoach, _session


def test_default_timeline_is_owned_and_clear_does_not_delete_other_topics():
    with _session() as db:
        service = CoachConversationService(db, coach_service_factory=FakeCoach)
        topic = service.create(user_id=1, payload=CoachConversationCreate(title="独立话题"))
        first = service.get_or_create_default(user_id=1)
        assert first.is_default and first.id != topic.id
        assert service.get_or_create_default(user_id=1).id == first.id
        assert service.get_or_create_default(user_id=2).id != first.id
        with pytest.raises(BadRequestError):
            service.update(user_id=1, conversation_id=first.id, payload=CoachConversationUpdate(status="archived"))
        service.delete(user_id=1, conversation_id=first.id)
        assert service.get_or_create_default(user_id=1).id != first.id
        assert service.get(user_id=1, conversation_id=topic.id).title == "独立话题"


def test_keyset_pages_stay_stable_and_history_search_does_not_feed_the_provider():
    FakeCoach.seen_contexts.clear()
    with _session() as db:
        service = CoachConversationService(db, coach_service_factory=FakeCoach)
        primary = service.get_or_create_default(user_id=1)
        service.send_message(user_id=1, conversation_id=primary.id, payload=CoachConversationMessageCreate(
            client_turn_id="synth-turn01", message="合成阈值早训，识别代号 RUN-A01",
        ))
        old = service.cursor_messages(user_id=1, conversation_id=primary.id, limit=1, before=None)
        recalled = service.send_message(user_id=1, conversation_id=primary.id, payload=CoachConversationMessageCreate(
            client_turn_id="synth-turn02", message="回查对话：RUN-A01",
        ))
        assert "合成阈值早训" in recalled.content and recalled.response.provider_status == "NOT_CALLED"
        assert len(FakeCoach.seen_contexts) == 1
        older = service.cursor_messages(user_id=1, conversation_id=primary.id, limit=1, before=old.next_before)
        assert older.items[0].sequence_no < old.items[0].sequence_no
        anchor = service.around_message(user_id=1, conversation_id=primary.id, message_id=older.items[0].id)
        assert older.items[0].id in {row.id for row in anchor.items}
        assert not service.search_history(user_id=1, conversation_id=primary.id, payload=CoachHistorySearch(keyword="%%")).items
        with pytest.raises(NotFoundError):
            service.search_history(user_id=2, conversation_id=primary.id, payload=CoachHistorySearch(keyword="RUN-A01"))


def test_cancel_invalidates_the_leased_response():
    with _session() as db:
        service = CoachConversationService(db, coach_service_factory=FakeCoach)
        primary = service.get_or_create_default(user_id=1)
        payload = CoachConversationMessageCreate(client_turn_id="cancel-run-001", message="合成取消验证")
        _, pending, _, lease = service._reserve_turn(user_id=1, conversation_id=primary.id, payload=payload)
        status = service.cancel_turn(user_id=1, conversation_id=primary.id, client_turn_id=payload.client_turn_id)
        assert status.message_status == "failed" and status.progress.terminal
        late = FakeCoach(db, tracer=None).query(user_id=1, payload=SimpleNamespace(conversation_context=[]))
        assert not service._complete_turn(assistant_message_id=pending.id, client_turn_id=payload.client_turn_id,
                                          lease_id=lease, response=late)


@pytest.mark.parametrize("days", [30, 90, 180, 365])
def test_raw_history_first_is_token_bounded_and_does_not_duplicate_summary(days):
    now = datetime(2026, 11, 30, tzinfo=timezone.utc)
    messages = [SimpleNamespace(id=index + 1, sequence_no=index + 1, role="user", status="completed",
                                completed_at=now - timedelta(days=days-index), content=f"第 {index} 天的合成对话。" * 8)
                for index in range(days)]
    builder = ConversationContextBuilder(max_messages=512, token_budget=1200, raw_first=True)
    window = builder.build(messages, summary_content="old summary", summary_through=days)
    assert 0 < len(window.messages) < days and window.total_estimated_tokens <= 1200
    assert window.summary_content is None
    assert window.messages[-1].occurred_at == now - timedelta(days=1)


@pytest.mark.parametrize("soft", [32000, 64000, 128000, 256000])
def test_model_modes_cannot_exceed_physical_operating_budget(soft):
    settings = Settings(_env_file=None, COACH_AGENT_BASE_URL="https://api.deepseek.com/v1",
                        COACH_CONTEXT_SOFT_TOKENS=soft, COACH_CONTEXT_HARD_TOKENS=256000)
    known = model_capabilities(settings, "deepseek-v4-flash")
    small = model_capabilities(settings, "unverified-small-model")
    assert known.context_window == 1_000_000
    assert context_budget(settings, known, 800, tools=True).soft_limit == soft
    budget = context_budget(settings, small, 4096, tools=True)
    assert budget.input_limit + budget.output_reserve + budget.tool_reserve + budget.safety_margin <= small.context_window
    assert small.supports_tools is None


def test_wire_contract_rejects_lost_or_orphaned_tool_results_and_keeps_usage_unknown():
    transcript = [{"role": "user", "content": "fixture"},
                  {"role": "assistant", "tool_calls": [{"id": "fixture-read"}]},
                  {"role": "tool", "tool_call_id": "fixture-read", "content": "{}"}]
    assert canonical_transcript(transcript)[-1].response_id == "fixture-read"
    with pytest.raises(ValueError):
        canonical_transcript(transcript[:-1])
    with pytest.raises(ValueError):
        canonical_transcript(transcript[::2])
    assert observed_usage(None)["cache_hit_tokens"] is None
    assert observed_usage(SimpleNamespace(prompt_cache_hit_tokens=0))["cache_hit_tokens"] == 0


def test_generic_restricted_profile_uses_text_json_and_refuses_oversize_without_sending():
    import json
    from server.agent.enums import AgentIntent
    from server.agent.providers.errors import AgentProviderError
    from server.agent.providers.openai_compatible import OpenAICompatibleAgentGateway
    from server.model_tasks import coach_intent_model_profile
    from tests.test_agent_provider_gateway import FakeClient, response, settings

    fake = FakeClient([response(content=json.dumps({"answer": "合成回答"}))])
    cfg = settings(coach_provider_dialect="openai_generic", coach_model_disabled_tools=["fictional-model"],
                   coach_model_text_json_only=["fictional-model"], coach_model_window_overrides={"fictional-model": 8000})
    gateway = OpenAICompatibleAgentGateway(cfg, client_factory=lambda *_: fake)
    profile = coach_intent_model_profile(cfg, AgentIntent.CASUAL_CONVERSATION)
    gateway._request(messages=[{"role": "user", "content": "合成"}], tools=[{"name": "read"}],
                     intent=AgentIntent.CASUAL_CONVERSATION, profile=profile)
    assert not set(fake.completions.calls[0]) & {"response_format", "extra_body", "tools"}
    with pytest.raises(AgentProviderError) as error:
        gateway._request(messages=[{"role": "user", "content": "合成" * 9000}], tools=[],
                         intent=AgentIntent.CASUAL_CONVERSATION, profile=profile)
    assert error.value.code.value == "AGENT_CONTEXT_BUDGET_EXCEEDED"
    assert len(fake.completions.calls) == 1
