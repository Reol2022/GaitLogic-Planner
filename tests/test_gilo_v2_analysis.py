from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from server.agent.coach_analysis_task import resolve_analysis_task
from server.agent.coach_task_classifier import CoachTaskClassifier
from server.agent.enums import AgentIntent
from server.agent.professional_training_analysis import analyze_workout, render_distance_fact
from server.agent.required_facts_policy import resolve_required_facts_policy
from server.agent.evaluation.gilo_quality_cases import HALF_CASES, ROUTING_CASES, WORK_CASES, frozen_split

NOW = datetime(2026, 11, 27, tzinfo=timezone.utc)
REF = "external_activity:700"


def detail(rows=(), *, valid=True, selected=True, work=()):
    return {
        "record": {"record_ref": "workout_log:701", "date": "2026-11-27", "distance_km": 14},
        "selected_activity": {
            "activity_ref": REF, "date": "2026-11-27", "distance_km": 4,
            "timer_time_seconds": 1000, "elapsed_time_seconds": 1100, "average_heart_rate_bpm": 151,
        } if selected else None,
        "selection_required": not selected,
        "normalized_segments": [
            {"activity_ref": REF, "index": i, "role": "unknown", "distance_m": d, "duration_seconds": t}
            for i, (d, t) in enumerate(rows, 1)
        ],
        "segments": [{"index": 99, "distance_m": 99999, "duration_seconds": 30}],
        "segment_validation": {"structure_complete": valid},
        "normalized_structure_complete": valid,
        "segment_distance_consistent": valid,
        "activity_classification": {
            "claim_type": "DETERMINISTIC_DERIVATION", "evidence_source": "STORED_GARMIN_LAPS",
            "requires_confirmation": False,
            "components": [{"type": "work_interval", "lap_index": i} for i in work],
        },
    }


def metrics(result):
    return {item["metric_id"]: item["value"] for item in result["metrics"]}


@pytest.mark.parametrize("query,kind,first_tool", [
    ("分析我今天训练", "TODAY_WORKOUT_ANALYSIS", "get_recent_training"),
    ("分析昨天的长距离", "TODAY_WORKOUT_ANALYSIS", "get_recent_training"),
    ("分析2026-11-25训练", "TODAY_WORKOUT_ANALYSIS", "get_recent_training"),
    ("今天我跑了多少公里？", "FACT_QUERY", "get_recent_training"),
    ("本周总共跑了多少？", "FACT_QUERY", "get_recent_training"),
    ("复盘本周", "PERIOD_ANALYSIS", "get_recent_training"),
    ("分析我今天的计划完成率", "PLAN_COMPLIANCE", "get_training_plan_window"),
    ("分析我本周的训练计划", "PLAN_REVIEW", "get_training_plan_window"),
    ("那明天怎么安排？", "TRAINING_ADVICE", "get_runner_state"),
    ("回看并分析 external_activity:53", "ACTIVITY_ANALYSIS", None),
    ("复盘我的半马 external_activity:53", "RACE_REVIEW", None),
    ("这次训练怎么样？", "CLARIFY_ACTIVITY", None),
])
def test_task_routes_to_the_appropriate_first_fact(query, kind, first_tool):
    request = resolve_analysis_task(query, NOW)
    intent = CoachTaskClassifier.classify(query)
    policy = resolve_required_facts_policy(intent=intent, message=query, current_time=NOW, task=request)
    assert request.kind == kind
    assert (policy.tool_preloads[0][0] if policy.tool_preloads else None) == first_tool
    if kind in {"TODAY_WORKOUT_ANALYSIS", "FACT_QUERY", "PERIOD_ANALYSIS"}:
        assert "today_workout" not in policy.required_fact_set
        assert not policy.requires_knowledge_retrieval


def test_compound_advice_and_followup_uses_only_stable_recent_user_reference():
    task = resolve_analysis_task("分析今天的间歇训练，再看看明天应该怎么跑", NOW)
    assert task.next_advice and task.kind == "TODAY_WORKOUT_ANALYSIS"
    prior = SimpleNamespace(role="user", content="分析 external_activity:700")
    assert resolve_analysis_task("上一组为什么掉速？", NOW, [prior]).refs == (REF,)
    assert resolve_analysis_task("上一组为什么掉速？", NOW, [SimpleNamespace(role="assistant", content=prior.content)]).kind == "CLARIFY_ACTIVITY"
    assert CoachTaskClassifier.classify("什么是阈值跑？") == AgentIntent.GENERAL_TRAINING_QUESTION


