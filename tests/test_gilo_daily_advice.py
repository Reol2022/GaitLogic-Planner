"""Offline conversation regressions. No external provider or runner account."""
from datetime import datetime, timedelta
import json
from types import SimpleNamespace as NS

import pytest

from server.agent.coach_analysis_task import resolve_analysis_task
from server.agent.enums import AgentIntent
from server.agent.orchestrator import GaitLogicCoachAgent
from server.agent.professional_training_analysis import analyze_workout, render_available_workouts
from server.agent.providers.openai_compatible import OpenAICompatibleAgentGateway
from server.agent.registry import AgentToolRegistry
from server.agent.schemas import AgentConversationMessage, AgentRequest
from server.agent.training_date_range import parse_race_context
from server.agent.turn_io import TurnIO, bind_turn_io
from server.agent.validator import _focused_claim_errors
from server.model_tasks import ModelTaskType, coach_intent_model_profile, task_model_profile
from server.schemas.coach_agent import StoredCoachQueryRequest
from tests.test_agent_provider_gateway import FakeClient, MetricTool, response
from tests.test_coach_agent_query_service import configured_dependencies, service, settings
from tests.test_gilo_context_v31 import Stream, _piece
from tests.test_gilo_v2_analysis import detail

NOW = datetime.fromisoformat("2026-12-16T10:00:00+08:00")
QUESTIONS = (
    "下周日要比赛了，今天应该跑什么",
    "真的要跑26公里吗",
    "我昨天才跑了3组2k强度，本周六也安排了18公里递增长距离，你确定今天还要跑26公里？",
)


def flash(**kwargs):
    return settings(coach_agent_base_url="https://api.deepseek.com/v1",
                    coach_agent_model="deepseek-v4-flash", deepseek_model="deepseek-v4-flash",
                    coach_agent_thinking_mode="disabled", gilo_thinking_mode="enabled",
                    coach_agent_max_retries=0, **kwargs)


def test_chat_override_is_scoped():
    cfg = flash()
    for intent in (AgentIntent.TODAY_RECOMMENDATION, AgentIntent.PERSONAL_TRAINING_ANALYSIS,
                   AgentIntent.PLAN_ADJUSTMENT_ANALYSIS):
        assert coach_intent_model_profile(cfg, intent).thinking_enabled
    for intent in (AgentIntent.CASUAL_CONVERSATION, AgentIntent.PERSONAL_TRAINING_FACT_QUERY):
        assert not coach_intent_model_profile(cfg, intent).thinking_enabled
    general = coach_intent_model_profile(cfg, AgentIntent.GENERAL_TRAINING_QUESTION)
    assert general.thinking_enabled and general.reasoning_effort == "low"
    for task in (ModelTaskType.PLAN_DESIGN, ModelTaskType.WEEKLY_REVIEW_ANALYSIS,
                 ModelTaskType.AI_PLAN_GENERATION):
        assert not task_model_profile(cfg, task).thinking_enabled


def turn(content, role="user", stamp=NOW):
    return AgentConversationMessage(role=role, content=content, occurred_at=stamp)


def ask(monkeypatch, index, cfg, fake, *, long_history=False):
    deps = configured_dependencies()
    workout = deps.today[2][0]
    workout.planned_content = "E跑"
    workout.planned_distance_km = 26
    gateway = OpenAICompatibleAgentGateway(cfg, client_factory=lambda *_: fake)
    svc = service(monkeypatch, deps=deps, gateway=gateway, configured=cfg)
    svc.clock = lambda: NOW
    history = []
    if long_history:
        for _ in range(8):
            history.extend([turn("旧话题" * 250), turn("旧回复" * 450, "assistant")])
        history.append(turn("本周完整训练计划\n日期\t训练内容\t跑量\tRPE\n周三\t轻松有氧\t10–12km\t2–3",
                            stamp=NOW - timedelta(days=1)))
    for question in QUESTIONS[:index]:
        history.extend([turn(question), turn("可以按原计划执行，下周日是2026-12-20", "assistant")])
    answer = svc.query(user_id=135, payload=StoredCoachQueryRequest(
        message=QUESTIONS[index], conversation_context=history))
    return answer, gateway


@pytest.mark.parametrize("index", range(3))
def test_daily_recheck_survives_hard_limit(monkeypatch, index):
    fake = FakeClient([])
    answer, gateway = ask(monkeypatch, index, flash(coach_context_hard_tokens=8000), fake)
    assert not fake.completions.calls
    assert answer.intent == AgentIntent.TODAY_RECOMMENDATION
    assert answer.status == "DEGRADED"
    assert answer.provider_status == "NOT_CALLED"
    assert gateway.last_response_metadata["provider_response_received"] is False
    assert "2026-12-27" in answer.answer
    assert "AGENT_CONTEXT_BUDGET_EXCEEDED" in [n.code for n in answer.limitations]
    assert answer.today_recommendation.decision == "CONSIDER_ADJUSTMENT"
    assert "26.00 km" in answer.answer
    assert "按原计划执行" not in answer.model_dump_json()
    if index == 2:
        assert "前一次训练" in answer.answer and "关键课" in answer.answer
        assert any(t.tool_name == "get_training_plan_window" for t in answer.tool_calls)


