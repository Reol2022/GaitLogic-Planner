"""Owner-scoped shadow projections over authoritative plan, log and recovery rows."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from math import isfinite
from statistics import median

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from planner_core.database.models import (
    AdaptivePlanVersionRecord, CoachConversation, CoachMessage, DailyRecoveryCheckin, ExternalActivity, ExternalActivityLap,
    PlannedWorkout, RunnerMemory, TrainingAdjustmentDraft, TrainingBlock, WorkoutLog,
    WorkoutLogExternalActivity,
)
from planner_core.enums import PlannedWorkoutLifecycleStatus
from server.domain.personal_training_response import evaluate_hypothesis
from server.domain.structured_workout import WorkoutSpecification, prescription_totals
from server.schemas.personal_training_response import PersonalResponseReport, ResponseObservation, TrainingFeedbackLink
from server.services import runner_memory
from server.services.runner_ability_assessment import race_candidate
from server.services.training_cycle_lifecycle_service import get_active_cycle
from server.services.training_fact_policy import actual_training_type, classification_evidence, origin_source, record_source
from server.services.weekly_review_stats_service import COMPLETED_STATUSES
from server.integrations.activity_provider.self_evaluation import log_rpe_metadata

LOOKBACK_DAYS = 120
MAX_ROWS = 500
DAY = timedelta(days=1)


def number(value):
    if value is None:
        return None
    value = float(value)
    return value if isfinite(value) and value >= 0 else None


def ref(log):
    return f"workout_log:{log.id}"


def recovery_ref(row):
    return f"daily_recovery_checkin:{row.id}"


def source_value(value):
    return getattr(value, "value", value)


def direction(value, threshold=1):
    return "SUPPORT" if value >= threshold else "CONTRADICT" if value <= 0 else "NEUTRAL"


def fatigue_pair(checkins, before, after):
    first, second = checkins.get(before), checkins.get(after)
    if not first or not second or first.subjective_fatigue is None or second.subjective_fatigue is None:
        return None
    if any(source_value(row.source) not in {"manual", "mixed"} for row in (first, second)):
        return None
    if any(not 1 <= row.subjective_fatigue <= 5 for row in (first, second)):
        return None
    if any((getattr(row, "pain_level", None) or 0) > 0 or getattr(row, "pain_affects_gait", False)
           or getattr(row, "illness_symptoms", None) for row in (first, second)):
        return None
    return first, second


def fatigue_sample(day, logs, first, second, values):
    delta = second.subjective_fatigue - first.subjective_fatigue
    return ResponseObservation(date=day, direction=direction(delta),
        evidence_refs=[*[ref(log) for log in logs], recovery_ref(first), recovery_ref(second)],
        values={**values, "fatigue_before": first.subjective_fatigue,
                "fatigue_after": second.subjective_fatigue, "fatigue_change": delta,
                "fatigue_source": "USER_CHECKIN"},
        conditions={"before_date": str(first.checkin_date), "after_date": str(second.checkin_date),
                    "sleep_before_minutes": first.sleep_duration_minutes,
                    "sleep_after_minutes": second.sleep_duration_minutes,
                    "sleep_before_source": first.sleep_source, "sleep_after_source": second.sleep_source,
                    "hrv_before": number(first.hrv_value), "hrv_after": number(second.hrv_value),
                    "hrv_before_metric": first.hrv_metric, "hrv_after_metric": second.hrv_metric,
                    "hrv_before_source": first.hrv_source, "hrv_after_source": second.hrv_source,
                    "stress_before": first.stress_level, "stress_after": second.stress_level})


def phase_scope(db, owner, today):
    cycle = get_active_cycle(db, owner, as_of_date=today)
    if cycle is None:
        return None
    start = today - timedelta(days=LOOKBACK_DAYS - 1)
    blocks = list(db.scalars(select(TrainingBlock).where(
        TrainingBlock.user_id == owner, TrainingBlock.cycle_id == cycle.id,
        TrainingBlock.archived.is_(False), TrainingBlock.start_date <= today, TrainingBlock.end_date >= start,
    ).order_by(TrainingBlock.id).limit(MAX_ROWS + 1)))
    if len(blocks) > MAX_ROWS:
        return None
    def at(day):
        matches = [block for block in blocks if block.start_date <= day <= block.end_date]
        return matches[0] if len(matches) == 1 else None
    current = at(today)
    if current is None:
        return None
    # Only the continuous, unambiguous stretch of the current named phase.
    def key(block):
        return (block.phase_name or "").strip() or f"block:{block.id}"
    day = today
    while day > start:
        previous = at(day - DAY)
        if previous is None or key(previous) != key(current):
            break
        day -= DAY
    return cycle.id, current, day


def _quality_links(db, owner, log_ids):
    if not log_ids:
        return {}, set()
    linked = list(db.execute(select(WorkoutLogExternalActivity.workout_log_id, ExternalActivity)
        .join(ExternalActivity, and_(ExternalActivity.id == WorkoutLogExternalActivity.external_activity_id,
                                    ExternalActivity.user_id == owner))
        .where(WorkoutLogExternalActivity.user_id == owner, WorkoutLogExternalActivity.workout_log_id.in_(log_ids))
        .limit(MAX_ROWS + 1)))
    direct = list(db.execute(select(ExternalActivity.workout_log_id, ExternalActivity).where(
        ExternalActivity.user_id == owner, ExternalActivity.workout_log_id.in_(log_ids)).limit(MAX_ROWS + 1)))
    if len(linked) > MAX_ROWS or len(direct) > MAX_ROWS:
        return {}, set(log_ids)
    sources = defaultdict(dict)
    for log_id, item in [*linked, *direct]:
        sources[log_id][item.id] = item
    invalid = {log_id for log_id, items in sources.items()
               if any(item.data_quality != "valid" or item.source_deleted or item.ignored_at for item in items.values())}
    activity_owners = defaultdict(set)
    for log_id, items in sources.items():
        for activity_id in items:
            activity_owners[activity_id].add(log_id)
    invalid.update(log_id for owners in activity_owners.values() if len(owners) > 1 for log_id in owners)
    return sources, invalid


def _training_rows(db, owner, cycle_id, start, today):
    # Use all logged sports for competing-activity exclusion, even those not classified.
    rows = list(db.scalars(select(WorkoutLog).where(WorkoutLog.user_id == owner,
        WorkoutLog.activity_date.between(start, today)).order_by(WorkoutLog.activity_date, WorkoutLog.id)
        .limit(MAX_ROWS + 1)))
    if len(rows) > MAX_ROWS:
        return None
    links, invalid = _quality_links(db, owner, [row.id for row in rows])
    completed = [row for row in rows if row.status_normalized in COMPLETED_STATUSES]
    fingerprints = Counter(row.activity_fingerprint for row in completed if row.activity_fingerprint)
    accepted = [row for row in completed if row.sport_type == "running" and row.cycle_id in (None, cycle_id)
        and number(row.actual_distance_km) and row.id not in invalid
        and (not row.activity_fingerprint or fingerprints[row.activity_fingerprint] == 1)
        and (record_source(row.source_type) != "GARMIN" or row.id in links)]
    by_day = defaultdict(list)
    for row in completed:
        by_day[row.activity_date].append(row)
    actual = {}
    for row in accepted:
        classification = classification_evidence(row)
        if classification["confirmation_status"] in {"USER_CONFIRMED", "PROVIDER_DECLARED"}:
            kind = actual_training_type(row)
            if kind in {"long_run", "tempo", "easy", "easy_with_speed", "recovery", "interval_speed", "mixed"}:
                actual[row.id] = kind
    rpes = {}
    for row in accepted:
        meta = log_rpe_metadata(row, linked_activity_count=len(links.get(row.id, {})))
        # RPE comparison requires a known user's session rating; do not substitute device load.
        if meta["scope"] == "SESSION" and meta["source"] == "MANUAL" and row.rpe is not None and 1 <= row.rpe <= 10:
            rpes[row.id] = row.rpe
    return rows, completed, accepted, by_day, actual, rpes


def long_run_samples(accepted, by_day, actual, checkins, start, today):
    candidates = [row for row in accepted if actual.get(row.id) == "long_run"]
    if not candidates:
        return [], {}
    anchor = number(candidates[-1].actual_distance_km)
    samples = []
    last_observed = None
    for log in candidates:
        day = log.activity_date
        distance = number(log.actual_distance_km)
        if (day - DAY < start or day + DAY > today or not .8 * anchor <= distance <= 1.2 * anchor
                or len(by_day[day]) != 1 or by_day[day + DAY]):
            continue
        if last_observed is not None and day - DAY <= last_observed + DAY:
            continue
        pair = fatigue_pair(checkins, day - DAY, day + DAY)
        if pair:
            last_observed = day
            samples.append(fatigue_sample(day, [log], *pair,
                {"actual_distance_km": distance, "training_type": "long_run",
                 "record_source": record_source(log.source_type), "metric_origin": origin_source(log)}))
    return samples, {"anchor_distance_km": anchor, "distance_tolerance_percent": 20}


def threshold_samples(accepted, actual, plans):
    result = []
    for log in accepted:
        plan = plans.get(log.planned_workout_id)
        if actual.get(log.id) != "tempo" or plan is None or plan.workout_date != log.activity_date or not plan.structured_workout:
            continue
        try:
            totals = prescription_totals(WorkoutSpecification.model_validate(plan.structured_workout))
        except (ValueError, TypeError):
            continue
        zones = [zone for zone in totals.zones if zone.zone in {"T1", "T2"}]
        if not zones or any(zone.distance_m.kind != "EXACT" for zone in zones):
            continue
        target = sum(zone.distance_m.known_target for zone in zones) / 1000
        # Require explicit threshold distance feedback, both fields observed as appropriate.
        observed = [number(log.t1_effective_km), number(log.t2_effective_km)]
        if target <= 0 or any(value is None for value in observed):
            continue
        actual_km = sum(observed)
        if actual_km > number(log.actual_distance_km) + .01:
            continue
        # Avoid current plan masquerading as past prescription when modified after activity.
        if plan.updated_at is None or plan.updated_at.date() >= log.activity_date:
            continue
        ratio = actual_km / target
        result.append(ResponseObservation(date=log.activity_date,
            direction="SUPPORT" if .9 <= ratio <= 1.1 else "CONTRADICT",
            evidence_refs=[ref(log), f"planned_workout:{plan.id}"],
            values={"planned_threshold_km": round(target, 3), "recorded_threshold_km": round(actual_km, 3),
                    "completion_ratio": round(ratio, 4), "completion_status": source_value(log.status_normalized),
                    "plan_version": plan.plan_version, "record_source": record_source(log.source_type), "metric_origin": origin_source(log)},
            conditions={"measure": "explicit_effective_threshold_distance_not_split_pace"}))
    if not result:
        return [], {}
    anchor = result[-1].values["planned_threshold_km"]
    return [row for row in result if .8 * anchor <= row.values["planned_threshold_km"] <= 1.2 * anchor
            and sum(item.date == row.date for item in result) == 1], {
        "anchor_threshold_km": anchor, "distance_tolerance_percent": 20}


def load_samples(accepted, by_day, rpes, checkins, start, today):
    daily = {}
    for log in accepted:
        day = log.activity_date
        duration = number(log.actual_duration_seconds)
        if len(by_day[day]) == 1 and duration and log.id in rpes:
            daily[day] = (log, duration / 60 * rpes[log.id])
    samples = []
    last = None
    for day in sorted(daily):
        if day - DAY not in daily or day - 2 * DAY < start or day + DAY > today or by_day[day + DAY]:
            continue
        if last is not None and day - 2 * DAY <= last + DAY:
            continue
        baseline_dates = sorted(prior for prior in daily if prior < day - DAY)[-28:]
        baseline = [daily[prior][1] for prior in baseline_dates]
        if len(baseline) < 7:
            continue
        anchor = median(baseline)
        first_log, first_load = daily[day - DAY]
        second_log, second_load = daily[day]
        if min(first_load, second_load) <= anchor:
            continue
        pair = fatigue_pair(checkins, day - 2 * DAY, day + DAY)
        if pair:
            samples.append(fatigue_sample(day, [first_log, second_log], *pair,
                {"first_srpe_au": round(first_load, 2), "second_srpe_au": round(second_load, 2),
                 "prior_observed_median_au": round(anchor, 2), "prior_sample_count": len(baseline)}))
            # Baseline evidence is essential to verify the relative load classification.
            samples[-1].evidence_refs.extend(ref(daily[prior][0]) for prior in baseline_dates)
            last = day
    return samples


def weekly_samples(rows, accepted, plans, start, today):
    """Compare complete, consecutive non-overlapping pairs of calendar weeks."""
    accepted_ids = {row.id for row in accepted}
    by_plan = {row.planned_workout_id: row for row in rows if row.planned_workout_id is not None}
    weeks = {}
    first = start + timedelta(days=(-start.weekday()) % 7)
    day = first
    noncompleted = {"missed", "skipped", "rest_or_cancelled"}
    while day + timedelta(days=6) < today:
        end = day + timedelta(days=6)
        targets = [plan for plan in plans.values() if day <= plan.workout_date <= end
                   and source_value(plan.main_type_normalized) != "rest"]
        if targets and all(plan.updated_at and plan.updated_at.date() < plan.workout_date for plan in targets):
            logs = [by_plan.get(plan.id) for plan in targets]
            if all(log is not None and log.activity_date == plan.workout_date
                   and (log.id in accepted_ids or (source_value(log.status_normalized) in noncompleted
                       and number(log.actual_distance_km) in (None, 0)))
                   for log, plan in zip(logs, targets)):
                completed = [row for row in rows if day <= row.activity_date <= end
                             and row.status_normalized in COMPLETED_STATUSES and row.sport_type == "running"]
                if all(row.id in accepted_ids for row in completed):
                    refs = sorted({*[f"planned_workout:{plan.id}" for plan in targets],
                                   *[ref(row) for row in logs], *[ref(row) for row in completed]})
                    if len(refs) <= 45:
                        weeks[day] = (sum(number(log.actual_distance_km) for log in completed),
                                      sum(log.id in accepted_ids for log in logs) / len(targets), refs, len(targets))
        day += timedelta(days=7)
    result = []
    prior_used = None
    for day, (distance, rate, refs, count) in sorted(weeks.items()):
        previous = day - timedelta(days=7)
        if previous not in weeks or previous == prior_used:
            continue
        prev_distance, prev_rate, prev_refs, prev_count = weeks[previous]
        if prev_distance <= 0 or distance < prev_distance * 1.1:
            continue
        result.append(ResponseObservation(date=day + timedelta(days=6),
            direction="SUPPORT" if rate < prev_rate else "CONTRADICT",
            evidence_refs=sorted(set(refs + prev_refs)),
            values={"prior_week_km": round(prev_distance, 3), "current_week_km": round(distance, 3),
                    "prior_completion_fraction": round(prev_rate, 4), "current_completion_fraction": round(rate, 4),
                    "prior_planned_sessions": prev_count, "current_planned_sessions": count},
            conditions={"prior_week_start": str(previous), "current_week_start": str(day),
                        "measure": "recorded_running_distance_and_logged_planned_session_completion"}))
        prior_used = day
    return result


def race_split(activity, laps):
    """Timer-pace estimate per recorded half; reject incomplete or inconsistent laps."""
    candidate = race_candidate(activity, activity.activity_date)
    if candidate is None or len(laps) < 2 or [lap.lap_index for lap in laps] != list(
            range(laps[0].lap_index, laps[0].lap_index + len(laps))):
        return None
    if any(lap.data_quality != "valid" or not number(lap.distance_m)
           or not number(lap.timer_time_seconds) for lap in laps):
        return None
    distance = sum(number(lap.distance_m) for lap in laps)
    seconds = sum(lap.timer_time_seconds for lap in laps)
    if not activity.timer_time_seconds or abs(seconds - activity.timer_time_seconds) / activity.timer_time_seconds > .02:
        return None
    if abs(distance - candidate["recorded_distance_m"]) / candidate["recorded_distance_m"] > .01:
        return None
    half = distance / 2
    covered = first_seconds = 0.0
    estimated = False
    for lap in laps:
        meters = number(lap.distance_m)
        included = min(meters, max(0, half - covered))
        if 0 < included < meters:
            estimated = True
        first_seconds += lap.timer_time_seconds * included / meters
        covered += meters
    first = first_seconds * 1000 / half
    second = (seconds - first_seconds) * 1000 / half
    return candidate["nominal_distance_candidate"], ResponseObservation(date=activity.activity_date,
        direction="SUPPORT" if second - first >= 5 else "CONTRADICT" if second <= first else "NEUTRAL",
        evidence_refs=[candidate["source_ref"]],
        values={"first_half_timer_pace_s_per_km": round(first, 2),
                "second_half_timer_pace_s_per_km": round(second, 2), "difference_s_per_km": round(second-first, 2),
                "recorded_lap_distance_km": round(distance / 1000, 3),
                "split_method": "INTERPOLATED_WITHIN_LAP" if estimated else "LAP_BOUNDARY"},
        conditions={"nominal_distance_candidate": candidate["nominal_distance_candidate"], "lap_count": len(laps),
                    "provider": activity.provider})


def race_samples(db, owner, start, today):
    # Owner-filtered relation, only normalized explicit race label.
    source = ExternalActivity.field_sources_json["event_type_evidence"]
    activities = list(db.scalars(select(ExternalActivity).where(
        ExternalActivity.user_id == owner, ExternalActivity.activity_date.between(start, today),
        ExternalActivity.provider == "garmin", ExternalActivity.source_deleted.is_(False),
        ExternalActivity.ignored_at.is_(None), ExternalActivity.data_quality == "valid",
        source["source"].as_string() == "GARMIN_EVENT_TYPE", source["event_type"].as_string() == "race"
    ).order_by(ExternalActivity.activity_date, ExternalActivity.id).limit(31)))
    if len(activities) > 30:
        return [], {}
    if not activities:
        return [], {}
    grouped = defaultdict(list)
    laps = list(db.scalars(select(ExternalActivityLap).join(ExternalActivity).where(
        ExternalActivity.user_id == owner, ExternalActivityLap.external_activity_id.in_([a.id for a in activities])
    ).order_by(ExternalActivityLap.external_activity_id, ExternalActivityLap.lap_index).limit(3001)))
    if len(laps) > 3000:
        return [], {}
    for lap in laps:
        grouped[lap.external_activity_id].append(lap)
    observations = [pair for activity in activities if (pair := race_split(activity, grouped[activity.id]))]
    if not observations:
        return [], {}
    latest_distance = observations[-1][0]
    same_distance = [row for distance, row in observations if distance == latest_distance]
    # Multiple recordings of the same race date cannot count as independent samples.
    unique = [row for row in same_distance if sum(item.date == row.date for item in same_distance) == 1]
    return unique, {"nominal_distance_candidate": latest_distance, "pace_change_gate_s_per_km": 5}


def type_samples(accepted, actual, rpes, by_day):
    # Observations remain descriptive; do not turn relative RPE into a trend or prescription.
    return [ResponseObservation(date=log.activity_date, direction="NEUTRAL", evidence_refs=[ref(log)],
        values={"training_type": actual[log.id], "session_rpe": rpes[log.id],
                "actual_distance_km": number(log.actual_distance_km), "actual_duration_seconds": log.actual_duration_seconds,
                "average_heart_rate_bpm": log.avg_heart_rate, "record_source": record_source(log.source_type), "metric_origin": origin_source(log)},
        conditions={"rpe_source": "USER_SESSION_RATING",
                    "classification_source": classification_evidence(log)["source"]})
        for log in accepted if log.id in actual and log.id in rpes and len(by_day[log.activity_date]) == 1][-40:]


def feedback_links(db, owner, today, cycle_id=None):
    """Join original approved version snapshots to subsequent actual logs and next-day checkins."""
    query = (select(AdaptivePlanVersionRecord, TrainingAdjustmentDraft)
        .join(TrainingAdjustmentDraft, and_(TrainingAdjustmentDraft.id == AdaptivePlanVersionRecord.proposal_id,
                                          TrainingAdjustmentDraft.user_id == owner))
        .where(AdaptivePlanVersionRecord.user_id == owner, TrainingAdjustmentDraft.status == "applied",
               AdaptivePlanVersionRecord.source == "adaptive_proposal_approval"))
    if cycle_id is not None:
        query = query.where(TrainingAdjustmentDraft.cycle_id == cycle_id)
    versions = list(db.execute(query.order_by(AdaptivePlanVersionRecord.id.desc()).limit(5)))
    result = []
    for version, proposal in versions:
        applied_at = proposal.applied_at or version.created_at
        if applied_at is None:
            continue
        for snapshot in (version.after_snapshot_json or [])[:20]:
            try:
                plan_id, plan_version = int(snapshot["plan_id"]), int(snapshot["plan_version"])
                day = date.fromisoformat(snapshot["workout_date"])
            except (ValueError, TypeError, KeyError):
                continue
            if not 0 <= (today - applied_at.date()).days <= LOOKBACK_DAYS or day < applied_at.date():
                continue
            plan = db.scalar(select(PlannedWorkout).where(PlannedWorkout.user_id == owner, PlannedWorkout.id == plan_id))
            current = bool(plan and plan.plan_version == plan_version and plan.workout_date == day
                           and plan.lifecycle_status == PlannedWorkoutLifecycleStatus.planned)
            log = db.scalar(select(WorkoutLog).where(WorkoutLog.user_id == owner, WorkoutLog.planned_workout_id == plan_id,
                WorkoutLog.activity_date == day)) if current and day <= today else None
            if log:
                links, invalid = _quality_links(db, owner, [log.id])
                if log.id in invalid or (record_source(log.source_type) == "GARMIN" and log.id not in links):
                    log = None
            recovery = db.scalar(select(DailyRecoveryCheckin).where(DailyRecoveryCheckin.user_id == owner,
                DailyRecoveryCheckin.checkin_date == day + DAY)) if log and day < today else None
            target = number(snapshot.get("distance_km"))
            actual = number(log.actual_distance_km) if log else None
            # Keep proposal's recorded reason, not an inferred causal outcome or invented expectation.
            codes = (proposal.adjustment_json or {}).get("reason_codes", [])
            rationale = ", ".join(str(code) for code in codes[:5]) if isinstance(codes, list) else None
            original_refs = []
            for change in (proposal.adjustment_json or {}).get("changes", []):
                if isinstance(change, dict) and change.get("plan_id") == plan_id:
                    original_refs = [str(value) for value in change.get("rule_evidence", [])[:20]]
                    break
            result.append(TrainingFeedbackLink(proposal_ref=f"training_adjustment_draft:{proposal.id}",
                version_ref=f"adaptive_plan_version:{version.id}", planned_workout_ref=f"planned_workout:{plan_id}",
                plan_version=plan_version, planned_date=day, planned_distance_km=target,
                actual_record_ref=ref(log) if log else None, actual_distance_km=actual,
                distance_difference_km=round(actual-target, 3) if actual is not None and target is not None else None,
                completion_status=source_value(log.status_normalized) if log else None,
                recovery_ref=recovery_ref(recovery) if recovery else None,
                fatigue_next_day=recovery.subjective_fatigue if recovery and source_value(recovery.source) in {"manual","mixed"} else None,
                expectation=f"计划距离 {target:g} km" if target is not None else None, rationale=rationale, original_evidence_refs=original_refs,
                actual_source=record_source(log.source_type) if log else None,
                actual_duration_seconds=log.actual_duration_seconds if log else None,
                subjective_rpe=log.rpe if log and log_rpe_metadata(log)["source"] == "MANUAL" else None,
                status="VERSION_CHANGED" if not current else "OBSERVED" if log else "AWAITING_OBSERVATION",
                limitations=["已批准的计划与关联日志及次日记录的对照，不能证明建议导致结果。"]))
            if len(result) >= 20:
                return result
    return result


def suppressed_types(db, owner):
    from server.domain.personal_training_response import LABELS
    rows = db.scalars(select(RunnerMemory.value).where(RunnerMemory.user_id == owner,
        RunnerMemory.kind == "RESPONSE_SUPPRESSION", RunnerMemory.status == "active"))
    return sorted({value for value in rows if value in LABELS})


def previous_shadow(db, owner, start, today):
    rows = db.scalars(select(CoachMessage.response_metadata_json).join(CoachConversation).where(
        CoachConversation.user_id == owner, CoachConversation.default_owner_id == owner,
        CoachMessage.role == "assistant", CoachMessage.status == "completed",
        CoachMessage.response_kind == "SHADOW_OBSERVATION",
    ).order_by(CoachMessage.id.desc()).limit(10))
    for metadata in rows:
        raw = (metadata or {}).get("personal_response_shadow")
        try:
            report = PersonalResponseReport.model_validate(raw)
        except ValueError:
            continue
        if report.observation_window and start <= report.as_of <= today and report.hypotheses:
            return {row.hypothesis_type: row for row in report.hypotheses}
    return {}


def assess_personal_response(db: Session, owner: int, today: date, *, expected_cycle_id=None, expected_block_id=None) -> PersonalResponseReport:
    if not runner_memory.enabled(db, owner):
        return PersonalResponseReport(as_of=today, status="DISABLED", limitations=["请先启用跨会话记忆。"])
    suppressed = suppressed_types(db, owner)
    scope = phase_scope(db, owner, today)
    feedback = feedback_links(db, owner, today, cycle_id=expected_cycle_id)
    if scope is None or (expected_cycle_id is not None and scope[0] != expected_cycle_id) or (
            expected_block_id is not None and scope[1].id != expected_block_id):
        return PersonalResponseReport(as_of=today, status="INSUFFICIENT_DATA", suppressed_types=suppressed,
            feedback_links=feedback, limitations=["复盘日期未关联选定的有效且无重叠的训练阶段。"])
    cycle_id, block, start = scope
    root = dict(as_of=today, phase_ref=f"training_block:{block.id}", phase_name=block.phase_name,
                observation_window={"start": start, "end": today}, suppressed_types=suppressed,
                feedback_links=feedback)
    training = _training_rows(db, owner, cycle_id, start, today)
    plans_list = list(db.scalars(select(PlannedWorkout).where(PlannedWorkout.user_id == owner,
        PlannedWorkout.cycle_id == cycle_id, PlannedWorkout.workout_date.between(start, today),
        PlannedWorkout.lifecycle_status == PlannedWorkoutLifecycleStatus.planned).limit(MAX_ROWS + 1)))
    if training is None or len(plans_list) > MAX_ROWS:
        return PersonalResponseReport(**root, status="INSUFFICIENT_DATA",
            limitations=["记录超过当前评估上限，未使用截断样本。"])
    rows, completed, accepted, by_day, actual, rpes = training
    plans = {plan.id: plan for plan in plans_list}
    checkins = {row.checkin_date: row for row in db.scalars(select(DailyRecoveryCheckin).where(
        DailyRecoveryCheckin.user_id == owner, DailyRecoveryCheckin.checkin_date.between(start, today)))}
    long, long_conditions = long_run_samples(accepted, by_day, actual, checkins, start, today)
    threshold, threshold_conditions = threshold_samples(accepted, actual, plans)
    races, race_conditions = race_samples(db, owner, start, today)
    cases = [
        ("long_run_recovery", long, long_conditions, ["仅比较明确课型、接近距离和有前后自述疲劳的记录；未测恢复所需时长。"]),
        ("threshold_completion", threshold, threshold_conditions, ["比较明确记录的阈值有效距离与训练前结构化计划；未测乳酸或分段配速稳定性。"]),
        ("consecutive_load_fatigue", load_samples(accepted, by_day, rpes, checkins, start, today),
         {"baseline": "prior_session_srpe_median", "minimum_baseline_samples": 7}, ["比较高于此前个人记录中位数的连续两日会话 RPE 负荷，无其他完成训练的观察日。"]),
        ("weekly_volume_completion", weekly_samples(rows, accepted, plans, start, today),
         {"volume_increase_gate_percent": 10}, ["只比较两个有明确训练完成记录的完整周。10% 为观察筛选条件，非安全上限。"]),
        ("race_pacing", races, race_conditions, ["设备赛事标签与计时圈数据，非正式比赛成绩。半程可能为圈内线性估计。"]),
        ("workout_type_feedback", type_samples(accepted, actual, rpes, by_day), {}, ["不同课型的自述会话 RPE 与记录指标描述，不建立跨课型因果规律。"]),
    ]
    hypotheses = []
    previous = previous_shadow(db, owner, start, today)
    for kind, samples, conditions, limitations in cases:
        if kind in suppressed:
            continue
        hypothesis = evaluate_hypothesis(kind, samples, today=today, conditions={
            "cycle_ref": f"training_cycle:{cycle_id}", "phase": block.phase_name or f"block:{block.id}", **conditions},
            limitations=limitations)
        if hypothesis:
            prior = previous.get(kind)
            if (prior and prior.conditions.get("cycle_ref") == hypothesis.conditions.get("cycle_ref")
                    and prior.conditions.get("phase") == hypothesis.conditions.get("phase")
                    and prior.evaluation_id != hypothesis.evaluation_id):
                hypothesis = hypothesis.model_copy(update={"previous_status": prior.status,
                    "previous_evaluation_id": prior.evaluation_id})
            hypotheses.append(hypothesis)
    return PersonalResponseReport(**root, status="AVAILABLE" if hypotheses else "INSUFFICIENT_DATA",
        hypotheses=hypotheses, limitations=["仅分析当前连续训练阶段。未记录的活动与恢复数据保留未知。", "所有规律仅在 Shadow Mode 展示。"])