def test_contextual_rag_names_training_question_not_missing_recovery_fields():
    task = resolve_analysis_task("分析今天为什么阈值训练后段掉速", NOW)
    assert "阈值" in task.knowledge_topic and "疲劳" not in task.knowledge_topic
    assert resolve_analysis_task("分析今天的阈值训练", NOW).knowledge_topic is None


def test_linked_inventory_is_an_actual_workout_query_not_today_advice():
    query = "昨天的日志关联了几次活动，分别列一下每条的距离和时长。"
    assert CoachTaskClassifier.classify(query) == AgentIntent.PERSONAL_TRAINING_ANALYSIS
    assert resolve_analysis_task(query, NOW).linked_inventory
    assert not resolve_analysis_task(query + " 再分析恢复是否充分。", NOW).linked_inventory
    assert resolve_analysis_task("分析昨天的轻松跑，和上次同类训练相比如何", NOW).compare_history


@pytest.mark.parametrize("preset", [
    ([(1000, 220), (1000, 240)], 20),
    ([(500, 110), (1500, 360), (2000, 490)], 10),
    ([(1000, 240), (1000, 230)], -10),
    ([(700, 180), (1300, 320)], None),
    ([(500, 110), (500, 120), (500, 110), (500, 120)], 0),
])
def test_halves_require_an_exact_real_boundary(preset):
    rows, expected = preset
    value = metrics(analyze_workout(detail(rows))).get("second_minus_first_half_pace")
    assert value == expected


@pytest.mark.parametrize("work,expected_count,expected_pace", [
    ((1, 2), 2, 230),
    ((1, 3), 2, 232.5),
    ((2, 3), 2, 246.67),
    ((), None, None),
])
def test_interval_weighting_excludes_recovery_and_other_laps(work, expected_count, expected_pace):
    value = metrics(analyze_workout(detail([(1000, 220), (500, 125), (1000, 245)], work=work)))
    assert value.get("work_segment_count") == expected_count
    assert value.get("work_pace") == expected_pace
    if work == (1, 3):
        assert value["last_minus_first_work_pace"] == 25


@pytest.mark.parametrize("problem", ["foreign", "zero", "overlap", "unselected", "unverified-role", "unordered"])
def test_split_boundaries_fail_closed(problem):
    raw = detail([(1000, 220), (1000, 240)], valid=problem != "overlap", selected=problem != "unselected")
    if problem == "foreign":
        raw["normalized_segments"][1]["activity_ref"] = "external_activity:999"
    if problem == "zero":
        raw["normalized_segments"][1]["duration_seconds"] = 0
    if problem == "unordered":
        raw["normalized_segments"][1]["index"] = 1
    if problem == "unverified-role":
        raw["normalized_segments"][0]["role"] = "work"
    result = analyze_workout(raw)
    assert "work_segment_count" not in metrics(result)
    assert "aerobic_decoupling" not in metrics(result)
    if problem != "unverified-role":
        assert not result["segments"]


def test_distance_response_uses_server_aggregate_without_summing_the_list():
    context = SimpleNamespace(
        recent_training={"data_status": "PARTIAL", "range_start": "2026-11-27", "range_end": "2026-11-27",
                         "summary": {"total_distance_km": 20}, "items": [{"distance_km": 2}]},
        analysis_profile={"start_date": "2026-11-27", "end_date": "2026-11-27"},
    )
    assert "20 公里" in render_distance_fact(context)
    context.recent_training["fact_issues"] = [{"affected_metrics": ["total_distance_km"]}]
    assert "不能按 0 公里算" in render_distance_fact(context)


@pytest.mark.parametrize("index,vector", enumerate(ROUTING_CASES),
                         ids=[f"{frozen_split(index)}-route-{index}" for index in range(len(ROUTING_CASES))])
def test_quality_routing(index, vector):
    query, expected = vector
    result = resolve_analysis_task(query, NOW)
    assert (result.kind if result else None) == expected


@pytest.mark.parametrize("index,vector", enumerate(HALF_CASES),
                         ids=[f"{frozen_split(index)}-half-{case[0]}" for index, case in enumerate(HALF_CASES)])
def test_quality_halves(index, vector):
    _, rows, expected = vector
    assert metrics(analyze_workout(detail(rows))).get("second_minus_first_half_pace") == expected


