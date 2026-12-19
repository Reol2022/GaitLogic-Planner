"""Pure deterministic metrics. Inputs are ownership-checked stored facts, not model output."""
from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import date
import re

_REF = re.compile(r"(?:workout_log|external_activity):[1-9][0-9]{0,17}")
_BASE = {
    "distance_km": "km", "duration_seconds": "s", "moving_time_seconds": "s",
    "timer_time_seconds": "s", "elapsed_time_seconds": "s",
    "average_pace_seconds_per_km": "s/km", "average_speed_mps": "m/s",
    "average_heart_rate_bpm": "bpm", "max_heart_rate_bpm": "bpm", "average_cadence_spm": "spm",
}


def positive(value):
    return value if type(value) in (int, float) and math.isfinite(value) and value > 0 else None


def compare_recorded_sessions(target, history) -> dict:
    """Descriptive matched log samples, not longitudinal fitness inference."""
    accepted = {"USER_CONFIRMED", "PROVIDER_DECLARED"}
    unavailable = {"sample_count": 0, "samples": [], "limitations": ["NO_COMPARABLE_CONFIRMED_SAMPLE"]}
    if not isinstance(target, Mapping) or target.get("actual_type_confirmation") not in accepted:
        return unavailable
    name = target.get("actual_training_type")
    if not name or str(name).lower() == "unknown":
        return unavailable
    distance, seconds = positive(target.get("distance_km")), positive(target.get("duration_seconds"))
    target_ref = target.get("record_ref")
    if not distance or not seconds or not isinstance(target_ref, str) or not _REF.fullmatch(target_ref):
        return unavailable
    candidates = []
    seen = {target_ref}
    for row in history[:20]:
        if not isinstance(row, Mapping) or row.get("actual_training_type") != name or row.get("actual_type_confirmation") not in accepted:
            continue
        ref = row.get("record_ref")
        if not isinstance(ref, str) or ref in seen or not _REF.fullmatch(ref):
            continue
        try:
            days_before = (date.fromisoformat(target["date"]) - date.fromisoformat(row["date"])).days
        except (KeyError, ValueError, TypeError):
            continue
        km, time = positive(row.get("distance_km")), positive(row.get("duration_seconds"))
        if not km or not time or not 1 <= days_before <= 28 or abs(km - distance) > .10 * distance or abs(time - seconds) > .15 * seconds:
            continue
        seen.add(ref)
        candidates.append((days_before, ref, {
            "source_refs": [target_ref, ref], "date": row["date"], "distance_km": km, "duration_seconds": time,
            "average_heart_rate_bpm": positive(row.get("average_heart_rate", row.get("average_heart_rate_bpm"))),
            "actual_type_confirmation": row["actual_type_confirmation"],
        }))
    samples = [item[2] for item in sorted(candidates)[:3]]
    return {"sample_count": len(samples), "samples": samples,
            "method": "SAME_CONFIRMED_TYPE_28_DAYS_DISTANCE_10_PERCENT_DURATION_15_PERCENT",
            "limitations": ["NOT_MATCHED_FOR_GRADE_WEATHER_OR_DEVICE", "NOT_EVIDENCE_OF_FITNESS_CHANGE"]
            if samples else unavailable["limitations"]}


def linked_activity_summaries(detail: Mapping) -> list[dict]:
    """Project ownership-checked links as separate facts, never as laps."""
    if detail.get("selection_required") is not True or detail.get("selected_activity") is not None:
        return []
    rows = detail.get("activities")
    if not isinstance(rows, list):
        return []
    summaries, seen = [], set()
    for row in rows[:20]:
        ref = row.get("activity_ref") if isinstance(row, Mapping) else None
        if not isinstance(ref, str) or not ref.startswith("external_activity:") or not _REF.fullmatch(ref) or ref in seen:
            continue
        seen.add(ref)
        metrics = [
            {"metric_id": key, "value": positive(row.get(key)), "unit": unit, "source_refs": [ref],
             "method": "STORED_LINKED_ACTIVITY_SUMMARY", "scope": "LINKED_ACTIVITY_SUMMARY"}
            for key, unit in _BASE.items() if positive(row.get(key)) is not None
        ]
        summaries.append({"scope": "LINKED_ACTIVITY_SUMMARY", "source_ref": ref,
                          "metrics": metrics, "segments": [], "limitations": ["LAPS_NOT_SELECTED"]})
        if len(summaries) == 6:
            break
    return summaries


