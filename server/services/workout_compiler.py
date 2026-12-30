"""Deterministic compiler from compact coach intent (`prescription`) to strict structured_workout 1.0."""

from __future__ import annotations

from datetime import date
from math import isfinite
from typing import Any

from server.domain.structured_workout import (
    WorkoutSpecification,
    prescription_totals,
    render_run_paces,
)
from server.schemas.ai_plan import AIPlanGenerateRequest

VALID_ZONES = frozenset({"REC", "E", "M", "T1", "T2", "I", "R"})
EASY_MAIN_TYPES = frozenset({"REC", "E", "LSD", "M"})
QUALITY_MAIN_TYPES = frozenset({"T1", "T2", "I", "R"})
MAIN_TYPE_DEFAULT_ZONE: dict[str, str] = {
    "REC": "REC",
    "E": "E",
    "LSD": "E",
    "M": "M",
    "T1": "T1",
    "T2": "T2",
    "I": "I",
    "R": "R",
    "Mixed": "E",
}
_WEEKDAY_LABELS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
_CONTINUOUS_ALIASES = frozenset({"continuous", "easy", "steady", "long", "race", "tempo"})
_INTERVAL_ALIASES = frozenset({"intervals", "repeat", "repeats", "fartlek", "cruise"})
_SEGMENT_ALIASES = frozenset({"segments", "progression", "mixed", "structured", "combo"})
_ROLE_TO_KIND = {
    "warmup": "WARMUP",
    "wu": "WARMUP",
    "run": "RUN",
    "main": "RUN",
    "work": "RUN",
    "recovery": "RECOVERY",
    "rec": "RECOVERY",
    "jog": "RECOVERY",
    "rest": "REST",
    "cooldown": "COOLDOWN",
    "cd": "COOLDOWN",
}


