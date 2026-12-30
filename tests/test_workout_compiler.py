"""Unit tests for the deterministic coach-intent workout compiler."""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from planner_core.enums import AIPlanIntensityStyle, RaceDistance
from server.domain.structured_workout import WorkoutSpecification, validate_prescription_totals
from server.schemas.ai_plan import AIPlanGenerateRequest
from server.services.ai_plan_constraints import validate_plan_constraints
from server.services.ai_plan_service import AIPlanOutputError, validate_generated_plan
from server.services.workout_compiler import (
    WorkoutCompileError,
    compile_plan_weeks,
    compile_workout_prescription,
)


def _make_request(
    start: date = date(2026, 11, 2),
    *,
    plan_weeks: int = 1,
    target_race_date: date | None = None,
    include_pace_guidance: bool = False,
    daily_available_minutes: dict[str, int] | None = None,
    fixed_rest_days: list[str] | None = None,
    available_training_days_per_week: int = 6,
) -> AIPlanGenerateRequest:
    return AIPlanGenerateRequest(
        runner_level="intermediate",
        current_weekly_mileage_km=50,
        recent_4w_avg_mileage_km=48,
        available_training_days_per_week=available_training_days_per_week,
        can_double_run=False,
        fixed_rest_days=fixed_rest_days or [],
        daily_available_minutes=daily_available_minutes or {},
        injury_notes="无",
        training_goal_type="race" if target_race_date else "regular_training",
        target_race_date=target_race_date,
        target_distance=RaceDistance.half_marathon if target_race_date else None,
        plan_start_date=start,
        plan_weeks=plan_weeks,
        intensity_style=AIPlanIntensityStyle.standard,
        include_pace_guidance=include_pace_guidance,
        require_structured_prescription=True,
    )


def test_continuous_distance_and_strides_on_easy_run_compile_cleanly() -> None:
    workout = {
        "date": "2026-11-02",
        "weekday": "周一",
        "main_type": "E",
        "planned_content": "轻松跑含加速跑",
        "focus_note": "目的：有氧；注意：轻松；降级：减量",
        "planned_distance_km": 9.0,  # stale model guess; compiler derives exact 8.7km
        "target_pace_text": "",
        "prescription": {
            "name": "轻松跑含加速跑",
            "style": "continuous",
            "distance_km": 8,
            "strides": {"reps": 4, "distance_m": 100, "recovery_m": 100},
        },
    }
    compile_workout_prescription(workout, pace_basis="INSUFFICIENT")
    assert "prescription" not in workout
    assert workout["planned_distance_km"] == 8.7
    assert "planned_duration_minutes" not in workout
    assert workout["target_pace_text"] == ""
    spec = WorkoutSpecification.model_validate(workout["structured_workout"])
    totals = validate_prescription_totals(
        spec, claimed_distance_km=workout["planned_distance_km"], require_bounded_estimate=True
    )
    assert totals.distance_m.kind == "EXACT"
    assert totals.distance_m.lower == 8700
    assert totals.quality_distance_m.lower == 0
    assert all(step.intensity_zone == "E" for step in spec.expanded_steps() if step.kind == "RUN")
    assert "加速跑" in (spec.description or "")


def test_continuous_time_and_lsd_zone_mapping() -> None:
    workout = {
        "date": "2026-11-08",
        "weekday": "周日",
        "main_type": "LSD",
        "planned_content": "有氧长距离",
        "focus_note": "目的：耐力；注意：平稳；降级：缩短",
        "planned_distance_km": 12,
        "target_pace_text": "",
        "prescription": {
            "name": "有氧长距离",
            "style": "long",
            "duration_min": 75,
        },
    }
    compile_workout_prescription(workout, pace_basis="DISABLED")
    assert workout["planned_distance_km"] is None
    assert workout["planned_duration_minutes"] == 75
    spec = WorkoutSpecification.model_validate(workout["structured_workout"])
    assert spec.steps[0].intensity_zone == "E"  # LSD maps to E


