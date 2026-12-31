import json
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest

from planner_core.enums import AIPlanIntensityStyle, RaceDistance
from server.common.exceptions import BadRequestError
from server.domain.structured_workout import (
    DistanceEnd,
    PaceTarget,
    Repeat,
    Step,
    TimeEnd,
    WorkoutSpecification,
    prescription_totals,
)
from server.schemas.ai_plan import AIPlanGenerateRequest
from server.services.ai_plan_calendar import natural_week_ranges, plan_calendar
from server.services.ai_plan_constraints import validate_plan_constraints
from server.services.ai_plan_context_service import aggregate_plan_rows, assess_feasibility
from server.services.ai_plan_knowledge_service import retrieve_ai_plan_knowledge
from server.services.ai_plan_prompt import _compact_context_summary
from server.services.ai_plan_quality import plan_pace_basis
from server.services.ai_plan_service import AIPlanOutputError, validate_ai_output


def _base_request(**overrides) -> AIPlanGenerateRequest:
    defaults = dict(
        runner_level="intermediate",
        current_weekly_mileage_km=40,
        recent_4w_avg_mileage_km=38,
        available_training_days_per_week=5,
        can_double_run=False,
        fixed_rest_days=[],
        target_distance=RaceDistance.half_marathon,
        plan_start_date=date(2027, 1, 4),
        plan_weeks=2,
        intensity_style=AIPlanIntensityStyle.standard,
        include_pace_guidance=True,
    )
    defaults.update(overrides)
    return AIPlanGenerateRequest(**defaults)


def _workout(day: date, main_type: str = "E", km: float | None = 8.0, content: str = "训练课", **extra):
    base = {
        "date": day.isoformat(),
        "weekday": ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][day.weekday()],
        "planned_content": content,
        "focus_note": "目的：测试；注意：控制；降级：减量" if main_type != "Rest" else "休息",
        "planned_distance_km": 0 if main_type == "Rest" else km,
        "main_type": main_type,
        "target_pace_text": "",
    }
    base.update(extra)
    return base


def _plan_payload(req: AIPlanGenerateRequest, weeks_workouts: list[list[dict]], **extra):
    cal = plan_calendar(req.plan_start_date, req.plan_weeks, req.target_race_date)
    data = {
        "title": "回归测试计划",
        "goal": "half_marathon",
        "start_date": req.plan_start_date.isoformat(),
        "end_date": cal.end.isoformat(),
        "target_race_date": req.target_race_date.isoformat() if req.target_race_date else None,
        "target_result": req.target_result,
        "target_distance": req.target_distance.value if req.target_distance else None,
        "summary": "测试计划",
        "risk_notes": ["测试风险提示"],
        "weeks": [
            {
                "block_name": f"Week {i + 1}",
                "phase_name": "基础期",
                "focus": "测试",
                "planned_distance_km": round(sum(w["planned_distance_km"] or 0 for w in rows), 2),
                "workouts": rows,
            }
            for i, rows in enumerate(weeks_workouts)
        ],
    }
    data.update(extra)
    return data


def test_natural_week_ranges_2026_12_30_to_2027_02_28():
    weeks = natural_week_ranges(date(2026, 12, 30), date(2027, 2, 28))
    assert len(weeks) == 9
    assert sum(w["covered_days"] for w in weeks) == 61
    assert weeks[0] == {
        "week": 1,
        "calendar_start": "2026-12-28",
        "calendar_end": "2027-01-03",
        "coverage_start": "2026-12-30",
        "coverage_end": "2027-01-03",
        "covered_days": 5,
        "is_partial": True,
    }
    assert weeks[-1]["calendar_start"] == "2027-02-22"
    assert weeks[-1]["calendar_end"] == "2027-02-28"
    assert weeks[-1]["is_partial"] is False
    assert all(not w["is_partial"] for w in weeks[1:])


def test_natural_week_ranges_monday_start_and_partial_end():
    weeks = natural_week_ranges(date(2027, 1, 4), date(2027, 1, 13))
    assert len(weeks) == 2
    assert weeks[0]["is_partial"] is False
    assert weeks[0]["covered_days"] == 7
    assert weeks[1]["is_partial"] is True
    assert weeks[1]["covered_days"] == 3


