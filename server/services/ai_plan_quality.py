"""Evidence admission and draft-level review signals for the current AI Plan flow."""

from collections import defaultdict
from datetime import date, timedelta
from math import isfinite
from typing import Literal

from server.schemas.ai_plan import AIPlanGenerateRequest
from server.services.ai_plan_calendar import PlanCalendar
from server.services.runner_ability_assessment import RECENT_DAYS


PaceBasis = Literal["DISABLED", "INSUFFICIENT", "VERIFIED", "OBSERVED"]
# Product review thresholds for unusually large deltas, not injury thresholds.
VOLUME_REVIEW_RATIO = .35
VOLUME_REVIEW_MIN_KM = 5


def _finite_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def plan_pace_basis(request: AIPlanGenerateRequest, context: dict | None) -> PaceBasis:
    if not request.include_pace_guidance:
        return "DISABLED"
    if not request.use_training_context or not context:
        return "INSUFFICIENT"
    ability = (context.get("runner_facts") or {}).get("runner_ability") or {}
    current = ability.get("current_ability") or {}
    try:
        as_of = date.fromisoformat(str(ability["as_of"]))
    except (KeyError, ValueError):
        return "INSUFFICIENT"
    reference_date = max(as_of, request.plan_start_date)
    verified = current.get("verified_current_vdot")
    if _finite_number(verified) and verified > 0 and (reference_date - as_of).days <= RECENT_DAYS:
        return "VERIFIED"

    observations = defaultdict(set)
    for candidate in current.get("recent_observed_candidates") or []:
        if not isinstance(candidate, dict):
            continue
        source = candidate.get("source_ref")
        distance = candidate.get("nominal_distance_candidate")
        vdot = candidate.get("approx_vdot")
        if (candidate.get("basis") != "PROVIDER_RACE_LABEL_AND_ACTIVITY_ELAPSED_NOT_CERTIFIED_RESULT"
                or not isinstance(source, str) or not source or not isinstance(distance, str) or not distance
                or not _finite_number(vdot) or vdot <= 0):
            continue
        try:
            observed = date.fromisoformat(candidate["observed_date"])
        except (KeyError, TypeError, ValueError):
            continue
        if observed <= as_of and (reference_date - observed).days <= RECENT_DAYS:
            observations[distance].add(source)
    return "OBSERVED" if any(len(references) >= 2 for references in observations.values()) else "INSUFFICIENT"


def plan_volume_warnings(
    request: AIPlanGenerateRequest, calendar: PlanCalendar, weeks: list[dict], context: dict | None,
) -> list[str]:
    def has_large_increase(total, reference):
        return total - reference >= max(VOLUME_REVIEW_MIN_KM, reference * VOLUME_REVIEW_RATIO)

    training = ((context or {}).get("runner_facts") or {}).get("training") or {}
    recorded = training.get("recent_4w_avg_recorded_km")
    baseline, source = request.recent_4w_avg_mileage_km, "近四周自述平均周跑量"
    if request.use_training_context and training.get("complete_for_recorded_data") and _finite_number(recorded) and recorded >= 0:
        baseline, source = recorded, "近四周已记录平均周跑量"
    full_week_totals = [
        week.get("planned_distance_km") if calendar.start + timedelta(days=7 * index + 6) <= calendar.end else None
        for index, week in enumerate(weeks)
    ]
    warnings = []
    first = full_week_totals[0]
    if first is not None and has_large_increase(first, baseline):
        warnings.append(f"首周计划跑量 {first:g} km，高于{source} {baseline:g} km，请复核训练基础与安排。")
    for index, total in enumerate(full_week_totals[1:], start=1):
        previous = full_week_totals[index - 1]
        if total is None or previous is None:
            continue
        # Compare against up to two consecutive known weeks so a recovery rebound can reuse the established load.
        earlier = full_week_totals[index - 2] if index >= 2 else None
        reference = previous if earlier is None else max(previous, earlier)
        if reference > 0 and has_large_increase(total, reference):
            warnings.append(f"第 {index + 1} 周计划跑量 {total:g} km，高于此前可比较周的 {reference:g} km，请复核负荷进展。")
    return warnings
