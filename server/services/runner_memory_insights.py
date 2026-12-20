"""Read-through projections: corrections to source records never leave a copied observation."""

from collections import defaultdict
from datetime import date, timedelta
from statistics import median

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from planner_core.database.models import ExternalActivity, PaceProfile, PlanAdjustmentDraft, PlanAdjustmentItem, TrainingBlock, WorkoutLog
from server.agent.professional_training_analysis import compare_recorded_sessions
from server.agent.tools.dependencies import CoachAgentToolDependencies
from server.services import runner_memory
from server.services.training_load_service import COMPLETED_STATUSES, effective_log_rpe, get_recent_training_read


def observation(rows: list[dict], today: date) -> dict | None:
    """Evidence-backed comparison, not a trend or causal claim."""
    if not rows:
        return None
    target = rows[0]
    try:
        target_date = date.fromisoformat(target["date"])
    except (KeyError, ValueError, TypeError):
        return None
    if not 0 <= (today - target_date).days <= 7 or not target.get("source"):
        return None
    matches = compare_recorded_sessions(target, [
        row for row in rows[1:]
        if row.get("source") == target["source"] and row.get("origin_source") == target.get("origin_source")
    ])
    if matches["sample_count"] < 2:
        return None
    target_pace = target["duration_seconds"] / target["distance_km"]
    history_pace = median(sample["duration_seconds"] / sample["distance_km"] for sample in matches["samples"])
    return {
        "kind": "descriptive_matched_sessions", "as_of": today.isoformat(),
        "valid_until": (target_date + timedelta(days=7)).isoformat(),
        "range_start": min(item["date"] for item in matches["samples"]), "range_end": target["date"],
        "source_ref": target["record_ref"], "method_version": "matched_sessions_v1",
        **matches,
        "matched_session_metrics": {
            "target_duration_per_km_s": round(target_pace, 2),
            "median_history_duration_per_km_s": round(history_pace, 2),
            "difference_s_per_km": round(target_pace - history_pace, 2),
        },
        "limitations": ["STRUCTURE_GRADE_WEATHER_AND_RECOVERY_NOT_MATCHED", "NO_CAUSAL_OR_FITNESS_INFERENCE"],
    }


def coaching_history(db: Session, user_id: int) -> list[dict]:
    drafts = list(db.scalars(select(PlanAdjustmentDraft).where(PlanAdjustmentDraft.user_id == user_id)
                            .order_by(PlanAdjustmentDraft.id.desc()).limit(5)))
    applied = {draft.id: draft.applied_at.date() for draft in drafts if draft.applied_at}
    linked: dict[int, list[dict]] = defaultdict(list)
    if applied:
        rows = db.execute(select(PlanAdjustmentItem.draft_id, WorkoutLog)
            .join(WorkoutLog, and_(WorkoutLog.planned_workout_id == PlanAdjustmentItem.planned_workout_id,
                                  WorkoutLog.user_id == user_id))
            .where(PlanAdjustmentItem.draft_id.in_(applied), PlanAdjustmentItem.is_applied.is_(True),
                   WorkoutLog.status_normalized.in_(COMPLETED_STATUSES))
            .order_by(WorkoutLog.id.desc()).limit(30))
        for draft_id, log in rows:
            if log.activity_date is not None and log.activity_date >= applied[draft_id]:
                linked[draft_id].append({"record_ref": f"workout_log:{log.id}", "date": log.activity_date.isoformat(),
                                         "session_rpe": effective_log_rpe(log)})
    return [{"source_ref": f"plan_adjustment_draft:{draft.id}", "status": draft.status.value,
             "updated_at": draft.updated_at, "cycle_ref": f"training_cycle:{draft.cycle_id}",
             "plan_applied": bool(draft.applied_at), "linked_records": linked[draft.id],
             "limitations": ["LINKED_LOG_IS_NOT_PROOF_OF_ADHERENCE_OR_CAUSAL_EFFECT"]}
            for draft in drafts]


def observed_run_times(db: Session, user_id: int, today: date) -> dict:
    from server.services.garmin_sync_service import SUPPORTED_ACTIVITY_TYPES
    start=today-timedelta(days=27)
    values=list(db.scalars(select(ExternalActivity.start_time_local).where(
        ExternalActivity.user_id==user_id,ExternalActivity.activity_date.between(start,today),
        ExternalActivity.source_deleted.is_(False),ExternalActivity.ignored_at.is_(None),
        ExternalActivity.activity_type.in_(SUPPORTED_ACTIVITY_TYPES | {"running"}),
        ExternalActivity.apply_status.in_(("log_created","log_merged","linked_existing")),
    ).order_by(ExternalActivity.activity_date.desc()).limit(200)))
    return {"source":"owner_scoped_device_activity","origin":"Observed","range_start":start,"range_end":today,
        "sample_count":len(values),"morning":sum(5<=row.hour<12 for row in values),
        "evening":sum(17<=row.hour<24 for row in values),
        "other":sum(not (5<=row.hour<12 or 17<=row.hour<24) for row in values),
        "status":"AVAILABLE" if values else "UNKNOWN"}


