from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

from server.agent.coach_analysis_task import resolve_analysis_task
from server.agent.coach_task_classifier import CoachTaskClassifier
from server.agent.enums import AgentIntent
from server.agent.professional_training_analysis import analyze_workout, render_actual_workout_fact, render_distance_fact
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
    ("评价我今天的4×2km阈值训练。", "TODAY_WORKOUT_ANALYSIS", "get_recent_training"),
    ("我今天跑了多少公里啊？", "FACT_QUERY", "get_recent_training"),
    ("今天跑多少公里啊？", "FACT_QUERY", "get_recent_training"),
    ("总结我最近一周的训练。", "PERIOD_ANALYSIS", "get_recent_training"),
    ("总结最近7天训练", "PERIOD_ANALYSIS", "get_recent_training"),
    ("根据此前训练记录比较两堂质量课。", "CLARIFY_ACTIVITY", None),
    ("比较两堂质量课 workout_log:701 workout_log:702", "ACTIVITY_ANALYSIS", None),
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


def test_two_session_comparison_continues_after_the_user_supplies_both_refs():
    question = "根据此前训练记录比较两堂质量课。"
    reply = "workout_log:701 和 workout_log:702"
    assert resolve_analysis_task(reply, NOW) is None
    task = resolve_analysis_task(reply, NOW, [SimpleNamespace(role="user", content=question)])
    assert task.kind == "ACTIVITY_ANALYSIS"
    assert task.refs == ("workout_log:701", "workout_log:702")


def test_next_week_draft_reads_actual_30_days_and_the_following_calendar_week():
    query = "根据最近一个月的训练制定下周计划。"
    task = resolve_analysis_task(query, NOW)
    assert task.kind == "NEXT_WEEK_DRAFT"
    assert CoachTaskClassifier.classify(query) == AgentIntent.PLAN_ADJUSTMENT_ANALYSIS
    policy = resolve_required_facts_policy(
        intent=AgentIntent.PLAN_ADJUSTMENT_ANALYSIS, message=query, current_time=NOW, task=task,
    )
    args = dict(policy.tool_preloads)
    assert args["get_recent_training"]["start_date"] == "2026-10-29"
    assert args["get_recent_training"]["end_date"] == "2026-11-27"
    assert args["get_training_plan_window"] == {"start_date": "2026-11-30", "end_date": "2026-12-06"}
    assert {"get_runner_state", "get_current_training_cycle"} <= args.keys()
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


@pytest.mark.parametrize("query,start,end,answer", [
    ("上周训练了多少公里", "2026-11-30", "2026-12-06", "8.2 公里"),
    ("上周跑了多少公里", "2026-11-30", "2026-12-06", "8.2 公里"),
    ("今天跑的什么", "2026-12-08", "2026-12-08", "训练类型未确认；8.2 公里；均配 4:45/km"),
    ("我是说我今天跑的什么", "2026-12-08", "2026-12-08", "训练类型未确认；8.2 公里；均配 4:45/km"),
    ("我今天具体练了啥", "2026-12-08", "2026-12-08", "训练类型未确认；8.2 公里；均配 4:45/km"),
])
def test_observed_fact_queries_use_owned_actuals_and_exact_dates(query, start, end, answer):
    from server.agent.orchestrator import GaitLogicCoachAgent
    from server.agent.schemas import AgentRequest
    from server.agent.tools.factory import build_coach_agent_tool_registry
    from server.agent.training_context_builder import AgentTrainingContextBuilder
    from server.schemas.training_read import RecentTrainingSessionRead
    from tests.agent_tool_fakes import FakeDependencies

    class UnusedGateway:
        def generate(self, **kwargs):
            pytest.fail("A stored-fact query must not call a model")

    deps = FakeDependencies()
    original = deps.recent_training
    ranges = []

    def recent(owner, *args, **kwargs):
        ranges.append((owner, kwargs["start_date"].isoformat(), kwargs["end_date"].isoformat()))
        row = RecentTrainingSessionRead(
            date=date.fromisoformat(end), training_type="TEMPO", planned_training_type="TEMPO",
            actual_training_type=None, classification_basis="PLANNED_FALLBACK",
            planned_or_unplanned="PLANNED", completion_status="COMPLETED", source="GARMIN",
            distance_km=8.2, average_pace_seconds_per_km=285,
        )
        return original(owner, *args, **kwargs).model_copy(update={
            "items": [row], "total_sessions": 1, "total_distance_km": 8.2,
        })

    deps.recent_training = recent
    registry = build_coach_agent_tool_registry(deps)
    builder = AgentTrainingContextBuilder(registry=registry, clock=lambda: datetime(2026, 12, 8, tzinfo=timezone.utc))
    coach = GaitLogicCoachAgent(gateway=UnusedGateway(), registry=registry, context_builder=builder)
    intent = CoachTaskClassifier.classify(query)
    assert intent == AgentIntent.PERSONAL_TRAINING_FACT_QUERY
    response = coach.run(AgentRequest(user_id=91, message=query, intent=intent))
    assert response.status.value == "SUCCEEDED"
    assert ranges == [(91, start, end)]
    assert [item.tool_name for item in response.tool_calls] == ["get_recent_training"]
    assert answer in response.answer and "TEMPO" not in response.answer and "原计划" not in response.answer