def test_intervals_repeat_variants_and_open_timed_recovery_becomes_rest() -> None:
    # reps=1: no REPEAT
    w1 = {
        "date": "2026-11-03",
        "main_type": "T1",
        "planned_content": "阈值单组",
        "focus_note": "目的：阈值；注意：平稳；降级：减量",
        "prescription": {"style": "intervals", "reps": 1, "rep_distance_m": 3000, "recovery_s": 120},
    }
    compile_workout_prescription(w1, pace_basis="INSUFFICIENT")
    s1 = WorkoutSpecification.model_validate(w1["structured_workout"])
    assert [step.kind for step in s1.steps] == ["RUN"]
    assert w1["planned_distance_km"] == 3.0

    # reps=2: work, recovery, work (no REPEAT)
    w2 = {
        "date": "2026-11-03",
        "main_type": "T1",
        "planned_content": "阈值两组",
        "focus_note": "目的：阈值；注意：平稳；降级：减量",
        "prescription": {"style": "intervals", "reps": 2, "rep_distance_m": 2000, "recovery_s": 120},
    }
    compile_workout_prescription(w2, pace_basis="INSUFFICIENT")
    s2 = WorkoutSpecification.model_validate(w2["structured_workout"])
    assert [step.kind for step in s2.steps] == ["RUN", "REST", "RUN"]
    assert s2.steps[1].intensity_zone is None
    assert w2["planned_distance_km"] == 4.0

    # reps=4: REPEAT(3) + trailing RUN, exact distance preserved via REST(TIME)
    w4 = {
        "date": "2026-11-03",
        "main_type": "T1",
        "planned_content": "阈值间歇 4×2km",
        "focus_note": "目的：阈值；注意：平稳；降级：减量",
        "prescription": {
            "style": "intervals",
            "warmup_km": 2,
            "reps": 4,
            "rep_distance_m": 2000,
            "recovery_s": 90,
            "cooldown_km": 1,
        },
    }
    compile_workout_prescription(w4, pace_basis="INSUFFICIENT")
    s4 = WorkoutSpecification.model_validate(w4["structured_workout"])
    assert [step.kind for step in s4.steps] == ["WARMUP", "REPEAT", "RUN", "COOLDOWN"]
    assert s4.steps[1].iterations == 3
    assert s4.steps[1].steps[1].kind == "REST"
    assert w4["planned_distance_km"] == 11.0
    totals = validate_prescription_totals(s4, claimed_distance_km=11.0, require_bounded_estimate=True)
    assert totals.distance_m.kind == "EXACT"

    # recovery_after_last=True with verified pace range
    wr = {
        "date": "2026-11-03",
        "main_type": "I",
        "planned_content": "间歇跑 4×1km",
        "focus_note": "目的：VO2；注意：受控；降级：减组",
        "prescription": {
            "style": "intervals",
            "reps": 4,
            "rep_distance_m": 1000,
            "work_pace_range_s": [230, 220],  # reversed -> swapped cleanly
            "recovery_m": 400,
            "recovery_after_last": True,
        },
    }
    compile_workout_prescription(wr, pace_basis="VERIFIED")
    sr = WorkoutSpecification.model_validate(wr["structured_workout"])
    assert len(sr.steps) == 1 and sr.steps[0].kind == "REPEAT" and sr.steps[0].iterations == 4
    assert sr.steps[0].steps[0].target.fastest_seconds_per_km == 220
    assert sr.steps[0].steps[0].target.slowest_seconds_per_km == 230
    assert wr["planned_distance_km"] == 5.6
    assert "3:40–3:50/km" in wr["target_pace_text"]