def profile_sections(projected: dict, preferences: list[dict], run_times: dict) -> dict:
    """Reference existing facts, keep subjective preferences separate from observations."""
    return {
        "runner_profile":{"origin":"Confirmed","source":"current_account","status":"AVAILABLE"},
        "runner_preference":{"origin":"Declared","confirmation":"USER_CONFIRMED","items":preferences},
        "runner_state":{"origin":"Confirmed","source":"formal_training_cycle",
                        "current_cycle":projected.get("current_cycle"),
                        "recovery_source":"runner_state_tool_on_demand"},
        "runner_behavior":{"origin":"Computed","source":"completed_workout_logs",
                           "training_windows":projected["training_windows"],"run_times":run_times},
        "runner_experience":{"origin":"Observed","source":"linked_training_records","items":projected["experiences"],
                             "descriptive_observation":projected["observation"]},
        "runner_ability":{"origin":"Computed","source":"configured_pace_profile",
                          "configured_pace":projected["configured_pace"],"current_verified_ability":None,
                          "historical_verified_pb":None,"status":"CONFIGURED_INPUT_NOT_CURRENT_FITNESS",
                          "assessment":projected.get("ability_assessment") },
    }


def project(db: Session, user_id: int, today: date) -> dict:
    windows = {n: get_recent_training_read(db, user_id=user_id, days=n, limit=20, as_of_date=today)
               for n in (7, 28)}
    rows = [item.model_dump(mode="json", exclude={"brief_review"}) for item in windows[28].items]
    configured = CoachAgentToolDependencies.from_session(db).configured_pace_reference(user_id)
    from server.services.runner_ability_assessment import assess_runner_ability
    ability = assess_runner_ability(db,user_id,today,configured=configured)
    formal = runner_memory.profile(db, user_id, today)
    cycle = formal["current_cycle"]
    if cycle:
        block = db.scalar(select(TrainingBlock).where(
            TrainingBlock.user_id == user_id,
            TrainingBlock.archived.is_(False),
            TrainingBlock.cycle_id == int(cycle["source_ref"].split(":")[1]),
            TrainingBlock.start_date <= today, TrainingBlock.end_date >= today,
        ).order_by(TrainingBlock.sort_order).limit(1))
        cycle["phase"] = None if block is None else {
            "name": block.phase_name, "source_ref": f"training_block:{block.id}", "updated_at": block.updated_at,
        }
        cycle["days_to_race"] = None if cycle["race_date"] is None else (cycle["race_date"] - today).days
    race_inputs = db.scalars(select(PaceProfile).where(PaceProfile.user_id == user_id)
                            .order_by(PaceProfile.updated_at.desc(), PaceProfile.id.desc()).limit(5))
    projected = {
        **formal,
        "as_of": today,
        "configured_pace": configured,
        "ability_assessment": ability,
        "race_results": {"verified_pb": None, "recent_verified": None,
                         "basis": "USER_CONFIGURED_PACE_PROFILE_INPUT_NOT_PB",
                         "configured_inputs": [{"source_ref": f"pace_profile:{record.id}",
                                                "distance": record.race_distance.value,
                                                "result_seconds": record.race_result_seconds,
                                                "updated_at": record.updated_at}
                                               for record in race_inputs]},
        "training_windows": [{"days": n, "start": window.start_date, "end": window.end_date,
                              "distance_km": window.total_distance_km, "sessions": window.total_sessions,
                              "classified_key_sessions": window.completed_key_sessions,
                              "source": "completed_workout_logs",
                              "status": "RECORDED" if window.total_distance_km is not None else "UNKNOWN"}
                             for n, window in windows.items()],
        "observation": observation(sorted(rows, key=lambda item: item["date"], reverse=True), today),
        "experiences": coaching_history(db, user_id),
    }
    preferences=[{"kind":row.kind,"value":row.value,"valid_until":row.valid_until,
        "source_type":row.source_type,"source_ref":row.source_ref,"version":row.version}
        for row in runner_memory.memories(db,user_id,today) if row.status=="active" and row.kind!="RESPONSE_SUPPRESSION"] if runner_memory.enabled(db,user_id) else []
    projected["profile_sections"]=profile_sections(projected,preferences,observed_run_times(db,user_id,today))
    return projected
