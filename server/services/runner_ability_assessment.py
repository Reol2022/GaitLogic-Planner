"""Read-only ability projection, explicitly distinct from an official result."""
from datetime import date
from math import isfinite

from sqlalchemy import select
from sqlalchemy.orm import Session

from planner_core.database.models import ExternalActivity
from server.services.pace_calculator_service import ALGORITHM_VERSION, DISTANCE_METERS, calculate_vdot

# Product evidence admission windows, not physiological expiry thresholds.
RECENT_DAYS = 90
RACE_SAMPLE_LIMIT = 200


def race_candidate(activity, as_of: date) -> dict | None:
    evidence = (activity.field_sources_json or {}).get("event_type_evidence", {})
    if not isinstance(evidence,dict):
        return None
    if (activity.provider != "garmin" or evidence.get("source") != "GARMIN_EVENT_TYPE"
            or evidence.get("event_type") != "race" or activity.data_quality != "valid"
            or activity.source_deleted or activity.ignored_at or activity.activity_date > as_of
            or activity.activity_type not in {"running", "street_running", "track_running"}):
        return None
    if activity.distance_m is None or activity.elapsed_time_seconds is None:
        return None
    meters, seconds = float(activity.distance_m), activity.elapsed_time_seconds
    if not isfinite(meters) or meters <= 0 or seconds <= 0 or not 120 <= seconds * 1000 / meters <= 900:
        return None
    distance, nominal = min(DISTANCE_METERS.items(), key=lambda item: abs(meters-item[1])/item[1])
    if abs(meters-nominal)/nominal > .01:
        return None
    estimate = calculate_vdot(round(meters), seconds)
    if not isfinite(estimate) or estimate <= 0:
        return None
    return {
        "source_ref": f"external_activity:{activity.id}",
        "observed_date": activity.activity_date.isoformat(),
        "nominal_distance_candidate": distance.value,
        "recorded_distance_m": round(meters,2),
        "recorded_elapsed_seconds": seconds,
        "approx_vdot": round(estimate),
        "basis": "PROVIDER_RACE_LABEL_AND_ACTIVITY_ELAPSED_NOT_CERTIFIED_RESULT",
    }


def project_ability(activities, as_of: date, configured: dict | None = None) -> dict:
    candidates = [candidate for activity in activities if (candidate := race_candidate(activity, as_of))]
    candidates.sort(key=lambda row: (row["observed_date"],row["source_ref"]),reverse=True)
    recent = [row for row in candidates if (as_of-date.fromisoformat(row["observed_date"])).days <= RECENT_DAYS]
    peak = max(candidates, key=lambda row: (row["approx_vdot"],row["observed_date"]), default=None)
    distance_specific = []
    for distance in DISTANCE_METERS:
        rows = [row for row in candidates if row["nominal_distance_candidate"] == distance.value]
        if rows:
            distance_specific.append({"distance":distance.value,"latest_observed_candidate":rows[0],
                "best_observed_candidate":max(rows,key=lambda row: row["approx_vdot"]), "verified_pb":None})
    estimates = [row["approx_vdot"] for row in recent]
    estimate_range = [min(estimates),max(estimates)] if len(estimates) >= 2 else None
    return {
        "schema_version":"1.0",
        "as_of":as_of.isoformat(),
        "algorithm":ALGORITHM_VERSION,
        "peak_ability":{"verified_pb":None,"best_stored_race_candidate":peak,"status":"CANDIDATE" if peak else "UNKNOWN"},
        "current_ability":{"verified_current_vdot":None,"recent_observed_candidates":recent[:5],
            "status":"RECENT_CANDIDATES" if recent else "UNKNOWN","recency_window_days":RECENT_DAYS},
        "distance_specific_ability":distance_specific[:6],
        "training_ability":{"configured_pace":configured,"status":"USER_CONFIGURED_NOT_CURRENT_VALIDATED" if configured else "UNKNOWN"},
        "estimated_ability":{"observed_candidate_range":estimate_range,"sample_count":len(recent),
            "status":"OBSERVED_RANGE" if estimate_range else "INSUFFICIENT_COMPARABLE_EVIDENCE",
            "method":"RECENT_PROVIDER_LABELED_RACE_ACTIVITY_APPROX_VDOT_RANGE_NOT_CONFIDENCE_INTERVAL"},
        "limitations":["NO_CERTIFIED_RESULT_OR_VERIFIED_PB_SOURCE",
            "RACE_LABEL_AND_GPS_DISTANCE_ARE_PROVIDER_OBSERVATIONS",
            "LATEST_CONFIGURED_PROFILE_DATE_IS_NOT_RACE_DATE",
            "DO_NOT_SET_TRAINING_PACES_FROM_HISTORICAL_PEAK",
            "RECOVERY_AND_TRAINING_PHASE_MUST_BE_EVALUATED_SEPARATELY",
            "BOUNDED_STORED_SAMPLE_NOT_ALL_TIME_RANKING"],
    }


def assess_runner_ability(db: Session, user_id: int, as_of: date, *, configured: dict | None = None) -> dict:
    # The indexed activity owner/date query only reads normalized device fields.
    # No raw activity payload, unconfirmed training names or cross-user data.
    source = ExternalActivity.field_sources_json["event_type_evidence"]
    rows = list(db.scalars(select(ExternalActivity).where(
        ExternalActivity.user_id == user_id, ExternalActivity.activity_date <= as_of,
        ExternalActivity.provider == "garmin", ExternalActivity.source_deleted.is_(False),
        ExternalActivity.ignored_at.is_(None), ExternalActivity.data_quality == "valid",
        source["source"].as_string() == "GARMIN_EVENT_TYPE", source["event_type"].as_string() == "race",
    ).order_by(ExternalActivity.activity_date.desc(), ExternalActivity.id.desc()).limit(RACE_SAMPLE_LIMIT)))
    return project_ability(rows, as_of, configured)
