from datetime import datetime
from zoneinfo import ZoneInfo

from server.agent.coach_task_classifier import CoachTaskClassifier
from server.agent.coaching_task_policy import response_decision_contract, task_response_instructions
from server.agent.enums import AgentIntent
from server.agent.prompts import build_coach_agent_system_prompt
from server.agent.required_facts_policy import resolve_required_facts_policy
from server.agent.schemas import AgentContext
from server.agent.training_date_range import parse_race_context
from server.domain.decision_context import resolve_decision
from uuid import uuid4

NOW = datetime(2026, 12, 21, 20, tzinfo=ZoneInfo("Asia/Shanghai"))
QUESTION = "下周日比赛，27号合成半马，接下来几天怎么训练"


def test_specific_race_day_disambiguates_colloquial_weekday():
    race = parse_race_context(QUESTION, NOW)
    assert race.race_date.isoformat() == "2026-12-27"
    assert parse_race_context("下周日比赛", NOW).race_date.isoformat() == "2027-01-03"
    assert parse_race_context("12月19日有训练，下周日半马", NOW).race_date.isoformat() == "2027-01-03"
    decision = resolve_decision(QUESTION, NOW, "synthetic-turn", None)
    assert decision.pending_constraints["race_date"] == "2026-12-27"


def test_race_schedule_routes_to_plan_discussion_and_bounded_recent_context():
    intent = CoachTaskClassifier.classify(QUESTION)
    assert intent == AgentIntent.PLAN_ADJUSTMENT_ANALYSIS
    policy = resolve_required_facts_policy(intent=intent, message=QUESTION, current_time=NOW)
    preloads = dict(policy.tool_preloads)
    assert preloads["get_recent_training"]["start_date"] == "2026-12-15"
    assert preloads["get_recent_training"]["end_date"] == "2026-12-21"
    assert preloads["get_training_plan_window"]["end_date"] == "2026-12-27"
    assert preloads["get_training_data_quality"]["window_days"] == 7
    assert {"get_runner_state", "get_current_training_cycle", "get_training_plan_window"} <= preloads.keys()


def test_period_instructions_prioritize_judgment_and_keep_safety():
    result = build_coach_agent_system_prompt(intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS,
        message="分析一下上周训练", analysis_task="PERIOD_ANALYSIS")
    assert "minimum decisive evidence" in result
    assert "Required safety warnings" in result
    assert "Never invent runner data" in result
    assert "Do not provide medical diagnosis" in result
    assert task_response_instructions(AgentIntent.CASUAL_CONVERSATION, "你好") == ""


def test_decision_contract_distinguishes_declaration_and_formal_race_date():
    context = AgentContext(user_id=990001, request_id=uuid4(), intent=AgentIntent.PLAN_ADJUSTMENT_ANALYSIS,
        current_time=NOW, timezone="Asia/Shanghai", current_cycle={"target_race_date":"2027-01-03"})
    contract = response_decision_contract(context, QUESTION)
    assert contract["requested_race_date"] == "2026-12-27"
    assert contract["formal_race_date"] == "2027-01-03"
    assert contract["date_conflict"]
    assert contract["business_authority"] == "discussion only; no plan edits"


def test_third_party_race_query_never_routes_to_personal_plan():
    assert CoachTaskClassifier.classify("我朋友下周日比赛，27号半马，接下来几天怎么训练") == AgentIntent.CASUAL_CONVERSATION

def test_period_projection_preserves_safety_and_omits_unrelated_rolling_metrics():
    from server.agent.coaching_task_policy import project_coaching_context
    context = AgentContext(user_id=990001, request_id=uuid4(), intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS,
        current_time=NOW, timezone="Asia/Shanghai", analysis_task="PERIOD_ANALYSIS",
        recent_training={"range_kind":"PREVIOUS_CALENDAR_WEEK"})
    payload = {"runner_state":{"metrics":{"distance_7d_km":72, "distance_28d_km":290,
        "recovery_freshness":"PARTIAL", "resting_heart_rate_bpm":49},
        "warnings":[{"code":"SYNTHETIC_WARNING","message":"合成风险提醒"}],
        "hard_blockers":["SYNTHETIC_BLOCK"]}, "evidence_assessments":[{"domain":"recovery"}]}
    projected=project_coaching_context(context,payload)
    assert projected["runner_state"]["metrics"] == {"recovery_freshness":"PARTIAL","resting_heart_rate_bpm":49}
    assert projected["runner_state"]["warnings"]
    assert projected["runner_state"]["hard_blockers"]
    assert projected["evidence_assessments"]


def test_period_unknown_actual_classification_rejects_false_aerobic_label():
    from server.agent.coaching_task_policy import period_classification_errors
    from server.agent.schemas import AgentModelOutput
    from server.agent.validator import AgentResponseValidator
    from server.agent.registry import AgentToolRegistry
    context = AgentContext(user_id=990001, request_id=uuid4(), intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS,
        current_time=NOW, timezone="Asia/Shanghai", analysis_task="PERIOD_ANALYSIS",
        recent_training={"summary":{"key_session_count_status":"UNKNOWN","classification_coverage":0}})
    assert period_classification_errors("上周完成了一个纯有氧周。",context)
    assert not period_classification_errors("目前无法判断是否是纯有氧周。",context)
    result=AgentResponseValidator().validate_model_output(
        AgentModelOutput(intent=context.intent,answer="上周完成了一个纯有氧周。"),
        context=context,registry=AgentToolRegistry(),final=True)
    assert not result.valid
    assert "UNSUPPORTED_PERIOD_INTENSITY_CLASSIFICATION" in result.reason_codes

def test_selected_structure_is_used_for_schedule_only():
    from server.agent.coaching_task_policy import selected_response_decision_contract
    period = AgentContext(user_id=990001, request_id=uuid4(), intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS,
        current_time=NOW, timezone="Asia/Shanghai", analysis_task="PERIOD_ANALYSIS")
    schedule = period.model_copy(update={"intent":AgentIntent.PLAN_ADJUSTMENT_ANALYSIS,"analysis_task":None})
    assert selected_response_decision_contract(period,"分析上周训练") is None
    contract=selected_response_decision_contract(schedule,QUESTION)
    assert contract["task"] == "schedule"
    assert "shorten" in contract["judgment"]
    assert "without added fast segments" in task_response_instructions(schedule.intent,QUESTION)
