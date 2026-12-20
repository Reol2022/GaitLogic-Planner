from __future__ import annotations

from types import SimpleNamespace

import pytest

from planner_core.config import Settings
from planner_core.enums import WorkoutMainTypeNormalized
from server.agent.enums import AgentIntent, AgentRiskLevel
from server.agent.errors import AgentErrorCode
from server.agent.gateway import MockAgentLLMGateway
from server.agent.providers.errors import AgentProviderError
from server.agent.schemas import (
    AgentModelOutput,
    AgentNotice,
    AgentTodayRecommendation,
    AgentToolInvocation,
)
from server.agent.tools.knowledge_tools import RetrieveTrainingKnowledgeTool
from server.agent.tools.dependencies import CoachAgentToolDependencies
from server.schemas.coach_agent import CoachQueryRequest
from server.services.coach_agent_query_service import CoachAgentQueryService
from server.observability.tracing import InMemoryTraceSink, SafeTracer
from server.services.coach_agent_usage_service import CoachAgentRateLimiter
from server.common.exceptions import TooManyRequestsError
from tests.agent_tool_fakes import FakeDependencies, NOW


def settings(**updates) -> Settings:
    values = {
        "COACH_AGENT_ENABLED": True,
        "COACH_AGENT_API_KEY": "fictional-key",
        "COACH_AGENT_BASE_URL": "https://api.example.com/v1",
        "COACH_AGENT_MODEL": "fictional-model",
        "COACH_AGENT_COOLDOWN_SECONDS": 0,
    }
    values.update({key.upper(): value for key, value in updates.items()})
    return Settings(_env_file=None, **values)


def configured_dependencies() -> FakeDependencies:
    deps = FakeDependencies()
    workout = SimpleNamespace(
        main_type_normalized=WorkoutMainTypeNormalized.easy,
        planned_content="Fictional easy run",
        planned_distance_km=None,
        target_pace_text=None,
        focus_note="Fictional focus",
        workout_log=None,
    )
    deps.today = (NOW.date(), SimpleNamespace(id=1), [workout])
    deps.evaluation = SimpleNamespace(
        data_limited=False,
        validation_status="passed",
        summary=SimpleNamespace(blocking=0, high=0, caution=0),
        evaluation=SimpleNamespace(
            matched_rules=[
                SimpleNamespace(
                    rule_code="FICTIONAL_RULE", severity="info", action="show_info",
                    explanation="Existing evidence.", output={"evidence": ["existing_metric"]},
                )
            ]
        ),
        message="Existing evidence.",
    )
    return deps


def model_output() -> AgentModelOutput:
    return AgentModelOutput(
        intent=AgentIntent.TODAY_RECOMMENDATION,
        answer="Proceed with the existing fictional plan.",
        summary="Proceed with the existing plan.",
        risk_level=AgentRiskLevel.UNKNOWN,
        limitations=[AgentNotice(code="DATA_LIMITED", message="Some fields are unavailable.")],
        today_recommendation=AgentTodayRecommendation(
            decision="PROCEED",
            planned_workout_status="PLANNED",
            headline="Proceed with the existing fictional plan.",
            key_evidence=["FICTIONAL_RULE"],
            data_quality="UNKNOWN",
        ),
    )


def service(monkeypatch, *, gateway=None, configured=None, deps=None, recorder=None, tracer=None):
    dependencies = deps or configured_dependencies()
    monkeypatch.setattr(
        CoachAgentToolDependencies,
        "from_session",
        classmethod(lambda cls, db: dependencies),
    )
    return CoachAgentQueryService(
        object(),
        settings=configured or settings(),
        gateway=gateway,
        rate_limiter=CoachAgentRateLimiter(daily_limit=30, cooldown_seconds=0),
        usage_recorder=recorder,
        clock=lambda: NOW,
        tracer=tracer,
    )


