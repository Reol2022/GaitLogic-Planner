"""Frozen synthetic scenarios from AI_PLAN_EVALUATION_BASELINE, without Provider or DB calls."""

from datetime import date, timedelta
import json
from types import SimpleNamespace

import pytest

from server.schemas.ai_plan import AIPlanGenerateRequest, WEEKDAYS
from server.services.ai_plan_calendar import plan_calendar
from server.services.ai_plan_context_service import assess_feasibility
from server.services.ai_plan_prompt import build_ai_plan_user_prompt
from server.services.ai_plan_service import AIPlanOutputError, validate_generated_plan
from server.services.runner_ability_assessment import project_ability


START = date(2027, 1, 4)
RUNNERS = [
    pytest.param("half_marathon", None, None, 0, (0, 2, 5), 12, "beginner", None, id="first-half-marathon"),
    pytest.param("3000m", "14:02", "12:40", 22.5, (0, 2, 4, 6), 8, "intermediate", None, id="3000m-14m02"),
    pytest.param("half_marathon", "1:45:00", "1:30:00", 42, (0, 1, 3, 5, 6), 12, "intermediate", None, id="half-marathon-1h45"),
    pytest.param("half_marathon", "1:12:32", "1:10:00", 90, (0, 1, 2, 3, 5, 6), 12, "advanced", None, id="half-marathon-1h12m32"),
    pytest.param("marathon", "2:54:00", None, 72, (0, 1, 2, 3, 5, 6), 16, "advanced", None, id="long-marathon-window"),
    pytest.param(None, None, None, 32, (1, 3, 5, 6), 8, "intermediate", (35, 40, 70, 45), id="four-day-time-budget"),
]


def plan_request(**changes):
    return AIPlanGenerateRequest.model_validate({
        "training_goal_type": "regular_training",
        "plan_start_date": START,
        "plan_weeks": 1,
        "current_weekly_mileage_km": 12,
        "recent_4w_avg_mileage_km": 12,
        "available_training_days_per_week": 3,
        "require_structured_prescription": True,
        **changes,
    })


def synthetic_plan(request, distances, days=(0,), *, pace=None, every_week_rest=False, minutes=None):
    calendar = plan_calendar(request.plan_start_date, request.plan_weeks, request.target_race_date)
    weeks = []
    for index, distance in enumerate(distances):
        rows = []
        for slot, day in enumerate(days):
            workout_date = request.plan_start_date + timedelta(days=index * 7 + day)
            if workout_date > calendar.end:
                continue
            session_km = None if distance is None else distance / len(days)
            rest = every_week_rest or distance == 0
            row = {
                "date": workout_date.isoformat(),
                "main_type": "Rest" if rest else "E",
                "planned_content": "合成休息" if rest else "合成有氧训练",
                "focus_note": "合成用途与执行说明",
                "target_pace_text": "",
                "planned_distance_km": 0 if rest else session_km,
            }
            if not rest:
                end = (
                    {"kind": "TIME", "seconds": minutes[slot] * 60}
                    if minutes is not None else {"kind": "DISTANCE", "meters": round(session_km * 1000)}
                )
                step = {"kind": "RUN", "end": end, "intensity_zone": "E"}
                if pace is not None:
                    step["target"] = {"kind": "PACE_RANGE", "fastest_seconds_per_km": pace[0], "slowest_seconds_per_km": pace[1]}
                if minutes is not None:
                    row["planned_duration_minutes"] = minutes[slot]
                row["structured_workout"] = {"name": "合成课程", "steps": [step]}
            rows.append(row)
        weeks.append({
            "block_name": f"合成第 {index + 1} 周",
            "planned_distance_km": None if distance is None else sum(row["planned_distance_km"] for row in rows),
            "workouts": rows,
        })
    return json.dumps({"title": "合成评测草稿", "risk_notes": ["测试夹具"], "prescription_version": "1.0", "weeks": weeks})