@pytest.mark.parametrize("freshness,status,unresolved,expected", [
    ("FRESH", "NOT_FOUND", 0, "这不等于确认当天没跑"),
    ("STALE", "NOT_FOUND", 0, "设备同步新鲜度未确认"),
    ("FRESH", "PARTIAL", 1, "有设备活动待关联或导入"),
    ("FRESH", "UNKNOWN", 0, "暂时无法读取"),
])
def test_actual_fact_distinguishes_missing_unsynced_pending_and_failed(freshness, status, unresolved, expected):
    day = "2026-12-08"
    context = SimpleNamespace(
        analysis_profile={"start_date": day, "end_date": day},
        recent_training={"range_start": day, "range_end": day, "data_status": status,
                         "freshness": {"data_freshness": freshness},
                         "summary": {"unresolved_activity_count": unresolved}},
    )
    assert expected in render_actual_workout_fact(context)
    assert "0 公里" not in render_actual_workout_fact(context)
    assert "暂时无法读取" in render_actual_workout_fact(
        SimpleNamespace(analysis_profile=context.analysis_profile, recent_training=None)
    )


def test_actual_queries_do_not_capture_plan_or_analysis():
    assert CoachTaskClassifier.classify("今天怎么练") == AgentIntent.TODAY_RECOMMENDATION
    assert CoachTaskClassifier.classify("今天跑什么") == AgentIntent.TODAY_RECOMMENDATION
    recent = "帮我分析近期训练量和关键课"
    assert CoachTaskClassifier.classify(recent) == AgentIntent.PERSONAL_TRAINING_ANALYSIS
    assert resolve_analysis_task(recent, NOW).kind == "PERIOD_ANALYSIS"


def test_plan_and_period_followups_keep_distinct_tasks_and_windows():
    now = datetime(2026, 12, 8, tzinfo=timezone.utc)
    assert resolve_analysis_task("今天计划是什么", now).kind == "PLAN_FACT"
    assert resolve_analysis_task("明天的课表", now).window.start_date == date(2026, 12, 9)
    assert resolve_analysis_task("那原计划是什么啊", now).kind == "CLARIFY_PLAN"
    prior = SimpleNamespace(role="user", content="明天练什么", occurred_at=datetime(2026, 12, 7, 15, tzinfo=timezone.utc))
    assert resolve_analysis_task("那原计划呢", now, [prior]).window.start_date == now.date()
    prior.content = "今天和明天练什么"
    assert resolve_analysis_task("那原计划呢", now, [prior]).kind == "CLARIFY_PLAN"
    assert resolve_analysis_task("那上周呢", now).kind == "CLARIFY_PERIOD"
    history = [SimpleNamespace(role="user", content="本周训练了多少公里")]
    task = resolve_analysis_task("那上周呢", now, history)
    assert task.distance_only and task.window.start_date == date(2026, 11, 30)
    assert task.window.end_date == date(2026, 12, 6)
    history.append(SimpleNamespace(role="user", content="那上周呢"))
    assert resolve_analysis_task("那本周呢", now, history).distance_only
    assert resolve_analysis_task("帮我分析最近三周训练", now).window.days == 21
    for question in ("我今天跑了啥呀", "今天我跑了哪些内容", "我今天跑的是啥"):
        assert CoachTaskClassifier.classify(question).value == "PERSONAL_TRAINING_FACT_QUERY"
    task = resolve_analysis_task("最近三周和前三周比怎么样", now)
    assert task.window.days == task.comparison_window.days == 21
    assert task.window.start_date == date(2026, 11, 16)
    assert task.comparison_window.end_date == date(2026, 11, 15)