@pytest.mark.parametrize("question", [
    "请评价我朋友今天的阈值训练。",
    "请帮我复盘我的队友昨天的间歇。",
    "Please evaluate my friend’s threshold session today.",
])
def test_third_person_analysis_does_not_use_account_data(monkeypatch, question):
    deps = configured_dependencies()
    gateway = MockAgentLLMGateway(model_output())

    response = service(monkeypatch, gateway=gateway, deps=deps).query(
        user_id=1301, payload=CoachQueryRequest(message=question),
    )

    assert response.provider_status == "NOT_CALLED"
    assert response.tool_calls == []
    assert gateway.call_count == 0
    assert deps.seen_user_ids == []


def test_service_builds_server_identity_and_returns_provider_success(monkeypatch) -> None:
    deps = configured_dependencies()
    result = service(monkeypatch, gateway=MockAgentLLMGateway(model_output()), deps=deps).query(
        user_id=1301,
        payload=CoachQueryRequest(message="What should I run today?", intent=AgentIntent.TODAY_RECOMMENDATION),
    )
    assert result.status == "SUCCEEDED"
    assert result.provider_status == "SUCCEEDED"
    assert result.today_recommendation.decision == "PROCEED"
    assert set(deps.seen_user_ids) == {1301}
    assert "user_id" not in result.model_dump_json()


def test_provider_failure_and_disabled_provider_use_deterministic_fallback(monkeypatch) -> None:
    failed = service(
        monkeypatch,
        gateway=MockAgentLLMGateway(model_output(), error=RuntimeError("private provider detail")),
    ).query(
        user_id=1302,
        payload=CoachQueryRequest(message="今天跑什么？", intent=AgentIntent.TODAY_RECOMMENDATION),
    )
    assert failed.status == "DEGRADED"
    assert failed.provider_status == "FAILED"
    assert failed.today_recommendation.decision == "PROCEED"
    assert "Fictional easy run" in failed.answer and "PROCEED" not in failed.answer
    assert "private provider detail" not in failed.model_dump_json()

    disabled = service(
        monkeypatch,
        configured=settings(coach_agent_enabled=False),
    ).query(
        user_id=1303,
        payload=CoachQueryRequest(message="今天跑什么？", intent=AgentIntent.TODAY_RECOMMENDATION),
    )
    assert disabled.status == "DEGRADED"
    assert disabled.provider_status == "DISABLED"


@pytest.mark.parametrize("kind, expected", [
    ("rest", "休息日"), ("empty", "没有可用的正式课表"), ("ambiguous", "哪天"),
])
def test_plan_query_without_model_handles_rest_empty_and_ambiguous(monkeypatch, kind, expected):
    deps = configured_dependencies()
    if kind == "rest":
        deps.today[2][0].main_type_normalized = WorkoutMainTypeNormalized.rest
    elif kind == "empty":
        deps.today[2].clear()
    response = service(monkeypatch, deps=deps, configured=settings(coach_agent_enabled=False)).query(
        user_id=1303, payload=CoachQueryRequest(message="那原计划是什么啊" if kind == "ambiguous" else "今天的正式课表是什么"))
    assert response.status == "SUCCEEDED" and response.provider_status == "NOT_CALLED"
    assert expected in response.answer and "按原计划执行" not in response.answer
    assert [call.tool_name for call in response.tool_calls] == ([] if kind == "ambiguous" else ["get_today_workout"])


def test_provider_safe_error_code_is_retained_in_degraded_response(monkeypatch) -> None:
    result = service(
        monkeypatch,
        gateway=MockAgentLLMGateway(
            model_output(),
            error=AgentProviderError(AgentErrorCode.AGENT_PROVIDER_UNAVAILABLE),
        ),
    ).query(
        user_id=1304,
        payload=CoachQueryRequest(message="fictional", intent=AgentIntent.EXPLAIN_RUNNER_STATE),
    )

    assert result.status == "DEGRADED"
    assert {item.code for item in result.limitations} >= {
        "MODEL_EXPLANATION_UNAVAILABLE",
        AgentErrorCode.AGENT_PROVIDER_UNAVAILABLE.value,
    }