def test_fixed_rest_day_enforced():
    req = _base_request(plan_weeks=1, fixed_rest_days=["周一"])
    bad = _plan_payload(req, [[_workout(date(2027, 1, 4), "E", 6)]])
    with pytest.raises(BadRequestError, match="固定休息日"):
        validate_plan_constraints(bad, req)


def test_double_run_allowed_vs_disallowed():
    day = date(2027, 1, 5)
    req_no = _base_request(plan_weeks=1, can_double_run=False)
    plan_dbl = _plan_payload(req_no, [[_workout(day, "E", 4), _workout(day, "E", 6)]])
    with pytest.raises(BadRequestError, match="双跑"):
        validate_plan_constraints(plan_dbl, req_no)

    req_yes = _base_request(plan_weeks=1, can_double_run=True)
    validate_plan_constraints(plan_dbl, req_yes)


def test_cross_week_sunday_monday_high_intensity_rejected_in_both_validators():
    req = _base_request(plan_weeks=2)
    sun = date(2027, 1, 10)
    mon = date(2027, 1, 11)
    plan = _plan_payload(
        req,
        [
            [_workout(date(2027, 1, 4), "E", 6), _workout(sun, "T1", 10)],
            [_workout(mon, "I", 8), _workout(date(2027, 1, 14), "E", 6)],
        ],
    )
    with pytest.raises(BadRequestError, match="consecutive high-intensity"):
        validate_ai_output(plan, expected_plan_weeks=2)
    with pytest.raises(BadRequestError, match="连续两天"):
        validate_plan_constraints(plan, req)


def test_excluded_workout_types_exact_raw_matching():
    day = date(2027, 1, 5)
    # Excluding M must NOT block Mixed
    req_m = _base_request(plan_weeks=1, excluded_workout_types=["M"])
    validate_plan_constraints(_plan_payload(req_m, [[_workout(day, "Mixed", 8)]]), req_m)
    with pytest.raises(BadRequestError, match="禁用"):
        validate_plan_constraints(_plan_payload(req_m, [[_workout(day, "M", 8)]]), req_m)

    # Excluding R must NOT block I
    req_r = _base_request(plan_weeks=1, excluded_workout_types=["R"])
    validate_plan_constraints(_plan_payload(req_r, [[_workout(day, "I", 8)]]), req_r)
    with pytest.raises(BadRequestError, match="禁用"):
        validate_plan_constraints(_plan_payload(req_r, [[_workout(day, "R", 6)]]), req_r)

    # Excluding T2 must NOT block T1
    req_t2 = _base_request(plan_weeks=1, excluded_workout_types=["T2"])
    validate_plan_constraints(_plan_payload(req_t2, [[_workout(day, "T1", 8)]]), req_t2)
    with pytest.raises(BadRequestError, match="禁用"):
        validate_plan_constraints(_plan_payload(req_t2, [[_workout(day, "T2", 8)]]), req_t2)


def test_historical_data_vs_no_historical_data():
    empty_facts = {"training": aggregate_plan_rows([], date(2026, 12, 30))}
    assert empty_facts["training"]["record_count"] == 0
    assert empty_facts["training"]["recent_4w_avg_recorded_km"] is None
    issues_empty = assess_feasibility(_base_request(), empty_facts)
    assert any(i.code == "TRAINING_DATA_MISSING" for i in issues_empty)

    class _FakeLog:
        def __init__(self, idx, d, km):
            self.id = idx
            self.activity_date = d
            self.status_normalized = "completed_normal"
            self.activity_fingerprint = f"fp-{idx}"
            self.external_activity_id = None
            self.actual_distance_km = km
            self.actual_duration_seconds = 2400
            self.source_type = "garmin"
            self.workout_type = "E"
            self.updated_at = None

    with patch("server.services.ai_plan_context_service.COMPLETED_STATUSES", {"completed_normal"}):
        rows = [(_FakeLog(i, date(2026, 12, 30) - timedelta(days=i * 3), 8.0), None) for i in range(10)]
        with_data = aggregate_plan_rows(rows, date(2026, 12, 30))
    assert with_data["record_count"] == 10
    assert with_data["recent_4w_avg_recorded_km"] is not None