@pytest.mark.parametrize("index,vector", enumerate(WORK_CASES),
                         ids=[f"{frozen_split(index)}-work-{case[0]}" for index, case in enumerate(WORK_CASES)])
def test_quality_intervals(index, vector):
    _, rows, work, expected = vector
    assert metrics(analyze_workout(detail(rows, work=work))).get("work_pace") == expected


def test_direct_distance_skips_model_and_plan_and_reads_only_authenticated_runner():
    from server.agent.orchestrator import GaitLogicCoachAgent
    from server.agent.schemas import AgentRequest
    from server.agent.tools.factory import build_coach_agent_tool_registry
    from server.agent.training_context_builder import AgentTrainingContextBuilder
    from tests.agent_tool_fakes import FakeDependencies

    class UnusedGateway:
        def generate(self, **kwargs):
            pytest.fail("A distance-only query must not call a model")

    deps = FakeDependencies()
    args_seen = []
    original = deps.recent_training

    def recent(owner, *args, **kwargs):
        args_seen.append(owner)
        return original(owner, *args, **kwargs)

    deps.recent_training = recent
    registry = build_coach_agent_tool_registry(deps)
    builder = AgentTrainingContextBuilder(registry=registry, clock=lambda: NOW)
    coach = GaitLogicCoachAgent(gateway=UnusedGateway(), registry=registry, context_builder=builder)
    response = coach.run(AgentRequest(user_id=91, message="今天跑了多少公里", intent=AgentIntent.PERSONAL_TRAINING_FACT_QUERY))
    assert response.status.value == "SUCCEEDED"
    assert args_seen == [91]
    assert [item.tool_name for item in response.tool_calls] == ["get_recent_training"]


def test_validator_rejects_bogus_observed_quantity_reference_and_drift():
    from server.agent.context import AgentContextBuilder
    from server.agent.registry import AgentToolRegistry
    from server.agent.schemas import AgentModelOutput, AgentRequest
    from server.agent.validator import AgentResponseValidator

    request = AgentRequest(user_id=91, message="分析今天训练", intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS)
    context = AgentContextBuilder(clock=lambda: NOW).build(request).model_copy(update={
        "analysis_task": "TODAY_WORKOUT_ANALYSIS",
        "training_analysis": [analyze_workout(detail())],
    })
    validator = AgentResponseValidator()
    registry = AgentToolRegistry()
    valid = AgentModelOutput(intent=request.intent, answer="实际跑了 4 公里，平均心率 151 bpm。")
    assert validator.validate_model_output(valid, context=context, registry=registry, final=True).valid
    invalid = valid.model_copy(update={"answer": "实际跑了 151 公里。external_activity:990 心率漂移 6%。"})
    result = validator.validate_model_output(invalid, context=context, registry=registry, final=True)
    assert not result.valid
    assert set(result.reason_codes) >= {"UNSUPPORTED_FOCUSED_QUANTITY", "UNSUPPORTED_ACTIVITY_REFERENCE", "UNSUPPORTED_DERIVED_PHYSIOLOGY"}


def test_linked_activity_facts_have_scoped_quantities_and_survive_fallback():
    from server.agent.professional_training_analysis import render_available_workouts
    from server.agent.validator import _focused_claim_errors

    fixture = detail(selected=False)
    fixture["activities"] = [
        {"activity_ref": "external_activity:703", "distance_km": 3, "duration_seconds": 1200},
        {"activity_ref": "external_activity:704", "distance_km": 11, "duration_seconds": 3000},
    ]
    context = SimpleNamespace(training_analysis=[analyze_workout(fixture)], recent_training={},
                              historical_comparison=None)
    valid = "external_activity:703：实际 3 公里。\nexternal_activity:704：实际 11 公里。"
    assert _focused_claim_errors(valid, context) == []
    assert _focused_claim_errors("external_activity:703：实际 11 公里。", context) == ["UNSUPPORTED_FOCUSED_QUANTITY"]
    assert _focused_claim_errors("external_activity:704：实际 3 公里。", context) == ["UNSUPPORTED_FOCUSED_QUANTITY"]
    answer = render_available_workouts(context, chinese=True)
    assert "活动 external_activity:703：距离 3 km；用时 1200 s" in answer
    assert "活动 external_activity:704：距离 11 km；用时 3000 s" in answer
    assert "不能按顺序判定热身、主课或放松" in answer
    assert _focused_claim_errors("external_activity:704：用时 1200 秒。", context) == ["UNSUPPORTED_SCOPED_DURATION"]


