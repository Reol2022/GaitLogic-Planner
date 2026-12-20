"""Regression for the 0.17.0 production context-budget failure."""
import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from uuid import uuid4

from server.agent.coach_task_classifier import CoachTaskClassifier
from server.agent.context import AgentContextBuilder
from server.agent.context_budget import logical_context_chars
from server.agent.enums import AgentIntent, AgentToolStatus
from server.agent.knowledge_references import build_knowledge_reference_catalog
from server.agent.providers.openai_compatible import provider_context_payload
from server.agent.required_facts_policy import resolve_required_facts_policy
from server.agent.schemas import AgentLimits, AgentRequest, AgentToolResult, MAX_CONTEXT_JSON_CHARS
from server.agent.tools.factory import build_coach_agent_tool_registry
from server.agent.tools.knowledge_tools import RetrieveTrainingKnowledgeTool
from server.agent.training_context_builder import AgentTrainingContextBuilder, merge_agent_tool_results
from server.domain.decision_context import resolve_decision
from server.services.evidence_judge_service import materialize_agent_evidence
from tests.agent_tool_fakes import FakeDependencies
from tests.test_agent_knowledge_references import knowledge_output
from tests.test_gilo_v2_analysis import detail

NOW = datetime(2026, 12, 20, 21, 4, tzinfo=ZoneInfo("Asia/Shanghai"))
LIMITS = AgentLimits(max_tool_calls=7)


def receipt(name, data):
    return AgentToolResult(tool_call_id=uuid4(), tool_name=name, status=AgentToolStatus.SUCCEEDED, data=data)


def state():
    return {"data_status": "AVAILABLE", "as_of_date": "2026-12-20", "overall_state": "CAUTION",
            "metrics": {"training_load": {"recent": 123}, "recovery_signal": "PARTIAL",
                        "diagnostic_history": [{"day": i, "detail": "s"*420} for i in range(20)]},
            "evidence": [{"metric": "recovery", "value": "PARTIAL"}]}


def recent(count=14, note_length=550):
    rows = [{"date": "2026-12-20", "record_ref": f"workout_log:{i+1}", "distance_km": 5,
             "training_type": "easy", "rpe": 4, "brief_review": "r"*note_length}
            for i in range(count)]
    return {"data_status": "AVAILABLE", "range_start": "2026-12-14", "range_end": "2026-12-20",
            "details_complete": True, "summary": {"total_sessions": count, "total_distance_km": count*5},
            "items": rows, "review_candidates": rows[:2]}


def workout(index):
    output = detail([(1000, 250), (1000, 260)])
    output["record"]["record_ref"] = f"workout_log:{index}"
    output["selected_activity"]["activity_ref"] = f"external_activity:{index+700}"
    for row in output["normalized_segments"]:
        row["activity_ref"] = output["selected_activity"]["activity_ref"]
    output["activities"] = [{"activity_ref": output["selected_activity"]["activity_ref"], "notes": "d"*400}
                            for _ in range(10 if index == 1 else 14)]
    return output


def make_context(message, intent):
    request = AgentRequest(user_id=91, message=message, intent=intent, stored_history=True)
    return AgentContextBuilder(clock=lambda: NOW).build(request)


def test_weekly_context_accepts_production_sized_duplicate_facts_and_distinct_workout_reads():
    context = make_context("分析一下本周训练", AgentIntent.PERSONAL_TRAINING_ANALYSIS)
    facts = [receipt("get_recent_training", recent()), receipt("get_runner_state", state())]
    context = merge_agent_tool_results(context, facts, limits=LIMITS)
    details = [receipt("get_workout_detail", workout(1)), receipt("get_workout_detail", workout(2))]
    for result in details:
        context = merge_agent_tool_results(context, [result], limits=LIMITS)
    assert len(json.dumps(context.model_dump(mode="json"), ensure_ascii=False)) > MAX_CONTEXT_JSON_CHARS
    assert logical_context_chars(context.model_dump(mode="json")) < MAX_CONTEXT_JSON_CHARS
    assert len(context.tool_results) == 4
    assert context.recent_training["summary"]["total_distance_km"] == 70
    assert context.tool_results[-2].data["record"]["record_ref"] == "workout_log:1"
    assert context.tool_results[-1].data["record"]["record_ref"] == "workout_log:2"
    catalog = materialize_agent_evidence(context)
    assert any(item.source_ref == f"tool:get_recent_training:{facts[0].tool_call_id}" for item in catalog)
    assert any(item.source_ref == f"tool:get_runner_state:{facts[1].tool_call_id}" for item in catalog)
    payload = provider_context_payload(context)
    assert payload["recent_training"]["summary"]["total_distance_km"] == 70
    assert payload["tool_results"][-2]["data"]["record"]["record_ref"] == "workout_log:1"