def test_rag_retrieval_works_from_non_root_cwd_and_handles_unavailable(monkeypatch, tmp_path):
    monkeypatch.chdir(Path(__file__).resolve().parents[1] / "server")
    res = retrieve_ai_plan_knowledge(
        training_goal_type="race",
        target_distance="half_marathon",
        runner_level="intermediate",
    )
    assert res["status"] == "USED"
    assert len(res["references"]) > 0

    missing = retrieve_ai_plan_knowledge(
        training_goal_type="race",
        target_distance="half_marathon",
        corpus_manifest_path=tmp_path / "missing.json",
    )
    assert missing["status"] == "UNAVAILABLE"


def test_pace_basis_observed_projected_into_compact_summary_and_insufficient_for_logs():
    req = _base_request()
    observed_ctx = {
        "runner_facts": {
            "training": {"recent_4w_avg_recorded_km": 42.0, "complete_for_recorded_data": True},
            "runner_ability": {
                "as_of": "2027-01-04",
                "current_ability": {
                    "verified_current_vdot": None,
                    "status": "RECENT_CANDIDATES",
                    "recent_observed_candidates": [
                        {
                            "source_ref": "external_activity:1",
                            "observed_date": "2026-12-10",
                            "nominal_distance_candidate": "10000m",
                            "recorded_distance_m": 10020,
                            "recorded_elapsed_seconds": 2500,
                            "approx_vdot": 48,
                            "basis": "PROVIDER_RACE_LABEL_AND_ACTIVITY_ELAPSED_NOT_CERTIFIED_RESULT",
                        },
                        {
                            "source_ref": "external_activity:2",
                            "observed_date": "2026-11-20",
                            "nominal_distance_candidate": "10000m",
                            "recorded_distance_m": 10010,
                            "recorded_elapsed_seconds": 2520,
                            "approx_vdot": 48,
                            "basis": "PROVIDER_RACE_LABEL_AND_ACTIVITY_ELAPSED_NOT_CERTIFIED_RESULT",
                        },
                    ],
                },
                "estimated_ability": {"status": "OBSERVED_RANGE", "observed_candidate_range": [48, 48], "sample_count": 2},
                "training_ability": {"configured_pace": {"vdot": 49, "basis": "USER_CONFIGURED_NOT_CURRENT_VALIDATED"}},
            },
        }
    }
    assert plan_pace_basis(req, observed_ctx) == "OBSERVED"
    compact = _compact_context_summary(req, None, observed_ctx)
    assert compact["runner_ability"]["current_ability"]["status"] == "RECENT_CANDIDATES"
    assert len(compact["runner_ability"]["current_ability"]["recent_observed_candidates"]) == 2
    assert compact["runner_ability"]["estimated_ability"]["observed_candidate_range"] == [48, 48]

    # Logs / configured PaceProfile without >=2 recent race candidates -> INSUFFICIENT
    logs_only_ctx = {
        "runner_facts": {
            "training": {"recent_4w_avg_recorded_km": 42.0, "complete_for_recorded_data": True},
            "runner_ability": {
                "as_of": "2027-01-04",
                "current_ability": {"verified_current_vdot": None, "recent_observed_candidates": []},
                "training_ability": {"configured_pace": {"vdot": 50, "basis": "USER_CONFIGURED_NOT_CURRENT_VALIDATED"}},
            },
        }
    }
    assert plan_pace_basis(req, logs_only_ctx) == "INSUFFICIENT"
    assert plan_pace_basis(_base_request(include_pace_guidance=False), observed_ctx) == "DISABLED"