@pytest.mark.parametrize("distance,pb,target,mileage,days,weeks,level,budgets", RUNNERS)
def test_six_runner_baseline(distance, pb, target, mileage, days, weeks, level, budgets):
    race_offset = 139 if distance == "marathon" else weeks * 7 - 1
    request = plan_request(
        training_goal_type="race" if distance else "regular_training",
        target_distance=distance,
        target_race_date=START + timedelta(days=race_offset) if distance else None,
        target_result=target,
        recent_pb_distance=distance if pb else None,
        recent_pb_result=pb,
        runner_level=level,
        plan_weeks=weeks,
        current_weekly_mileage_km=mileage,
        recent_4w_avg_mileage_km=mileage,
        available_training_days_per_week=len(days),
        fixed_rest_days=[day for index, day in enumerate(WEEKDAYS) if index not in days] if budgets else [],
        long_run_preferred_day="周六" if budgets else None,
        daily_available_minutes={WEEKDAYS[day]: budget for day, budget in zip(days, budgets or ())},
        include_pace_guidance=budgets is None,
    )
    facts = (
        {"training": {"record_count": 16, "recent_4w_avg_recorded_km": mileage, "complete_for_recorded_data": True}}
        if mileage else {}
    )
    issue_codes = {issue.code for issue in assess_feasibility(request, facts)}
    assert "RECOVERY_LIMITED" in issue_codes
    assert ("CHALLENGING_TARGET" in issue_codes) == (pb == "1:45:00")
    assert ("RACE_OUTSIDE_PLAN" in issue_codes) == (distance == "marathon")
    cached_distance = (mileage or 3) if budgets is None else None
    result = validate_generated_plan(
        synthetic_plan(request, [cached_distance] * weeks, days=days, minutes=(30, 35, 60, 40) if budgets else None),
        request,
    )
    assert len(result["weeks"]) == weeks
    assert result["prescription_validation"]["status"] == "STRUCTURED_CHECKED"
    assert all(week["training_sessions"] == len(days) for week in result["prescription_validation"]["weeks"])


def test_rejects_an_entire_rest_only_plan():
    request = plan_request(plan_weeks=2)
    with pytest.raises(AIPlanOutputError, match="全部是休息"):
        validate_generated_plan(synthetic_plan(request, [0, 0], every_week_rest=True), request)


def test_rejects_numeric_pace_without_current_ability():
    request = plan_request(recent_pb_distance="3000m", recent_pb_result="14:02")
    with pytest.raises(AIPlanOutputError, match="跑力依据"):
        validate_generated_plan(synthetic_plan(request, [3], pace=(220, 225)), request)


def observed_ability(*samples):
    activities = [SimpleNamespace(
        id=identifier, provider="garmin",
        field_sources_json={"event_type_evidence": {"source": "GARMIN_EVENT_TYPE", "event_type": "race"}},
        activity_date=START - timedelta(days=days_ago), activity_type="running",
        source_deleted=False, ignored_at=None, data_quality="valid", distance_m=meters,
        elapsed_time_seconds=round(meters * .28),
    ) for identifier, days_ago, meters in samples]
    return {"runner_facts": {"runner_ability": project_ability(
        activities, START, configured={"vdot": 55, "basis": "USER_CONFIGURED"},
    )}}


@pytest.mark.parametrize("samples", [
    (), ((1, 20, 10000),), ((1, 20, 10000), (2, 91, 10000)),
    ((1, 20, 10000), (2, 10, 5000)), ((1, 20, 10000), (1, 20, 10000)),
], ids=["pace-profile-only", "single-result", "old-result", "different-distances", "duplicate-result"])
def test_configured_pace_and_noncomparable_observations_do_not_unlock_numeric_pace(samples):
    request = plan_request()
    context = observed_ability(*samples)
    prompt = build_ai_plan_user_prompt(request, {}, context)
    assert '"numeric_pace_basis": "INSUFFICIENT"' in prompt
    with pytest.raises(AIPlanOutputError, match="跑力依据"):
        validate_generated_plan(synthetic_plan(request, [5], pace=(300, 320)), request, plan_context=context)


def test_recent_comparable_device_observations_admit_approximate_pace():
    context = observed_ability((1, 20, 10000), (2, 10, 10000))
    request = plan_request()
    result = validate_generated_plan(synthetic_plan(request, [5], pace=(300, 320)), request, plan_context=context)
    assert '"numeric_pace_basis": "OBSERVED"' in build_ai_plan_user_prompt(request, {}, context)
    assert result["weeks"][0]["workouts"][0]["target_pace_text"]
    assert any("设备比赛观测" in note for note in result["risk_notes"])
    for unavailable in (plan_request(use_training_context=False), plan_request(plan_start_date=START + timedelta(days=90))):
        with pytest.raises(AIPlanOutputError, match="跑力依据"):
            validate_generated_plan(synthetic_plan(unavailable, [5], pace=(300, 320)), unavailable, plan_context=context)
    disabled = plan_request(include_pace_guidance=False)
    with pytest.raises(AIPlanOutputError, match="已关闭配速建议"):
        validate_generated_plan(synthetic_plan(disabled, [5], pace=(300, 320)), disabled, plan_context=context)