def analyze_workout(detail: Mapping) -> dict:
    """Never combine activities, auto-label a race, or infer physiological adaptation."""
    selected = detail.get("selected_activity")
    record = detail.get("record")
    source = selected if isinstance(selected, Mapping) else record if isinstance(record, Mapping) else {}
    ref = source.get("activity_ref") if source is selected else source.get("record_ref")
    if not isinstance(ref, str) or not _REF.fullmatch(ref):
        return {}
    notes = []
    metrics = []
    observed = source.get("date")
    if not isinstance(observed, str):
        observed = None

    def add(name, value, unit, method, coverage=None):
        if value is not None:
            metrics.append(dict(metric_id=name, value=value, unit=unit, source_refs=[ref],
                                method=method, scope="SELECTED_ACTIVITY" if source is selected else "WORKOUT_LOG_SUMMARY",
                                observed_date=observed, coverage=coverage))

    provider = "STORED_ACTIVITY" if source is selected else "STORED_LOG"
    for key, unit in _BASE.items():
        field = "average_heart_rate" if key == "average_heart_rate_bpm" and source is not selected else key
        add(key, positive(source.get(field)), unit, provider)
    km = positive(source.get("distance_km"))
    duration = positive(source.get("timer_time_seconds"))
    if km and duration:
        add("timer_pace", round(duration / km, 2), "s/km", "TIMER_SECONDS_DIVIDED_BY_DISTANCE_KM")
    classification = detail.get("activity_classification") or {}
    if (source is selected and classification.get("event_type") == "race"
            and classification.get("event_type_source") == "GARMIN_EVENT_TYPE"):
        add("provider_race_activity_elapsed", positive(source.get("elapsed_time_seconds")), "s",
            "PROVIDER_RACE_LABEL_ACTIVITY_ELAPSED_NOT_CERTIFIED_RESULT")

    data = dict(scope="SELECTED_ACTIVITY" if source is selected else "WORKOUT_LOG_SUMMARY",
                source_ref=ref, metrics=metrics, limitations=notes, segments=[])
    if source is not selected or detail.get("selection_required"):
        notes.append("SELECT_ACTIVITY_FOR_SPLITS")
        children = linked_activity_summaries(detail)
        if children:
            data["linked_activity_summaries"] = children
            if detail.get("linked_activity_count", len(children)) > len(children):
                notes.append("LINKED_ACTIVITY_SUMMARIES_LIMITED")
        return data

    # Only the vetted additive projection is eligible. Its raw roll-ups may overlap.
    rows = detail.get("normalized_segments")
    validation = detail.get("segment_validation") or {}
    if (not isinstance(rows, list) or not 1 <= len(rows) <= 100
            or validation.get("structure_complete") is not True
            or detail.get("normalized_structure_complete") is not True
            or detail.get("segment_distance_consistent") is not True):
        notes.append("VERIFIED_SPLITS_UNAVAILABLE")
        return data
    segments = []
    last_index = 0
    for row in rows:
        if not isinstance(row, Mapping) or row.get("activity_ref") != ref:
            break
        index, distance, elapsed = row.get("index"), positive(row.get("distance_m")), positive(row.get("duration_seconds"))
        if type(index) is not int or index <= last_index or not distance or not elapsed:
            break
        last_index = index
        segments.append(dict(index=index, role=row.get("role"), distance_m=distance, duration_s=elapsed,
                             pace_s_per_km=round(1000 * elapsed / distance, 2),
                             heart_rate_bpm=positive(row.get("average_heart_rate_bpm"))))
    if len(segments) != len(rows):
        notes.append("SPLIT_PROVENANCE_OR_COVERAGE_INCOMPLETE")
        return data

    data["segments"] = segments[:24]
    add("valid_segment_count", len(segments), "count", "VERIFIED_ADDITIVE_SEGMENTS")
    work_indexes = {part["lap_index"] for part in classification.get("components", [])
                    if isinstance(part, Mapping) and part.get("type") == "work_interval"
                    and type(part.get("lap_index")) is int} if (
        classification.get("claim_type") == "DETERMINISTIC_DERIVATION"
        and classification.get("evidence_source") == "STORED_GARMIN_LAPS"
        and classification.get("requires_confirmation") is False) else set()
    work = [row for row in segments if row["index"] in work_indexes]
    if work:
        data["work_segment_indexes"] = [row["index"] for row in work][:24]
        add("work_segment_count", len(work), "count", "EXPLICIT_WORK_ROLE")
        add("work_distance", round(sum(x["distance_m"] for x in work), 3), "m", "SUM_OF_EXPLICIT_WORK_SEGMENTS")
        add("work_time", round(sum(x["duration_s"] for x in work), 2), "s", "SUM_OF_EXPLICIT_WORK_SEGMENTS")
        add("work_pace", round(1000 * sum(x["duration_s"] for x in work) / sum(x["distance_m"] for x in work), 2),
            "s/km", "WORK_DURATION_DIVIDED_BY_WORK_DISTANCE", len(work))
        if len(work) > 1 and min(x["distance_m"] for x in work) >= .95 * max(x["distance_m"] for x in work):
            add("fastest_work_split_pace", min(x["pace_s_per_km"] for x in work), "s/km", "MIN_PACE_MATCHED_WORK_DISTANCE", len(work))
            add("slowest_work_split_pace", max(x["pace_s_per_km"] for x in work), "s/km", "MAX_PACE_MATCHED_WORK_DISTANCE", len(work))
            add("last_minus_first_work_pace", round(work[-1]["pace_s_per_km"] - work[0]["pace_s_per_km"], 2),
                "s/km", "LAST_MINUS_FIRST_MATCHED_WORK_DISTANCE", len(work))
            weight = sum(x["distance_m"] for x in work)
            mean = 1000 * sum(x["duration_s"] for x in work) / weight
            spread = math.sqrt(sum(x["distance_m"] * (1000 * x["duration_s"] / x["distance_m"] - mean) ** 2 for x in work) / weight)
            add("work_pace_stddev", round(spread, 2), "s/km", "DISTANCE_WEIGHTED_POPULATION_STDDEV_MATCHED_WORK", len(work))
    else:
        notes.append("WORK_REPETITIONS_NOT_IDENTIFIED")
        # Require an actual segment boundary at half the recorded segment distance.
        # No interpolation: uneven boundary, interval roles or warmup mean unavailable.
        if len(segments) >= 2 and all(row["role"] in {"unknown", "distance", "lap", "split"} for row in segments):
            total = sum(row["distance_m"] for row in segments)
            cumulative, elapsed = 0, 0
            for position, row in enumerate(segments[:-1], 1):
                cumulative += row["distance_m"]
                elapsed += row["duration_s"]
                if abs(2 * cumulative - total) <= 1e-6:
                    back = sum(row["duration_s"] for row in segments) - elapsed
                    add("second_minus_first_half_pace", round(1000 * (back - elapsed) / cumulative, 2), "s/km",
                        "ACTUAL_EQUAL_DISTANCE_BOUNDARY_NO_INTERPOLATION", len(segments))
                    if all(part["heart_rate_bpm"] is not None for part in segments):
                        first_hr = sum(part["heart_rate_bpm"] * part["duration_s"] for part in segments[:position]) / elapsed
                        second_hr = sum(part["heart_rate_bpm"] * part["duration_s"] for part in segments[position:]) / back
                        add("second_minus_first_half_average_hr", round(second_hr - first_hr, 2), "bpm",
                            "DURATION_WEIGHTED_SEGMENT_MEANS_NOT_HEART_RATE_DRIFT", len(segments))
                    break
    notes.append("HEART_RATE_DRIFT_AND_RELATIVE_INTENSITY_NOT_INFERRED")
    return data