def daily_response(text):
    return response(content=json.dumps(dict(answer=text, summary=text, key_evidence_ids=["evidence_1"],
                                             knowledge_reference_ids=[])), reasoning_content="internal-marker")


def test_daily_review_compacts_old_turns_and_retries_wrong_green_light(monkeypatch):
    fake = FakeClient([daily_response("可以按原计划执行。"), daily_response("建议先核对恢复情况，考虑缩短。")])
    result, gateway = ask(monkeypatch, 2, flash(coach_context_hard_tokens=32000), fake, long_history=True)
    assert result.status == "SUCCEEDED", result.limitations
    assert result.today_recommendation.decision == "CONSIDER_ADJUSTMENT"
    assert result.answer.startswith("今天改跑短距离恢复跑")
    assert "周三是 10–12 公里，正式课表是 26 公里" in result.answer
    assert len(fake.completions.calls) == 2
    assert "final TODAY narrative retry" in fake.completions.calls[1]["messages"][0]["content"]
    for call in fake.completions.calls:
        assert call["extra_body"]["thinking"]["type"] == "enabled"
        assert "temperature" not in call
        assert "tools" not in call
        assert [row["role"] for row in call["messages"]] == ["system", "user"]
        data = json.loads(call["messages"][1]["content"])
        assert data["request"] == QUESTIONS[2]
        context = data["context"]
        assert context["history_partial"]
        assert QUESTIONS[1] in [row["content"] for row in context["conversation_context"]]
        assert context["today_review"]["user_reported_race_date"] == "2026-12-27"
        assert context["today_review"]["effective_decision"] == "CONSIDER_ADJUSTMENT"
        assert context["today_evaluation"]["decision"] == "passed"
        assert context["today_workout"]["distance_or_duration_target"] == "26.00 km"
        assert "internal-marker" not in str(call)
    assert gateway.last_budget["estimated_wire_tokens"] <= 32000
    assert "internal-marker" not in result.model_dump_json()


def test_anchors_user_dates_to_the_original_message():
    assert parse_race_context("本周六有长距离，下周日比赛", NOW).race_date.isoformat() == "2026-12-27"
    assert parse_race_context("这周日比赛", NOW).race_date.isoformat() == "2026-12-20"
    assert parse_race_context("下周日比赛", NOW).race_date.isoformat() == "2026-12-27"
    previous = turn("分析一下我今天的训练", stamp=NOW - timedelta(days=1))
    task = resolve_analysis_task("分析一下", NOW, [previous])
    assert task.kind == "TODAY_WORKOUT_ANALYSIS"
    assert task.window.start_date.isoformat() == "2026-12-15"
    assert resolve_analysis_task("分析一下", NOW, [turn("分析一下我今天的训练", "assistant")]) is None


@pytest.mark.parametrize("thinking", [True, False])
def test_native_stream_reassembles_private_tool_turn_only_when_enabled(thinking):
    events = []
    first, second = _piece(), _piece()
    first.choices[0].delta.reasoning_content = "hidden-"
    second.choices[0].delta.reasoning_content = "marker"
    tool = NS(index=0, id="call-19", function=NS(name="read_metric", arguments='{"value":4}'))
    fake = FakeClient([Stream(first, second, _piece(calls=[tool]), _piece(finish="tool_calls")),
                       Stream(_piece(content='{"answer":"ok"}'), _piece(finish="stop"))])
    cfg = flash().model_copy(update={"gilo_thinking_mode": "enabled" if thinking else "disabled"})
    gateway = OpenAICompatibleAgentGateway(cfg, client_factory=lambda *_: fake)
    registry = AgentToolRegistry()
    registry.register(MetricTool())
    with bind_turn_io(TurnIO(True, lambda: False, lambda kind, data: events.append((kind, data)))):
        result = GaitLogicCoachAgent(gateway=gateway, registry=registry).run(
            AgentRequest(user_id=1001, message="fictional", intent=AgentIntent.EXPLAIN_RUNNER_STATE))
    assert result.status.value == "SUCCEEDED"
    messages = fake.completions.calls[1]["messages"]
    assert messages[2].get("reasoning_content") == ("hidden-marker" if thinking else None)
    assert messages[3]["tool_call_id"] == "call-19"
    assert "hidden-" not in str(events) + result.model_dump_json() + str(gateway.last_response_metadata)


def test_linked_activity_comparison_and_scoped_paces():
    fixture = detail(selected=False)
    fixture["activities"] = [
        {"activity_ref": f"external_activity:{i}", "distance_km": km, "average_pace_seconds_per_km": pace}
        for i, (km, pace) in enumerate([(2.009, 198), (2.005, 200), (2.008, 203), (5.09, 318)], 1)
    ]
    context = NS(training_analysis=[analyze_workout(fixture)], recent_training={}, historical_comparison=None)
    answer = render_available_workouts(context, chinese=True)
    assert "3 条活动各约 2 公里" in answer and "3:18–3:23/km" in answer
    assert "完成了3组" not in answer
    assert not _focused_claim_errors("external_activity:1 实际约2公里，均配3:18/km。建议下次热身3公里。", context)
    assert not _focused_claim_errors("external_activity:1 平均配速198 s/km。", context)
    for line in ("本次总里程为99公里。", "实际平均配速是2:30/km。", "external_activity:1 平均配速203 s/km。"):
        assert _focused_claim_errors(line, context)