def test_period_fallback_keeps_full_summary_despite_truncated_details():
    from server.agent.fallback import DeterministicCoachFallback
    from server.agent.schemas import AgentContext, AgentRequest
    from server.agent.context import AgentContextBuilder

    day_range = {"start_date": "2026-11-11", "end_date": "2026-12-08"}
    seed = AgentContextBuilder(clock=lambda: NOW).build(AgentRequest(
        user_id=91, intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS, message="帮我分析近期训练量和关键课"))
    context = AgentContext(**seed.model_dump(exclude={"analysis_task", "analysis_profile", "recent_training"}),
        analysis_task="PERIOD_ANALYSIS", analysis_profile=day_range,
        recent_training={"range_start": day_range["start_date"], "range_end": day_range["end_date"],
                         "details_complete": False, "data_status": "PARTIAL",
                         "summary": {"total_sessions": 28, "total_distance_km": 200.0,
                                     "completed_key_sessions": 0, "classification_coverage": 0},
                         "items": [{"distance_km": 3.0}],
                         "review_candidates": [{"date": "2026-11-14", "distance_km": 20.0}]})
    result = DeterministicCoachFallback().build(intent=context.intent, message="帮我分析近期训练量和关键课", context=context)
    assert "200 公里" in result.answer and "28 堂" in result.answer
    assert "关键课次数尚无法确认" in result.answer
    assert "2026-11-14 20 公里" in result.answer


def test_plan_and_adjacent_period_comparison_without_model_calls():
    from server.agent.orchestrator import GaitLogicCoachAgent
    from server.agent.schemas import AgentRequest
    from server.agent.tools.factory import build_coach_agent_tool_registry
    from server.agent.training_context_builder import AgentTrainingContextBuilder
    from tests.agent_tool_fakes import FakeDependencies

    class UnusedGateway:
        def generate(self, **kwargs):
            pytest.fail("Plan lookup and known-window comparison do not need a model")

    deps = FakeDependencies()
    original = deps.recent_training
    seen = []

    def recent(owner, *args, **kwargs):
        seen.append((owner, kwargs["start_date"], kwargs["end_date"]))
        from server.schemas.training_read import RecentTrainingSessionRead
        row = RecentTrainingSessionRead(
            date=kwargs["end_date"], training_type="easy", completion_status="COMPLETED",
            planned_or_unplanned="UNPLANNED", source="MANUAL", distance_km=5,
        )
        return original(owner, *args, **kwargs).model_copy(update={
            "items": [row], "total_sessions": 1, "total_distance_km": 5.0,
        })

    deps.recent_training = recent
    registry = build_coach_agent_tool_registry(deps)
    builder = AgentTrainingContextBuilder(registry=registry, clock=lambda: datetime(2026, 12, 8, tzinfo=timezone.utc))
    coach = GaitLogicCoachAgent(gateway=UnusedGateway(), registry=registry, context_builder=builder)

    def ask(message):
        return coach.run(AgentRequest(user_id=91, message=message, intent=CoachTaskClassifier.classify(message)))

    plan = ask("今天计划是什么")
    assert plan.status.value == "SUCCEEDED"
    assert "正式课表" in plan.answer and "原计划执行" not in plan.answer
    assert seen == []
    result = ask("最近三周和前三周比怎么样")
    assert result.status.value == "SUCCEEDED"
    assert seen == [(91, date(2026, 11, 16), date(2026, 12, 6)),
                    (91, date(2026, 10, 26), date(2026, 11, 15))]
    assert "2026-11-16 至 2026-12-06" in result.answer
    assert "2026-10-26 至 2026-11-15" in result.answer
    assert "不判断完整跑量变化" in result.answer and "差值" not in result.answer