def test_structured_workout_distance_aggregation_and_timed_recovery_unknown():
    spec = WorkoutSpecification(
        name="间歇 5×800m",
        steps=(
            Step(kind="WARMUP", end=DistanceEnd(kind="DISTANCE", meters=2000), intensity_zone="E"),
            Repeat(
                kind="REPEAT",
                iterations=4,
                steps=(
                    Step(kind="RUN", end=DistanceEnd(kind="DISTANCE", meters=800), intensity_zone="I", target=PaceTarget(kind="PACE_RANGE", fastest_seconds_per_km=245, slowest_seconds_per_km=255)),
                    Step(kind="RECOVERY", end=DistanceEnd(kind="DISTANCE", meters=400), intensity_zone="REC"),
                ),
            ),
            Step(kind="RUN", end=DistanceEnd(kind="DISTANCE", meters=800), intensity_zone="I", target=PaceTarget(kind="PACE_RANGE", fastest_seconds_per_km=245, slowest_seconds_per_km=255)),
            Step(kind="COOLDOWN", end=DistanceEnd(kind="DISTANCE", meters=1200), intensity_zone="E"),
        ),
    )
    totals = prescription_totals(spec)
    # 2000 + 4*(800+400) + 800 + 1200 = 8800 m (no double counting)
    assert totals.distance_m.kind == "EXACT"
    assert totals.distance_m.lower == 8800
    assert totals.quality_distance_m.kind == "EXACT"
    assert totals.quality_distance_m.lower == 4000

    # Timed OPEN recovery MUST stay UNKNOWN instead of fabricating distance
    timed_spec = WorkoutSpecification(
        name="定时恢复间歇",
        steps=(
            Step(kind="RUN", end=DistanceEnd(kind="DISTANCE", meters=4000), intensity_zone="T1"),
            Step(kind="RECOVERY", end=TimeEnd(kind="TIME", seconds=120), intensity_zone="REC"),
        ),
    )
    timed_totals = prescription_totals(timed_spec)
    assert timed_totals.distance_m.kind == "UNKNOWN"
    assert timed_totals.distance_m.lower is None


def _week_with_training_days(start: date, run_offsets: list[int], rest_offsets: list[int]) -> dict:
    weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    workouts = []
    for offset in sorted(set(run_offsets + rest_offsets)):
        day = start + timedelta(days=offset)
        if offset in rest_offsets:
            workouts.append(
                {
                    "date": day.isoformat(),
                    "weekday": weekdays[day.weekday()],
                    "planned_content": "休息",
                    "focus_note": "恢复",
                    "planned_distance_km": 0,
                    "main_type": "Rest",
                    "target_pace_text": "",
                }
            )
        else:
            workouts.append(
                {
                    "date": day.isoformat(),
                    "weekday": weekdays[day.weekday()],
                    "planned_content": "轻松跑 8 km",
                    "focus_note": "有氧基础",
                    "planned_distance_km": 8,
                    "main_type": "E",
                    "target_pace_text": "",
                }
            )
    return {
        "block_name": "基础周",
        "phase_name": "基础期",
        "focus": "有氧",
        "planned_distance_km": len(run_offsets) * 8,
        "workouts": workouts,
    }


def test_validate_batch_weeks_reports_training_days_exceeded_with_actionable_hint():
    from server.services.ai_plan_service import AIPlanOutputError, _validate_batch_weeks

    req = _base_request(
        plan_start_date=date(2026, 12, 31),
        target_race_date=date(2027, 2, 28),
        plan_weeks=9,
        available_training_days_per_week=5,
        fixed_rest_days=["周六"],
        require_structured_prescription=False,
    )
    # Week index 4 is 2027-01-28 (Thu) .. 2027-02-03 (Wed); Sat is offset 2 (2027-01-30)
    w5_start = date(2027, 1, 28)
    raw = json.dumps(
        {"weeks": [_week_with_training_days(w5_start, [0, 1, 3, 4, 5, 6], [2])]},
        ensure_ascii=False,
    )
    with pytest.raises(AIPlanOutputError) as exc_info:
        _validate_batch_weeks(
            raw,
            req,
            [4],
            forbid_first_high=False,
            forbid_last_high=False,
            pace_basis="INSUFFICIENT",
        )
    exc = exc_info.value
    assert exc.safe_detail == "TRAINING_DAYS_EXCEEDED"
    assert "实际 6 天，上限 5 天" in exc.message
    assert exc.retry_hint is not None
    assert "选 1 天改为休息日" in exc.retry_hint
    assert "2027-01-28" in exc.retry_hint
    assert "2027-02-03" in exc.retry_hint