def test_segments_progressive_lsd_short_stride_and_real_conflict_preserved() -> None:
    # Progressive LSD: E -> M
    lsd = {
        "date": "2026-11-08",
        "main_type": "LSD",
        "planned_content": "渐进长距离",
        "focus_note": "目的：耐力；注意：后段稳健；降级：全E",
        "prescription": {
            "style": "segments",
            "segments": [
                {"role": "run", "distance_km": 12, "zone": "E"},
                {"role": "run", "distance_km": 4, "zone": "M"},
            ],
        },
    }
    compile_workout_prescription(lsd, pace_basis="INSUFFICIENT")
    assert lsd["planned_distance_km"] == 16.0
    spec = WorkoutSpecification.model_validate(lsd["structured_workout"])
    assert [step.intensity_zone for step in spec.steps] == ["E", "M"]

    # Short stride segment on E (<=400m, R) -> compiled safely as E + description note
    easy_stride = {
        "date": "2026-11-04",
        "main_type": "E",
        "planned_content": "轻松跑加加速跑",
        "focus_note": "目的：激活；注意：放松；降级：跳过加速跑",
        "prescription": {
            "style": "segments",
            "segments": [
                {"role": "run", "distance_km": 6, "zone": "E"},
                {"role": "run", "distance_m": 100, "zone": "R", "reps": 4, "recovery_m": 100},
            ],
        },
    }
    compile_workout_prescription(easy_stride, pace_basis="INSUFFICIENT")
    es_spec = WorkoutSpecification.model_validate(easy_stride["structured_workout"])
    assert all(step.intensity_zone == "E" for step in es_spec.expanded_steps() if step.kind == "RUN")
    assert "加速跑" in (es_spec.description or "")

    # Large quality segment on E (>400m, T1) is NOT masked
    bad_easy = {
        "date": "2026-11-04",
        "main_type": "E",
        "planned_content": "误标轻松跑",
        "focus_note": "目的：恢复；注意：轻松；降级：缩短",
        "prescription": {
            "style": "segments",
            "segments": [
                {"role": "run", "distance_km": 4, "zone": "E"},
                {"role": "run", "distance_km": 3, "zone": "T1"},
            ],
        },
    }
    compile_workout_prescription(bad_easy, pace_basis="INSUFFICIENT")
    be_spec = WorkoutSpecification.model_validate(bad_easy["structured_workout"])
    assert any(step.kind == "RUN" and step.intensity_zone == "T1" for step in be_spec.steps)


def test_unfounded_pace_range_rejected_and_daily_budget_overflow_preserved() -> None:
    paced = {
        "date": "2026-11-02",
        "main_type": "E",
        "planned_content": "轻松跑",
        "focus_note": "目的：有氧；注意：轻松；降级：减量",
        "prescription": {"style": "continuous", "distance_km": 8, "pace_range_s": [300, 330]},
    }
    with pytest.raises(WorkoutCompileError) as exc_info:
        compile_workout_prescription(paced, pace_basis="INSUFFICIENT")
    assert exc_info.value.code == "UNFOUNDED_PACE_RANGE"

    with pytest.raises(WorkoutCompileError) as exc_info_disabled:
        compile_workout_prescription(paced, pace_basis="DISABLED")
    assert exc_info_disabled.value.code == "UNFOUNDED_PACE_RANGE"

    # Daily budget overflow is NOT silently shrunk; validate_plan_constraints rejects it.
    start = date(2026, 11, 2)
    payload = _make_request(start, daily_available_minutes={"周一": 40})
    weeks = [
        {
            "block_name": "Week 1",
            "phase_name": "基础期",
            "focus": "时间测试",
            "planned_distance_km": None,
            "workouts": [
                {
                    "date": start.isoformat(),
                    "weekday": "周一",
                    "main_type": "E",
                    "planned_content": "超时轻松跑",
                    "focus_note": "目的：有氧；注意：轻松；降级：减量",
                    "planned_distance_km": None,
                    "target_pace_text": "",
                    "prescription": {"style": "continuous", "duration_min": 60},
                }
            ],
        }
    ]
    compile_plan_weeks(weeks, payload=payload, pace_basis="INSUFFICIENT")
    plan = {
        "prescription_version": "1.0",
        "title": "时间上限测试",
        "start_date": start.isoformat(),
        "end_date": (start + timedelta(days=6)).isoformat(),
        "target_race_date": None,
        "target_result": None,
        "target_distance": None,
        "risk_notes": ["测试风险"],
        "weeks": weeks,
    }
    with pytest.raises(Exception, match="每日可用训练时间"):
        validate_plan_constraints(plan, payload)