def test_query_trace_contains_request_tool_provider_and_fallback_without_content(monkeypatch) -> None:
    sink = InMemoryTraceSink()
    result = service(
        monkeypatch,
        gateway=MockAgentLLMGateway(
            model_output(), error=RuntimeError("private provider body")
        ),
        tracer=SafeTracer(sink),
    ).query(
        user_id=1399,
        payload=CoachQueryRequest(
            message="private fictional request body",
            intent=AgentIntent.TODAY_RECOMMENDATION,
        ),
    )
    assert result.status == "DEGRADED"
    root = next(item for item in sink.spans if item.component == "coach_api")
    assert root.parent_span_id is None
    assert any(item.component == "tool" for item in sink.spans)
    assert any(item.component == "provider" and item.status == "FAILED" for item in sink.spans)
    fallback = next(item for item in sink.spans if item.component == "fallback")
    assert fallback.fallback is True
    assert fallback.metadata["fallback_reason"] == "AGENT_RESPONSE_UNAVAILABLE"
    rendered = str([(item.metadata, item.error_code) for item in sink.spans])
    assert "private fictional request body" not in rendered
    assert "private provider body" not in rendered
    assert "1399" not in rendered


def test_weekly_intent_is_available_to_the_coach_runtime(monkeypatch) -> None:
    deps = configured_dependencies()
    gateway = MockAgentLLMGateway(model_output())
    result = service(monkeypatch, gateway=gateway, deps=deps).query(
        user_id=1304,
        payload=CoachQueryRequest(message="Review this week", intent=AgentIntent.WEEKLY_REVIEW),
    )
    assert result.status in {"SUCCEEDED", "DEGRADED"}
    assert result.provider_status in {"SUCCEEDED", "FAILED"}
    assert gateway.call_count >= 1


def test_optional_intent_is_inferred_server_side(monkeypatch) -> None:
    result = service(monkeypatch, gateway=MockAgentLLMGateway(model_output())).query(
        user_id=1305,
        payload=CoachQueryRequest(message="What should I run today?"),
    )
    assert result.intent == AgentIntent.TODAY_RECOMMENDATION


def test_personal_analysis_exposes_safe_fact_range_and_deduplicates_notices(monkeypatch) -> None:
    deps = configured_dependencies()
    deps.recent = deps.recent.model_copy(update={
        "total_sessions": 1,
        "total_distance_km": 8,
        "items": [],
        "unresolved_activity_count": 1,
    })
    duplicate = AgentNotice(code="SYNTHETIC_NOTICE", message="Synthetic limitation.")
    output = AgentModelOutput(
        intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS,
        answer="已读取请求范围内的训练事实，并保留关联限制。",
        summary="训练事实已读取。",
        risk_level=AgentRiskLevel.UNKNOWN,
        warnings=[duplicate],
        limitations=[duplicate],
    )
    result = service(monkeypatch, gateway=MockAgentLLMGateway(output), deps=deps).query(
        user_id=1305,
        payload=CoachQueryRequest(message="读取本月训练并分析"),
    )
    assert result.training_fact_context is not None
    assert result.training_fact_context.range_start.isoformat() == "2026-07-01"
    assert result.training_fact_context.range_end.isoformat() == "2026-07-22"
    assert result.training_fact_context.range_label == "本月截至当前日期"
    assert {item.code for item in result.warnings} & {"SYNTHETIC_NOTICE"}
    assert "SYNTHETIC_NOTICE" not in {item.code for item in result.limitations}


def test_tool_failure_degrades_instead_of_claiming_complete_data(monkeypatch) -> None:
    deps = configured_dependencies()

    def fail(_user_id: int):
        raise RuntimeError("private database detail")

    setattr(deps, "current_runner_state", fail)
    result = service(monkeypatch, gateway=MockAgentLLMGateway(model_output()), deps=deps).query(
        user_id=1306,
        payload=CoachQueryRequest(message="today", intent=AgentIntent.TODAY_RECOMMENDATION),
    )
    assert result.status == "DEGRADED"
    assert result.limitations