class WorkoutCompileError(ValueError):
    """Raised when a coach-intent `prescription` cannot be compiled safely."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _pos_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    val = float(value)
    if not isfinite(val) or val <= 0:
        return None
    return val


def _pos_int(value: Any) -> int | None:
    val = _pos_float(value)
    if val is None:
        return None
    rounded = int(round(val))
    return rounded if rounded > 0 else None


def _distance_meters(obj: dict[str, Any], km_key: str, m_key: str) -> int | None:
    meters = _pos_int(obj.get(m_key))
    if meters is not None:
        return min(meters, 200_000)
    km = _pos_float(obj.get(km_key))
    if km is not None:
        computed = int(round(km * 1000.0))
        if computed > 0:
            return min(computed, 200_000)
    return None


def _duration_seconds(obj: dict[str, Any], min_key: str, s_key: str) -> int | None:
    secs = _pos_int(obj.get(s_key))
    if secs is not None:
        return min(secs, 86_400)
    mins = _pos_float(obj.get(min_key))
    if mins is not None:
        computed = int(round(mins * 60.0))
        if computed > 0:
            return min(computed, 86_400)
    return None


def _normalize_zone(raw_zone: Any) -> str | None:
    if not isinstance(raw_zone, str):
        return None
    zone = raw_zone.strip().upper()
    if zone == "LSD":
        return "E"
    return zone if zone in VALID_ZONES else None


def _build_target(raw_pace: Any, pace_basis: str) -> dict[str, Any]:
    if raw_pace is None or raw_pace == "" or raw_pace == []:
        return {"kind": "OPEN"}
    if pace_basis not in {"VERIFIED", "OBSERVED"}:
        raise WorkoutCompileError(
            "UNFOUNDED_PACE_RANGE",
            "当前无数值配速依据或已关闭配速建议，prescription 不得包含 pace_range_s",
        )
    fastest: int | None = None
    slowest: int | None = None
    if isinstance(raw_pace, (list, tuple)) and len(raw_pace) == 2:
        fastest = _pos_int(raw_pace[0])
        slowest = _pos_int(raw_pace[1])
    elif isinstance(raw_pace, dict):
        fastest = _pos_int(raw_pace.get("fastest_seconds_per_km"))
        slowest = _pos_int(raw_pace.get("slowest_seconds_per_km"))
    else:
        raise WorkoutCompileError(
            "INVALID_PACE_RANGE",
            "pace_range_s 必须为 [最快秒/km, 最慢秒/km] 整数二元组",
        )
    if fastest is None or slowest is None:
        raise WorkoutCompileError(
            "INVALID_PACE_RANGE",
            "pace_range_s 必须包含两个正整数（秒/km）",
        )
    if fastest > slowest:
        fastest, slowest = slowest, fastest
    if not (60 <= fastest <= slowest <= 3_600):
        raise WorkoutCompileError(
            "INVALID_PACE_RANGE",
            "pace_range_s 超出合理配速范围（60–3600 秒/km）",
        )
    return {
        "kind": "PACE_RANGE",
        "fastest_seconds_per_km": fastest,
        "slowest_seconds_per_km": slowest,
    }


def _make_step(
    kind: str,
    end: dict[str, Any],
    target: dict[str, Any],
    zone: str | None = None,
) -> dict[str, Any]:
    if kind == "REST":
        if end.get("kind") != "TIME":
            raise WorkoutCompileError("REST_STEP_INVALID", "REST 分段必须使用时长结束条件")
        return {"kind": "REST", "end": end, "target": {"kind": "OPEN"}}
    step: dict[str, Any] = {"kind": kind, "end": end, "target": target}
    if kind in {"WARMUP", "COOLDOWN"}:
        clamped = zone if zone in {"REC", "E"} else "E"
        step["intensity_zone"] = clamped
    elif kind == "RECOVERY":
        clamped = zone if zone in {"REC", "E"} else "REC"
        step["intensity_zone"] = clamped
    elif kind == "RUN":
        norm = _normalize_zone(zone)
        if norm is not None:
            step["intensity_zone"] = norm
    return step


def _append_repeat_block(
    steps: list[dict[str, Any]],
    reps: int,
    work_step: dict[str, Any],
    recovery_step: dict[str, Any] | None,
    *,
    recovery_after_last: bool = False,
) -> None:
    count = max(1, min(50, int(reps)))
    if count == 1:
        steps.append(work_step)
        if recovery_after_last and recovery_step is not None:
            steps.append(recovery_step)
        return
    if recovery_step is None:
        steps.append({"kind": "REPEAT", "iterations": count, "steps": [work_step]})
        return
    if recovery_after_last:
        steps.append(
            {
                "kind": "REPEAT",
                "iterations": count,
                "steps": [work_step, recovery_step],
            }
        )
        return
    if count == 2:
        steps.extend([work_step, recovery_step, work_step])
        return
    steps.append(
        {
            "kind": "REPEAT",
            "iterations": count - 1,
            "steps": [work_step, recovery_step],
        }
    )
    steps.append(work_step)


def _append_optional_bookend(
    steps: list[dict[str, Any]],
    notes: list[str],
    *,
    kind: str,
    label: str,
    distance_m: int | None,
    duration_s: int | None,
    target: dict[str, Any],
    main_is_distance: bool,
) -> None:
    if distance_m is not None:
        if not main_is_distance and target["kind"] == "OPEN":
            notes.append(f"含{label} {distance_m}m")
            return
        steps.append(_make_step(kind, {"kind": "DISTANCE", "meters": distance_m}, target, "E"))
    elif duration_s is not None:
        if main_is_distance and target["kind"] == "OPEN":
            mins = max(1, int(round(duration_s / 60.0)))
            notes.append(f"含{label}约 {mins} 分钟")
            return
        steps.append(_make_step(kind, {"kind": "TIME", "seconds": duration_s}, target, "E"))


def _compile_continuous(
    prescription: dict[str, Any],
    workout: dict[str, Any],
    *,
    main_type: str,
    pace_basis: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    notes: list[str] = []
    main_target = _build_target(prescription.get("pace_range_s"), pace_basis)
    easy_target = _build_target(prescription.get("easy_pace_range_s"), pace_basis)
    if easy_target["kind"] == "OPEN" and main_type in EASY_MAIN_TYPES:
        easy_target = main_target

    main_m = _distance_meters(prescription, "distance_km", "distance_m")
    main_s = _duration_seconds(prescription, "duration_min", "duration_s")
    if main_m is None and main_s is None:
        fallback_km = _pos_float(workout.get("planned_distance_km"))
        fallback_min = _pos_float(workout.get("planned_duration_minutes"))
        if fallback_km is not None:
            main_m = min(int(round(fallback_km * 1000.0)), 200_000)
        elif fallback_min is not None:
            main_s = min(int(round(fallback_min * 60.0)), 86_400)
    if main_m is None and main_s is None:
        raise WorkoutCompileError(
            "MISSING_MAIN_AMOUNT",
            "continuous 处方必须提供 distance_km/distance_m 或 duration_min/duration_s",
        )

    main_is_distance = main_m is not None
    main_end = (
        {"kind": "DISTANCE", "meters": main_m}
        if main_m is not None
        else {"kind": "TIME", "seconds": main_s}
    )

    if main_type == "Mixed":
        main_zone = _normalize_zone(prescription.get("zone")) or "E"
    else:
        main_zone = MAIN_TYPE_DEFAULT_ZONE.get(main_type, "E")

    steps: list[dict[str, Any]] = []
    _append_optional_bookend(
        steps,
        notes,
        kind="WARMUP",
        label="热身",
        distance_m=_distance_meters(prescription, "warmup_km", "warmup_m"),
        duration_s=_duration_seconds(prescription, "warmup_min", "warmup_s"),
        target=easy_target,
        main_is_distance=main_is_distance,
    )
    steps.append(_make_step("RUN", main_end, main_target, main_zone))

    strides = prescription.get("strides")
    if isinstance(strides, dict):
        s_reps = _pos_int(strides.get("reps"))
        if s_reps is not None:
            s_reps = min(s_reps, 20)
            stride_m = _pos_int(strides.get("distance_m")) or 100
            stride_m = min(stride_m, 400)
            stride_zone = "E" if main_type in EASY_MAIN_TYPES else MAIN_TYPE_DEFAULT_ZONE.get(main_type, "E")
            stride_target = (
                _build_target(strides.get("pace_range_s"), pace_basis)
                if strides.get("pace_range_s") is not None
                else {"kind": "OPEN"}
            )
            stride_step = _make_step(
                "RUN",
                {"kind": "DISTANCE", "meters": stride_m},
                stride_target,
                stride_zone,
            )
            rec_m = _distance_meters(strides, "recovery_km", "recovery_m")
            rec_s = _duration_seconds(strides, "recovery_min", "recovery_s")
            if rec_m is not None:
                rec_step = _make_step(
                    "RECOVERY",
                    {"kind": "DISTANCE", "meters": rec_m},
                    {"kind": "OPEN"},
                    "REC",
                )
            elif rec_s is not None:
                if pace_basis not in {"VERIFIED", "OBSERVED"} or (
                    main_is_distance and easy_target["kind"] == "OPEN"
                ):
                    rec_step = _make_step("REST", {"kind": "TIME", "seconds": rec_s}, {"kind": "OPEN"})
                else:
                    rec_step = _make_step(
                        "RECOVERY",
                        {"kind": "TIME", "seconds": rec_s},
                        easy_target,
                        "REC",
                    )
            else:
                rec_step = _make_step(
                    "RECOVERY",
                    {"kind": "DISTANCE", "meters": stride_m},
                    {"kind": "OPEN"},
                    "REC",
                )
            if not main_is_distance and stride_target["kind"] == "OPEN" and main_target["kind"] == "OPEN":
                # Keep pure-TIME workouts unit-consistent while preserving stride coaching intent.
                notes.append(f"主课后含 {s_reps}×{stride_m}m 加速跑（轻松流畅不冲刺）")
            else:
                _append_repeat_block(
                    steps,
                    s_reps,
                    stride_step,
                    rec_step,
                    recovery_after_last=bool(strides.get("recovery_after_last", False)),
                )
                notes.append(f"含 {s_reps}×{stride_m}m 加速跑（轻松流畅不冲刺）")

    _append_optional_bookend(
        steps,
        notes,
        kind="COOLDOWN",
        label="放松",
        distance_m=_distance_meters(prescription, "cooldown_km", "cooldown_m"),
        duration_s=_duration_seconds(prescription, "cooldown_min", "cooldown_s"),
        target=easy_target,
        main_is_distance=main_is_distance,
    )
    return steps, notes


def _compile_intervals(
    prescription: dict[str, Any],
    *,
    main_type: str,
    pace_basis: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    notes: list[str] = []
    easy_target = _build_target(prescription.get("easy_pace_range_s"), pace_basis)
    work_target = _build_target(
        prescription.get("work_pace_range_s") or prescription.get("pace_range_s"),
        pace_basis,
    )

    reps = _pos_int(prescription.get("reps")) or 4
    rep_m = _distance_meters(prescription, "rep_distance_km", "rep_distance_m")
    rep_s = _duration_seconds(prescription, "rep_duration_min", "rep_duration_s")
    if rep_m is None and rep_s is None:
        raise WorkoutCompileError(
            "MISSING_INTERVAL_AMOUNT",
            "intervals 处方必须提供 rep_distance_m/rep_distance_km 或 rep_duration_s/rep_duration_min",
        )
    work_is_distance = rep_m is not None
    work_end = (
        {"kind": "DISTANCE", "meters": rep_m}
        if rep_m is not None
        else {"kind": "TIME", "seconds": rep_s}
    )

    if main_type in QUALITY_MAIN_TYPES:
        work_zone = main_type
    elif main_type in EASY_MAIN_TYPES:
        work_zone = MAIN_TYPE_DEFAULT_ZONE[main_type]
    else:
        work_zone = _normalize_zone(prescription.get("work_zone") or prescription.get("zone")) or "T1"

    work_step = _make_step("RUN", work_end, work_target, work_zone)

    rec_m = _distance_meters(prescription, "recovery_km", "recovery_m")
    rec_s = _duration_seconds(prescription, "recovery_min", "recovery_s")
    recovery_type = str(prescription.get("recovery_type") or "").strip().lower()
    recovery_step: dict[str, Any] | None = None
    if rec_m is not None:
        if not work_is_distance and easy_target["kind"] == "OPEN":
            recovery_step = _make_step(
                "RECOVERY",
                {"kind": "DISTANCE", "meters": rec_m},
                easy_target,
                "REC",
            )
        else:
            recovery_step = _make_step(
                "RECOVERY",
                {"kind": "DISTANCE", "meters": rec_m},
                easy_target,
                "REC",
            )
    elif rec_s is not None:
        if recovery_type == "rest" or (
            work_is_distance and (work_target["kind"] == "OPEN" or easy_target["kind"] == "OPEN")
        ):
            recovery_step = _make_step("REST", {"kind": "TIME", "seconds": rec_s}, {"kind": "OPEN"})
        else:
            recovery_step = _make_step(
                "RECOVERY",
                {"kind": "TIME", "seconds": rec_s},
                easy_target,
                "REC",
            )

    steps: list[dict[str, Any]] = []
    _append_optional_bookend(
        steps,
        notes,
        kind="WARMUP",
        label="热身",
        distance_m=_distance_meters(prescription, "warmup_km", "warmup_m"),
        duration_s=_duration_seconds(prescription, "warmup_min", "warmup_s"),
        target=easy_target,
        main_is_distance=work_is_distance,
    )
    _append_repeat_block(
        steps,
        reps,
        work_step,
        recovery_step,
        recovery_after_last=bool(prescription.get("recovery_after_last", False)),
    )
    _append_optional_bookend(
        steps,
        notes,
        kind="COOLDOWN",
        label="放松",
        distance_m=_distance_meters(prescription, "cooldown_km", "cooldown_m"),
        duration_s=_duration_seconds(prescription, "cooldown_min", "cooldown_s"),
        target=easy_target,
        main_is_distance=work_is_distance,
    )
    return steps, notes


def _compile_segments(
    prescription: dict[str, Any],
    *,
    main_type: str,
    pace_basis: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    raw_segments = prescription.get("segments")
    if not isinstance(raw_segments, list) or not raw_segments:
        raise WorkoutCompileError("MISSING_SEGMENTS", "segments 处方必须提供非空 segments 数组")

    steps: list[dict[str, Any]] = []
    notes: list[str] = []
    for seg in raw_segments:
        if not isinstance(seg, dict):
            raise WorkoutCompileError("INVALID_SEGMENT", "segments 元素必须为对象")
        raw_role = str(seg.get("role") or seg.get("kind") or "run").strip().lower()
        kind = _ROLE_TO_KIND.get(raw_role)
        if kind is None:
            raise WorkoutCompileError("INVALID_SEGMENT_ROLE", f"不支持的分段类型：{raw_role}")
        seg_m = _distance_meters(seg, "distance_km", "distance_m")
        seg_s = _duration_seconds(seg, "duration_min", "duration_s")
        if seg_m is None and seg_s is None:
            raise WorkoutCompileError("MISSING_SEGMENT_AMOUNT", "每个 segment 必须提供距离或时长")
        if kind == "REST":
            if seg_s is None:
                raise WorkoutCompileError("REST_STEP_INVALID", "REST 分段必须提供 duration_s/duration_min")
            end = {"kind": "TIME", "seconds": seg_s}
            target = {"kind": "OPEN"}
        else:
            end = (
                {"kind": "DISTANCE", "meters": seg_m}
                if seg_m is not None
                else {"kind": "TIME", "seconds": seg_s}
            )
            target = _build_target(seg.get("pace_range_s"), pace_basis)

        raw_zone = _normalize_zone(seg.get("zone") or seg.get("intensity_zone"))
        if kind == "RUN":
            if (
                main_type in EASY_MAIN_TYPES
                and raw_zone in {"R", "I"}
                and end["kind"] == "DISTANCE"
                and end["meters"] <= 400
            ):
                zone = "E"
                seg_reps = _pos_int(seg.get("reps")) or 1
                notes.append(f"含 {seg_reps}×{end['meters']}m 加速跑（轻松流畅不冲刺）")
            else:
                zone = raw_zone or MAIN_TYPE_DEFAULT_ZONE.get(main_type, "E")
        else:
            zone = raw_zone

        step = _make_step(kind, end, target, zone)
        seg_reps = _pos_int(seg.get("reps")) or 1
        if seg_reps > 1 and kind != "REST":
            rec_m = _distance_meters(seg, "recovery_km", "recovery_m")
            rec_s = _duration_seconds(seg, "recovery_min", "recovery_s")
            rec_step: dict[str, Any] | None = None
            if rec_m is not None:
                rec_step = _make_step(
                    "RECOVERY", {"kind": "DISTANCE", "meters": rec_m}, {"kind": "OPEN"}, "REC"
                )
            elif rec_s is not None:
                if pace_basis not in {"VERIFIED", "OBSERVED"} and end["kind"] == "DISTANCE":
                    rec_step = _make_step("REST", {"kind": "TIME", "seconds": rec_s}, {"kind": "OPEN"})
                else:
                    rec_step = _make_step(
                        "RECOVERY", {"kind": "TIME", "seconds": rec_s}, {"kind": "OPEN"}, "REC"
                    )
            _append_repeat_block(
                steps,
                seg_reps,
                step,
                rec_step,
                recovery_after_last=bool(seg.get("recovery_after_last", False)),
            )
        else:
            steps.append(step)
    return steps, notes


def compile_workout_prescription(
    workout: dict[str, Any],
    *,
    pace_basis: str,
    daily_budget_minutes: int | None = None,
) -> dict[str, Any]:
    """Compile `workout['prescription']` into strict `structured_workout` 1.0 and derived totals."""
    if not isinstance(workout, dict):
        return workout
    main_type = str(workout.get("main_type") or "").strip()
    if main_type == "Rest":
        workout.pop("prescription", None)
        workout["structured_workout"] = None
        workout["planned_distance_km"] = 0
        return workout

    prescription = workout.get("prescription")
    if not isinstance(prescription, dict):
        return workout

    style = str(prescription.get("style") or "continuous").strip().lower()
    if style in _CONTINUOUS_ALIASES:
        steps, notes = _compile_continuous(
            prescription, workout, main_type=main_type, pace_basis=pace_basis
        )
    elif style in _INTERVAL_ALIASES:
        steps, notes = _compile_intervals(prescription, main_type=main_type, pace_basis=pace_basis)
    elif style in _SEGMENT_ALIASES:
        steps, notes = _compile_segments(prescription, main_type=main_type, pace_basis=pace_basis)
    else:
        raise WorkoutCompileError("UNKNOWN_STYLE", f"不支持的 prescription.style：{style}")

    if not steps:
        raise WorkoutCompileError("EMPTY_STEPS", "prescription 编译后没有可执行分段")

    name = str(
        prescription.get("name") or workout.get("planned_content") or main_type or "跑步训练"
    ).strip()[:100]
    raw_desc = str(prescription.get("description") or "").strip()
    desc_parts = [part for part in (raw_desc, *notes) if part]
    raw_spec: dict[str, Any] = {"name": name, "steps": steps}
    if desc_parts:
        raw_spec["description"] = "；".join(dict.fromkeys(desc_parts))[:1_000]

    try:
        spec = WorkoutSpecification.model_validate(raw_spec)
    except Exception as exc:
        raise WorkoutCompileError("COMPILED_SCHEMA_INVALID", "编译后的 structured_workout 未通过模型校验") from exc

    totals = prescription_totals(spec)
    workout.pop("prescription", None)
    workout["structured_workout"] = spec.model_dump(mode="json")

    if totals.distance_m.kind == "EXACT" and totals.distance_m.lower is not None:
        workout["planned_distance_km"] = round(totals.distance_m.lower / 1000.0, 2)
    elif (
        totals.distance_m.kind == "ESTIMATED"
        and totals.distance_m.lower is not None
        and totals.distance_m.upper is not None
    ):
        workout["planned_distance_km"] = round(
            ((totals.distance_m.lower + totals.distance_m.upper) / 2.0) / 1000.0, 2
        )
    else:
        workout["planned_distance_km"] = None

    if totals.duration_s.kind == "EXACT" and totals.duration_s.lower is not None:
        secs = totals.duration_s.lower
        workout["planned_duration_minutes"] = (
            int(round(secs / 60.0)) if abs(secs % 60) < 1 else round(secs / 60.0, 1)
        )
    elif (
        totals.duration_s.kind == "ESTIMATED"
        and totals.duration_s.lower is not None
        and totals.duration_s.upper is not None
    ):
        existing = workout.get("planned_duration_minutes")
        existing_num = _pos_float(existing)
        if existing_num is not None and (
            totals.duration_s.lower - 60 <= existing_num * 60.0 <= totals.duration_s.upper + 60
        ):
            workout["planned_duration_minutes"] = existing
        else:
            workout["planned_duration_minutes"] = int(
                round(((totals.duration_s.lower + totals.duration_s.upper) / 2.0) / 60.0)
            )
    elif daily_budget_minutes is None:
        workout.pop("planned_duration_minutes", None)

    if not str(workout.get("planned_content") or "").strip():
        workout["planned_content"] = spec.name
    workout["target_pace_text"] = render_run_paces(spec)
    return workout


def compile_plan_weeks(
    weeks: list[dict[str, Any]],
    *,
    payload: AIPlanGenerateRequest,
    pace_basis: str,
) -> list[dict[str, Any]]:
    """Compile any `prescription` intents across weeks and recompute affected weekly totals."""
    for week in weeks:
        if not isinstance(week, dict):
            continue
        workouts = week.get("workouts")
        if not isinstance(workouts, list):
            continue
        compiled_any = False
        for workout in workouts:
            if not isinstance(workout, dict):
                continue
            had_prescription = isinstance(workout.get("prescription"), dict)
            daily_budget: int | None = None
            raw_date = workout.get("date")
            if isinstance(raw_date, str):
                try:
                    day = date.fromisoformat(raw_date)
                except ValueError:
                    day = None
                if day is not None:
                    daily_budget = payload.daily_available_minutes.get(_WEEKDAY_LABELS[day.weekday()])
            compile_workout_prescription(
                workout,
                pace_basis=pace_basis,
                daily_budget_minutes=daily_budget,
            )
            if had_prescription:
                compiled_any = True
        if compiled_any:
            non_rest = [
                w for w in workouts if isinstance(w, dict) and str(w.get("main_type") or "").strip() != "Rest"
            ]
            if any(w.get("planned_distance_km") is None for w in non_rest):
                week["planned_distance_km"] = None
            else:
                week["planned_distance_km"] = round(
                    sum(float(w.get("planned_distance_km") or 0) for w in non_rest),
                    2,
                )
    return weeks