def test_budget_compacts_real_unique_payload_before_validation_and_retains_summary_and_receipt():
    context = make_context("分析一下本周训练", AgentIntent.PERSONAL_TRAINING_ANALYSIS)
    result = receipt("get_recent_training", recent(50, 1400))
    assert len(json.dumps(result.data)) > MAX_CONTEXT_JSON_CHARS
    compact = merge_agent_tool_results(context, [result], limits=LIMITS)
    assert compact.recent_training["summary"]["total_distance_km"] == 250
    assert compact.recent_training["details_complete"] is False
    assert compact.tool_results[0].tool_call_id == result.tool_call_id
    assert compact.tool_results[0].data == compact.recent_training
    assert any(notice.code == "CONTEXT_TRIMMED" for notice in compact.limitations)
    rpe = [item for item in materialize_agent_evidence(compact) if item.domain == "subjective_fatigue"]
    if rpe:
        assert all(item.coverage.value == "PARTIAL" for item in rpe)


def test_today_and_weekly_builder_keep_tool_receipts_and_knowledge():
    limits = LIMITS
    tool = RetrieveTrainingKnowledgeTool(lambda: None)
    registry = build_coach_agent_tool_registry(FakeDependencies(), limits=limits, knowledge_tool=tool)
    seen = []

    def invoke(name, arguments, context, **kwargs):
        seen.append((name, arguments))
        values = {
            "get_runner_state": state(),
            "get_recent_training": recent(),
            "get_today_workout": {"date": "2026-12-20", "workout_status": "PLANNED", "data_status": "AVAILABLE",
                                  "title": "长距离", "distance_or_duration_target": "20 km"},
            "get_training_data_quality": {"data_status": "PARTIAL"},
            "evaluate_today_workout": {"data_status": "AVAILABLE", "decision": "consider_adjustment", "risk_level": "LOW"},
            "retrieve_training_knowledge": knowledge_output().model_dump(mode="json"),
        }
        if name == "get_workout_detail":
            return receipt(name, workout(int(arguments["record_ref"].split(":")[1])))
        return receipt(name, values[name])

    registry.invoke = invoke
    builder = AgentTrainingContextBuilder(registry=registry, clock=lambda: NOW, limits=limits)
    message = "结合本周的训练，你觉得今天该练什么"
    intent = CoachTaskClassifier.classify(message)
    assert intent == AgentIntent.TODAY_RECOMMENDATION
    response = builder.build(AgentRequest(user_id=91, message=message, intent=intent, stored_history=True))
    assert response.today_evaluation["decision"] == "consider_adjustment"
    assert response.runner_state and response.recent_training and response.today_workout
    assert len(response.tool_results) == 6
    assert "knowledge_1" in build_knowledge_reference_catalog(response).items
    assert any(name == "get_recent_training" and args["range_kind"] == "CURRENT_CALENDAR_WEEK" for name, args in seen)
    seen.clear()
    message = "分析一下本周训练"
    response = builder.build(AgentRequest(user_id=91, message=message, intent=CoachTaskClassifier.classify(message), stored_history=True))
    assert response.analysis_task == "PERIOD_ANALYSIS"
    assert [r.tool_name for r in response.tool_results] == ["get_recent_training","get_runner_state","get_workout_detail","get_workout_detail"]
    assert len(response.training_analysis) == 2


def test_today_asks_for_coaching_while_explicit_plan_and_actual_queries_keep_fact_path():
    for message in ("今天练什么", "今天该练什么", "结合本周的训练，你觉得今天该练什么", "分析这周训练，今天怎么跑"):
        assert CoachTaskClassifier.classify(message) == AgentIntent.TODAY_RECOMMENDATION
        decision = resolve_decision(message, NOW, "turn-test", None)
        assert decision.task_type == "DAY_PLAN" and decision.user_intent == "recommend"
    for message in ("今天的正式课表是什么", "今天计划练什么", "今天跑了什么", "今天跑了多少公里"):
        assert CoachTaskClassifier.classify(message) == AgentIntent.PERSONAL_TRAINING_FACT_QUERY
    monday = NOW - timedelta(days=3)
    policy = resolve_required_facts_policy(intent=AgentIntent.TODAY_RECOMMENDATION,
        message="结合本周训练，今天该练什么", current_time=monday)
    recent_args = next(args for name,args in policy.tool_preloads if name=="get_recent_training")
    assert recent_args["start_date"] == "2026-12-14" and recent_args["end_date"] == "2026-12-17"


def test_different_recent_windows_are_not_deduplicated():
    context = make_context("训练对比", AgentIntent.PERSONAL_TRAINING_ANALYSIS)
    first = recent(3, 100)
    second = {**recent(4, 100), "range_start": "2026-12-07", "range_end": "2026-12-13"}
    context = merge_agent_tool_results(context, [receipt("get_recent_training", first), receipt("get_recent_training", second)])
    assert context.tool_results[0].data == first
    assert context.tool_results[1].data == second
    facts = [item for item in materialize_agent_evidence(context) if item.domain == "training_volume"]
    assert {item.period_start for item in facts} == {date(2026,12,7),date(2026,12,14)}