def test_knowledge_failure_preserves_deterministic_today_result(monkeypatch) -> None:
    class ExplodingRetriever:
        def retrieve(self, _request):
            raise RuntimeError("private index failure")

    knowledge_tool = RetrieveTrainingKnowledgeTool(lambda: ExplodingRetriever())
    monkeypatch.setattr(
        "server.services.coach_agent_query_service.build_configured_knowledge_tool",
        lambda _settings: knowledge_tool,
    )
    call = AgentToolInvocation(
        tool_name="retrieve_training_knowledge",
        arguments={"query": "疲劳时如何理解训练安排？"},
    )
    gateway = MockAgentLLMGateway(
        [
            AgentModelOutput(
                intent=AgentIntent.TODAY_RECOMMENDATION,
                tool_calls=[call],
            ),
            model_output(),
        ]
    )
    result = service(
        monkeypatch,
        gateway=gateway,
        configured=settings(
            COACH_AGENT_KNOWLEDGE_RETRIEVAL_ENABLED=True,
            COACH_AGENT_KNOWLEDGE_INDEX_ID="knowledge-1234567890abcdef12345678",
        ),
    ).query(
        user_id=1310,
        payload=CoachQueryRequest(
            message="今天怎么训练？",
            intent=AgentIntent.TODAY_RECOMMENDATION,
        ),
    )
    assert result.status == "DEGRADED"
    assert result.today_recommendation is not None
    assert result.today_recommendation.decision == "PROCEED"
    assert result.knowledge_references == []
    assert "private index failure" not in result.model_dump_json()
    assert any(
        item.code == "KNOWLEDGE_RETRIEVAL_UNAVAILABLE"
        for item in result.limitations
    )


def test_usage_recorder_receives_only_safe_operational_fields(monkeypatch) -> None:
    class Recorder:
        def __init__(self):
            self.kwargs = None

        def record(self, **kwargs):
            self.kwargs = kwargs

    recorder = Recorder()
    service(monkeypatch, gateway=MockAgentLLMGateway(model_output()), recorder=recorder).query(
        user_id=1307,
        payload=CoachQueryRequest(message="private fictional prompt", intent=AgentIntent.TODAY_RECOMMENDATION),
    )
    assert set(recorder.kwargs) == {"provider", "model", "usage", "status"}
    assert "private fictional prompt" not in str(recorder.kwargs)


def test_usage_failure_does_not_change_answer(monkeypatch) -> None:
    class BrokenRecorder:
        def record(self, **_kwargs):
            raise RuntimeError("usage backend unavailable")

    result = service(
        monkeypatch,
        gateway=MockAgentLLMGateway(model_output()),
        recorder=BrokenRecorder(),
    ).query(
        user_id=1308,
        payload=CoachQueryRequest(message="today", intent=AgentIntent.TODAY_RECOMMENDATION),
    )
    assert result.status == "SUCCEEDED"


def test_quota_failure_happens_before_context_or_provider(monkeypatch) -> None:
    class RejectingLimiter:
        def check_and_consume(self, _user_id: int) -> None:
            raise TooManyRequestsError("fictional quota reached")

    deps = configured_dependencies()
    gateway = MockAgentLLMGateway(model_output())
    result_service = service(monkeypatch, gateway=gateway, deps=deps)
    result_service.rate_limiter = RejectingLimiter()
    with pytest.raises(TooManyRequestsError):
        result_service.query(
            user_id=1309,
            payload=CoachQueryRequest(
                message="today",
                intent=AgentIntent.TODAY_RECOMMENDATION,
            ),
        )
    assert gateway.call_count == 0
    assert deps.seen_user_ids == []