def test_weekend_followup_keeps_constraints_and_one_action(monkeypatch):
    deps = configured_dependencies()
    deps.cycle = NS(id=1, name="冬季", blocks=[], start_date=NOW.date(), actual_start_date=None,
                    end_date=NOW.date()+timedelta(days=12), actual_end_date=None, goal="半马",
                    target_race_date=NOW.date()+timedelta(days=11))
    workout = deps.today[2][0]
    workout.planned_distance_km = 26
    workout.focus_note = "降级为 8 公里轻松跑。"
    fake = FakeClient([daily_response("今天建议短距离恢复跑。" + "不追求目标距离。" * 8)])
    cfg = flash(coach_context_hard_tokens=32000)
    gateway = OpenAICompatibleAgentGateway(cfg, client_factory=lambda *_: fake)
    svc = service(monkeypatch, deps=deps, gateway=gateway, configured=cfg)
    svc.clock = lambda: NOW
    result = svc.query(user_id=135, payload=StoredCoachQueryRequest(
        message="所以说今天跑什么，你不要废话", conversation_context=[
            turn("本周六有递增长距离，今天该跑什么"), turn("正式计划是长距离", "assistant"),
            turn("我下周末有一个半马比赛，昨天跑了强度，所以你觉得今天该跑什么"),
            turn("你下周日比赛", "assistant")]))
    assert result.status == "SUCCEEDED", result.limitations
    assert len(result.answer) <= 50 and "8 公里" in result.answer and "26" not in result.answer, result.answer
    messages = fake.completions.calls[0]["messages"]
    assert "Answer style DIRECT" in messages[0]["content"]
    review = json.loads(messages[1]["content"])["context"]["today_review"]
    assert review["reported_race_weekend"] == ["2026-12-26", "2026-12-27"]
    assert review["confirmed_cycle_race_date"] == "2026-12-27" and "race_date_unconfirmed" not in review
    assert review["reported_recent_effort"] and review["reported_upcoming_session"]
    assert {"get_current_training_cycle", "get_training_plan_window"} <= {t.tool_name for t in result.tool_calls}


def test_daily_memory_respects_corrections_and_midnight():
    from server.agent.today_recommendation import today_review
    ctx = NS(current_time=NOW, stored_history=True, conversation_context=[
        turn("昨天跑了强度，本周六还有递增长距离，下周末半马")])
    assert not today_review(ctx, "昨天没跑强度，周六长距离取消了，半马不比了")
    ctx.conversation_context = [turn("昨天跑了强度", stamp=NOW - timedelta(days=1)), turn("昨天跑了强度", "assistant")]
    assert not today_review(ctx, "今天跑什么")


@pytest.mark.parametrize("note", ["降级为26公里", "降级为30km", "降级为8–10公里", "降级为8公里间歇",
    "如果状态很好降级为8公里", "降级为6公里；降级为8公里"])
def test_downgrade_rejects_ambiguous_or_unsafe_numbers(note):
    from server.agent.today_recommendation import _verified_easy_target
    plan = dict(sessions=[{}], training_type="easy", completion_status="not_started",
                distance_or_duration_target="26 km", notes=note)
    assert _verified_easy_target(plan, "CONSIDER_ADJUSTMENT") is None


def test_daily_styles_and_safety_precedence():
    from server.agent.coach_task_classifier import CoachTaskClassifier
    from server.agent.today_recommendation import render_today_answer

    assert CoachTaskClassifier.classify("不要废话", [turn("今天跑什么")]) == AgentIntent.TODAY_RECOMMENDATION
    plan = dict(sessions=[{}], training_type="easy", completion_status="not_started", workout_status="PLANNED",
                date=NOW.date().isoformat(), distance_or_duration_target="8 km", notes="降级为5km")
    ctx = NS(current_time=NOW, today_evaluation={"decision": "passed", "risk_level": "LOW"},
             today_review=None, today_workout=plan)
    assert "8 公里" in render_today_answer(ctx, "今天跑什么，不要废话", "今天按计划轻松跑。")
    ctx.today_review = {"reported_recent_effort": True}
    assert "休息" in render_today_answer(ctx, "今天跑什么", "我建议今天休息。明天再考虑恢复跑。")
    assert "公里" not in render_today_answer(ctx, "今天跑什么", "我建议今天休息。明天再考虑恢复跑。")
    assert render_today_answer(ctx, "为什么", "详细说明" * 100) == "详细说明" * 100
    ctx.today_evaluation["risk_level"] = "HIGH"
    assert "休息" in render_today_answer(ctx, "直接说", "今天轻松跑。")