@pytest.mark.parametrize("statement,blocked", [
    ("配速相近，说明这段恢复基本达到了目的。", True),
    ("没有相关个体证据，不能确认组间恢复有效。", False),
    ("组间恢复有效。", True),
    ("后两组配速相近，组间安排了慢跑。", False),
    ("一次心率更低，证明有氧能力已经提高。", True),
    ("一次心率更低，不能证明有氧能力已经提高。", False),
])
def test_inference_guard_targets_affirmed_conclusions(statement, blocked):
    from server.agent.coaching_inference import coaching_inference_violations

    assert bool(coaching_inference_violations(statement)) is blocked


def test_plan_completion_requires_plan_context():
    from server.agent.coaching_inference import coaching_inference_violations

    assert coaching_inference_violations("今天已按计划完成。", has_plan=False) == ["UNSUPPORTED_PLAN_COMPLETION"]
    assert not coaching_inference_violations("没有课表，不能评价是否按计划完成。", has_plan=False)


def test_historical_comparisons_reject_mixed_unverified_and_out_of_window_samples():
    from server.agent.professional_training_analysis import compare_recorded_sessions

    base = {"record_ref": "workout_log:11", "date": "2026-11-27", "distance_km": 10,
            "duration_seconds": 3000, "actual_training_type": "threshold",
            "actual_type_confirmation": "USER_CONFIRMED"}
    def prior(ref, **changes):
        return {**base, "record_ref": f"workout_log:{ref}", "date": "2026-11-20", **changes}
    output = compare_recorded_sessions(base, [
        prior(2, actual_training_type="easy"), prior(3, actual_type_confirmation="UNCONFIRMED"),
        prior(4, date="2026-10-01"), prior(5, distance_km=14), prior(6, duration_seconds=4000),
        prior(7, average_heart_rate=151), prior(7, average_heart_rate=181),
    ])
    assert output["sample_count"] == 1
    assert output["samples"][0]["source_refs"] == ["workout_log:11", "workout_log:7"]
    assert "NOT_EVIDENCE_OF_FITNESS_CHANGE" in output["limitations"]


def test_model_failure_fallback_preserves_owned_actual_without_a_formal_plan(monkeypatch):
    from server.agent.tools import workout_detail
    from server.agent.enums import AgentRunStatus
    from server.agent.fallback import DeterministicCoachFallback
    from server.agent.orchestrator import GaitLogicCoachAgent
    from server.agent.schemas import AgentRequest
    from server.agent.tools.factory import build_coach_agent_tool_registry
    from server.agent.training_context_builder import AgentTrainingContextBuilder
    from tests.agent_tool_fakes import FakeDependencies
    from server.mcp.facts_v2 import McpTrainingDetail

    def stored_only(db, user_id, record_ref, activity_ref):
        assert user_id == 91 and record_ref == REF and activity_ref is None
        return McpTrainingDetail(
            record=None, detail_scope="SELECTED_ACTIVITY", segments_available=False, segments_complete=False,
            selected_activity={"activity_ref": REF, "date": "2026-11-27", "source": "GARMIN",
                "start_time_local": "2026-11-27T09:22:00", "timezone": "Asia/Shanghai", "distance_km": 4,
                "duration_seconds": 1000, "average_pace_seconds_per_km": 250,
                "average_heart_rate_bpm": 151, "data_quality": "valid"},
        )
    monkeypatch.setattr(workout_detail, "read_training_detail", stored_only)
    class FailedGateway:
        def generate(self, **kwargs):
            raise RuntimeError

    deps = FakeDependencies()
    deps.db = object()
    registry = build_coach_agent_tool_registry(deps)
    builder = AgentTrainingContextBuilder(registry=registry, clock=lambda: NOW)
    coach = GaitLogicCoachAgent(gateway=FailedGateway(), registry=registry, context_builder=builder)
    req = AgentRequest(user_id=91, message=f"分析这次训练 {REF}", intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS)
    response = coach.run(req)
    assert response.status != AgentRunStatus.SUCCEEDED
    assert not coach.last_context.today_workout
    assert [item.tool_name for item in response.tool_calls] == ["get_workout_detail"]
    fallback = DeterministicCoachFallback().build(intent=req.intent, message=req.message, context=coach.last_context)
    assert "4 km" in fallback.answer and "151 bpm" in fallback.answer
    assert "无法分析" not in fallback.answer