def test_generate_batch_weeks_uses_targeted_retry_hint_without_strides_noise(monkeypatch):
    from server.provider_reliability import RetryPolicy
    from server.services import ai_plan_service as svc
    from server.services.ai_plan_service import DeepSeekResult, _generate_batch_weeks

    req = _base_request(
        plan_start_date=date(2026, 12, 31),
        target_race_date=date(2027, 2, 28),
        plan_weeks=9,
        available_training_days_per_week=5,
        fixed_rest_days=["周六"],
        require_structured_prescription=True,
    )
    w5_start = date(2027, 1, 28)

    def _with_prescription(week: dict) -> dict:
        out = dict(week)
        items = []
        for w in week["workouts"]:
            item = dict(w)
            if item["main_type"] != "Rest":
                item["prescription"] = {
                    "kind": "continuous",
                    "zone": "E",
                    "end": {"kind": "DISTANCE", "meters": 8000},
                }
            items.append(item)
        out["workouts"] = items
        return out

    bad_payload = json.dumps(
        {"weeks": [_with_prescription(_week_with_training_days(w5_start, [0, 1, 3, 4, 5, 6], [2]))]},
        ensure_ascii=False,
    )
    good_payload = json.dumps(
        {"weeks": [_with_prescription(_week_with_training_days(w5_start, [0, 1, 3, 4, 6], [2, 5]))]},
        ensure_ascii=False,
    )
    prompts_seen: list[str] = []

    def fake_invoke(system_prompt, user_prompt, *args, **kwargs):
        prompts_seen.append(user_prompt)
        return DeepSeekResult(content=bad_payload if len(prompts_seen) == 1 else good_payload)

    monkeypatch.setattr(svc, "_invoke_provider", fake_invoke)

    weeks, results = _generate_batch_weeks(
        "sys",
        "BASE_PROMPT",
        req,
        runtime=None,  # type: ignore[arg-type]
        week_indices=[4],
        forbid_first_high=False,
        forbid_last_high=False,
        pace_basis="INSUFFICIENT",
        batch_timeout=30.0,
        policy=RetryPolicy(max_retries=2, initial_backoff_seconds=0.0, max_backoff_seconds=0.0),
    )
    assert len(results) == 2
    assert len(weeks) == 1
    assert len(prompts_seen) == 2
    assert "选 1 天改为休息日" in prompts_seen[1]
    assert "prescription.strides" not in prompts_seen[1]


def test_assert_no_completed_cycle_overlap_provides_actionable_guidance():
    from types import SimpleNamespace

    from planner_core.enums import TrainingCycleStatus
    from server.services.ai_plan_service import _assert_no_completed_cycle_overlap

    completed = SimpleNamespace(
        name="冬训",
        status=TrainingCycleStatus.completed,
        start_date=date(2026, 12, 28),
        end_date=date(2027, 2, 28),
        actual_start_date=date(2026, 12, 28),
        actual_end_date=date(2026, 12, 31),
    )
    with pytest.raises(BadRequestError) as exc_info:
        _assert_no_completed_cycle_overlap([completed], date(2026, 12, 30), date(2027, 2, 28))
    msg = exc_info.value.message
    assert "冬训" in msg
    assert "2026-12-28 至 2026-12-31" in msg
    assert "2026-12-30 至 2027-02-28" in msg
    assert "归档" in msg
    assert "2027-01-01" in msg

    archived = SimpleNamespace(**{**completed.__dict__, "status": TrainingCycleStatus.archived})
    _assert_no_completed_cycle_overlap([archived], date(2026, 12, 30), date(2027, 2, 28))
    _assert_no_completed_cycle_overlap([completed], date(2027, 1, 1), date(2027, 2, 28))