def test_recent_volume_and_key_workouts_context_keeps_incomplete_classification(monkeypatch):
    from server.agent.schemas import AgentRequest
    from server.agent.tools.factory import build_coach_agent_tool_registry
    from server.agent.training_context_builder import AgentTrainingContextBuilder
    from server.schemas.training_read import RecentTrainingSessionRead
    from tests.agent_tool_fakes import FakeDependencies

    deps = FakeDependencies()
    row = RecentTrainingSessionRead(
        date=date(2026, 12, 3), training_type="tempo", planned_training_type="tempo",
        actual_training_type=None, classification_basis="PLANNED_FALLBACK", planned_or_unplanned="PLANNED",
        completion_status="COMPLETED", source="GARMIN", distance_km=8.2,
    )
    deps.recent = deps.recent.model_copy(update={
        "items": [row], "total_sessions": 1, "total_distance_km": 8.2,
        "completed_key_sessions": 0, "classified_sessions": 0, "unclassified_sessions": 1,
        "classification_coverage": 0, "key_session_count_status": "UNKNOWN",
    })
    registry = build_coach_agent_tool_registry(deps)
    builder = AgentTrainingContextBuilder(registry=registry, clock=lambda: datetime(2026, 12, 8, tzinfo=timezone.utc))
    query = "帮我分析近期训练量和关键课"
    context = builder.build(AgentRequest(user_id=91, message=query, intent=CoachTaskClassifier.classify(query)))
    assert context.analysis_task == "PERIOD_ANALYSIS"
    assert (context.recent_training["range_start"], context.recent_training["range_end"]) == ("2026-11-11", "2026-12-08")
    assert context.recent_training["summary"]["total_distance_km"] == 8.2
    assert context.recent_training["summary"]["key_session_count_status"] == "UNKNOWN"
    assert context.recent_training["items"][0]["actual_training_type"] is None
    assert not context.today_workout

    from server.agent.schemas import AgentLimits
    attempts = []
    def unavailable(*args):
        attempts.append(args)
        raise RuntimeError("synthetic detail failure")

    monkeypatch.setattr("server.agent.tools.workout_detail.read_training_detail", unavailable)
    deps.db = None
    deps.recent = deps.recent.model_copy(update={"review_candidates": [
        row.model_copy(update={"record_ref": f"workout_log:{idx}"}) for idx in (1, 2)
    ]})
    builder.limits = AgentLimits(max_tool_calls=3)
    bounded = builder.build(AgentRequest(user_id=91, message=query, intent=CoachTaskClassifier.classify(query)))
    assert len(attempts) == 1 and len(bounded.tool_results) == 3
    assert bounded.tool_results[-1].tool_name == "get_workout_detail"
    assert bounded.tool_results[-1].data is None
    assert bounded.recent_training["summary"]["total_distance_km"] == 8.2


def test_context_failure_diagnostic_does_not_log_question_or_exception_message(caplog):
    from server.agent.orchestrator import GaitLogicCoachAgent
    from server.agent.registry import AgentToolRegistry
    from server.agent.schemas import AgentRequest

    class FailingContextBuilder:
        def build(self, *args, **kwargs):
            raise ValueError("private payload marker")

    coach = GaitLogicCoachAgent(gateway=object(), registry=AgentToolRegistry(), context_builder=FailingContextBuilder())
    response = coach.run(AgentRequest(user_id=91, message="用户问题标记：帮我分析近期训练量和关键课",
                                     intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS))
    assert response.status.value == "REJECTED"
    assert str(response.trace_id) in caplog.text
    assert "coach_context_build_failed" in caplog.text and "error_type=ValueError" in caplog.text
    assert "private payload marker" not in caplog.text and "用户问题标记" not in caplog.text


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
    assert "活动 external_activity:703：距离 3 km；用时 20:00" in answer
    assert "活动 external_activity:704：距离 11 km；用时 50:00" in answer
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