def test_full_race_week_compiles_and_passes_strict_validate_generated_plan() -> None:
    start = date(2026, 11, 2)
    race_day = start + timedelta(days=6)
    payload = _make_request(start, plan_weeks=1, target_race_date=race_day)
    weeks = [
        {
            "block_name": "Week 1：赛前减量与比赛周",
            "phase_name": "调整期",
            "focus": "减量激活与半马比赛",
            "planned_distance_km": 40,
            "workouts": [
                {
                    "date": start.isoformat(),
                    "weekday": "周一",
                    "main_type": "E",
                    "planned_content": "轻松跑含加速跑",
                    "focus_note": "目的：保持步频；注意：放松；降级：跳过加速跑",
                    "planned_distance_km": 7,
                    "target_pace_text": "",
                    "prescription": {
                        "style": "continuous",
                        "distance_km": 6,
                        "strides": {"reps": 4, "distance_m": 100, "recovery_m": 100},
                    },
                },
                {
                    "date": (start + timedelta(days=1)).isoformat(),
                    "weekday": "周二",
                    "main_type": "T1",
                    "planned_content": "赛前轻阈值",
                    "focus_note": "目的：激活；注意：不力竭；降级：减为2组",
                    "planned_distance_km": 8,
                    "target_pace_text": "",
                    "prescription": {
                        "style": "intervals",
                        "warmup_km": 2,
                        "reps": 3,
                        "rep_distance_m": 1000,
                        "recovery_s": 90,
                        "cooldown_km": 1,
                    },
                },
                {
                    "date": (start + timedelta(days=2)).isoformat(),
                    "weekday": "周三",
                    "main_type": "Rest",
                    "planned_content": "休息",
                    "focus_note": "恢复",
                    "planned_distance_km": 0,
                    "target_pace_text": "",
                },
                {
                    "date": race_day.isoformat(),
                    "weekday": "周日",
                    "main_type": "M",
                    "planned_content": "半马比赛",
                    "focus_note": "目的：完赛；注意：前稳后快；降级：按体感放慢",
                    "planned_distance_km": 21.1,
                    "target_pace_text": "",
                    "prescription": {"style": "continuous", "distance_km": 21.1},
                },
            ],
        }
    ]
    compile_plan_weeks(weeks, payload=payload, pace_basis="INSUFFICIENT")
    plan = {
        "prescription_version": "1.0",
        "title": "半马赛前减量与比赛周",
        "start_date": start.isoformat(),
        "end_date": race_day.isoformat(),
        "target_race_date": race_day.isoformat(),
        "target_result": None,
        "target_distance": "half_marathon",
        "risk_notes": ["比赛日请结合体感与气温控制配速。"],
        "weeks": weeks,
    }
    validated = validate_generated_plan(json.dumps(plan, ensure_ascii=False), payload)
    assert validated["prescription_validation"]["status"] == "STRUCTURED_CHECKED"
    assert validated["weeks"][0]["workouts"][0]["planned_distance_km"] == 6.7
    assert validated["weeks"][0]["workouts"][1]["planned_distance_km"] == 6.0
    assert validated["weeks"][0]["workouts"][3]["planned_distance_km"] == 21.1
    assert validated["weeks"][0]["planned_distance_km"] == 33.8
    assert isinstance(AIPlanOutputError("OUTPUT_SCHEMA_INVALID", "ok"), Exception)