@pytest.mark.parametrize(("field", "value"), [
    ("target_pace_text", "5:35"), ("focus_note", "维持 5:30/km"), ("focus_note", "配速：5’30”"),
])
def test_legacy_text_cannot_prescribe_numeric_pace_without_evidence(field, value):
    request = plan_request(require_structured_prescription=False)
    data = json.loads(synthetic_plan(request, [5]))
    del data["prescription_version"]
    workout = data["weeks"][0]["workouts"][0]
    del workout["structured_workout"]
    workout[field] = value
    with pytest.raises(AIPlanOutputError, match="跑力依据"):
        validate_generated_plan(data, request)


def test_pace_opt_in_without_evidence_accepts_timed_workout_and_keeps_unknown_distance():
    request = plan_request(daily_available_minutes={"周一": 35})
    data = json.loads(synthetic_plan(request, [None], minutes=(35,)))
    workout = data["weeks"][0]["workouts"][0]
    workout["structured_workout"]["steps"][0]["target"] = {"kind": "OPEN"}
    workout["focus_note"] = "主观强度 3–4，能完整交谈"
    result = validate_generated_plan(data, request)
    assert result["weeks"][0]["planned_distance_km"] is None
    assert result["prescription_validation"]["weeks"][0]["planned_distance_km"] is None
    assert result["weeks"][0]["workouts"][0]["planned_duration_minutes"] == 35
    assert result["weeks"][0]["workouts"][0]["target_pace_text"] == ""
    assert any("近期跑力依据不足" in note for note in result["risk_notes"])


def test_first_week_jump_warns_without_rewriting_or_rejecting_workouts():
    request = plan_request()
    result = validate_generated_plan(synthetic_plan(request, [45]), request)
    assert result["weeks"][0]["planned_distance_km"] == 45
    assert any("首周计划跑量" in note for note in result["risk_notes"])


def test_between_week_jump_warns_without_rewriting_or_rejecting_workouts():
    request = plan_request(plan_weeks=3)
    result = validate_generated_plan(synthetic_plan(request, [3, 45, 90]), request)
    assert [week["planned_distance_km"] for week in result["weeks"]] == [3, 45, 90]
    assert sum("周计划跑量" in note for note in result["risk_notes"]) == 2


def test_first_week_prefers_complete_recorded_mean_and_preserves_warning_with_many_model_notes():
    request = plan_request(recent_4w_avg_mileage_km=42)
    data = json.loads(synthetic_plan(request, [45]))
    data["risk_notes"] = [f"测试提示 {index}" for index in range(30)]
    recorded = {"recent_4w_avg_recorded_km": 12, "complete_for_recorded_data": True}
    context = {"runner_facts": {"training": recorded}}
    result = validate_generated_plan(data, request, plan_context=context)
    assert len(result["risk_notes"]) == 30
    assert any("近四周已记录平均周跑量 12 km" in note for note in result["risk_notes"])
    recorded["complete_for_recorded_data"] = False
    result = validate_generated_plan(data, request, plan_context=context)
    assert not any("首周计划跑量" in note for note in result["risk_notes"])


def test_recovery_week_and_partial_race_week_do_not_trigger_volume_spike():
    request = plan_request(
        plan_weeks=4, recent_4w_avg_mileage_km=20, training_goal_type="race",
        target_distance="half_marathon", target_race_date=START + timedelta(days=22),
    )
    result = validate_generated_plan(synthetic_plan(request, [20, 0, 20, 40]), request)
    assert not any("周计划跑量" in note for note in result["risk_notes"])


def test_volume_review_does_not_compare_across_unknown_distance():
    request = plan_request(plan_weeks=3)
    data = json.loads(synthetic_plan(request, [12, 12, 50]))
    timed_week = json.loads(synthetic_plan(request, [None, None, None], minutes=(30,)))["weeks"][1]
    data["weeks"][1] = timed_week
    result = validate_generated_plan(data, request)
    assert not any("周计划跑量" in note for note in result["risk_notes"])
