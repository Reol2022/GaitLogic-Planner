"""Versioned, read-only evidence; no inference of medical readiness."""
from datetime import date, timedelta
from statistics import median
from typing import Literal

from pydantic import BaseModel, JsonValue
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from planner_core.database.models import PaceProfile
from server.common.exceptions import BadRequestError
from server.mcp.facts_v2 import read_recovery
from server.services.garmin_smart_sync_service import status as sync_status
from server.services.native_training_load_service import read_native_activity_load
from server.services.training_fact_policy import actual_training_type, classification_coverage, recorded_distance
from server.services.training_load_service import _query_logs, session_srpe_load, effective_log_rpe
from server.services.weekly_review_stats_service import local_today


class Dimension(BaseModel):
    status: Literal['AVAILABLE', 'PARTIAL', 'UNKNOWN', 'NOT_AUTHORIZED']
    facts: dict[str, JsonValue]
    source: str
    start_date: date | None
    end_date: date | None
    method: str
    samples: int | None
    eligible: int | None
    limitations: list[str]


class RunnerIntelligence(BaseModel):
    as_of: date
    dimensions: dict[str, Dimension]


def fitness(db, user_id):
    profiles = list(db.scalars(select(PaceProfile).where(PaceProfile.user_id == user_id)
        .options(selectinload(PaceProfile.zones)).order_by(PaceProfile.id.desc()).limit(5)))
    return Dimension(status='PARTIAL' if profiles else 'UNKNOWN', source='SAVED_PACE_PROFILE',
        start_date=None, end_date=None, method='RECENT_CONFIGURED_PROFILES_V1', samples=len(profiles), eligible=None,
        facts={'profiles': [{
            'profile_id': p.id, 'name': p.name, 'race_distance': p.race_distance.value,
            'configured_race_result_seconds': p.race_result_seconds,
            'vdot_estimate': float(p.vdot), 'algorithm': p.algorithm_version,
            'pace_zones': [{'code': z.zone_code.value, 'fastest_seconds_per_km': z.pace_min_seconds_per_km,
                            'slowest_seconds_per_km': z.pace_max_seconds_per_km}
                           for z in sorted(p.zones, key=lambda z: z.sort_order)],
        } for p in profiles]},
        limitations=['NOT_VERIFIED_RACE_RESULTS_OR_ACTIVE_PROFILE_SELECTION',
                     'NO_VERIFIED_PB_DEVICE_VO2MAX_HEART_RATE_ZONES_OR_PREDICTIONS'])


def _recovery(db, uid, end, dimension, authorized):
    if not authorized:
        return dimension('NOT_AUTHORIZED', 'RECOVERY_SCOPE_REQUIRED_V1', 'NONE', {},
                         ['NO_RECOVERY_DATA_QUERIED'])
    trend = read_recovery(db, uid, start_date=end-timedelta(days=27), end_date=end)
    records = trend.daily_records
    historical = [r for r in records if r.date < end and r.hrv_unit == 'MS' and r.hrv_value is not None
                  and r.hrv_value > 0 and r.field_sources.get('hrv_value') == 'garmin']
    recent = records[-1] if records and records[-1].date == end else None
    compatible = all(r.hrv_metric == historical[0].hrv_metric for r in historical) if historical else False
    baseline = median(r.hrv_value for r in historical) if len(historical) >= 14 and compatible else None
    days_with_evidence = sum(any(getattr(day, field) is not None for field in
        ('hrv_value', 'resting_heart_rate_bpm', 'sleep_duration_minutes', 'subjective_fatigue')) for day in records)
    return dimension('PARTIAL' if days_with_evidence else 'UNKNOWN', 'GARMIN_HRV_MS_HISTORICAL_MEDIAN_V1',
        'STORED_RECOVERY_CHECKINS', {
            'hrv_baseline_median_ms': baseline, 'baseline_samples': len(historical),
            'baseline_minimum_samples': 14,
            'today': {key: getattr(recent, key) for key in ('hrv_value', 'hrv_unit', 'resting_heart_rate_bpm',
                            'sleep_duration_minutes', 'subjective_fatigue', 'field_sources')} if recent else None,
            'last_successful_sync_at': trend.last_successful_sync_at,
        }, ['MEDIAN_USES_PRIOR_27_DAYS_ONLY', 'NOT_MEDICAL_READINESS_OR_DEVICE_BASELINE'], days_with_evidence, 28)


def runner_intelligence(db, uid, *, as_of=None, recovery_authorized=False):
    end = as_of or local_today()
    if end > local_today() or end < date(1900, 2, 1):
        raise BadRequestError('Invalid evidence date.', error_code='INVALID_ARGUMENT')
    start = end-timedelta(days=27)

    def dimension(status, method, source, facts, limitations, samples=None, eligible=None):
        return Dimension(status=status, facts=facts, method=method, source=source, start_date=start, end_date=end,
                         limitations=limitations, samples=samples, eligible=eligible)

    rows = _query_logs(db, uid, start, end, 5001)
    truncated = len(rows) > 5000
    logs = [log for log, _ in rows[:5000]]
    distances = [recorded_distance(log.actual_distance_km) for log in logs]
    durations = [log.actual_duration_seconds for log in logs if log.actual_duration_seconds is not None]
    measured = [d for d in distances if d is not None]
    srpe = [session_srpe_load(log.actual_duration_seconds, rpe, log.status_normalized)
            for log in logs if (rpe := effective_log_rpe(log)) is not None and 0 <= rpe <= 10
            and log.actual_duration_seconds is not None and log.actual_duration_seconds >= 0]
    coverage = classification_coverage(logs)
    types = {}
    for log in logs:
        kind = actual_training_type(log)
        if kind not in {None, 'unknown'}:
            types[kind] = types.get(kind, 0)+1
    complete_count = sum(types.values())
    limited = ['QUERY_CAP_REACHED_TOTALS_SUPPRESSED'] if truncated else []
    latest = sync_status(db, uid, 'activities', include_stored_when_disabled=True)
    native = {source: read_native_activity_load(db, uid, start, end, source=source, limit=20).model_dump(mode='json')
              for source in ('garmin_epoc', 'coros_native')}
    dimensions = {
        'fitness': fitness(db, uid),
        'volume_load': dimension('AVAILABLE' if logs and len(measured) == len(durations) == len(logs) and not truncated
                                 else 'PARTIAL' if logs else 'UNKNOWN', 'COMPLETED_LOG_TOTALS_V1', 'WORKOUT_LOG',
            {'distance_km': round(sum(measured), 3) if measured and not truncated else None,
             'duration_seconds': sum(durations) if durations and not truncated else None,
             'distance_samples': len(measured), 'duration_samples': len(durations),
             'completed_sessions': None if truncated else len(logs)},
            ['ACTUAL_DATE_PREFERRED', *limited], len(measured), None if truncated else len(logs)),
        'intensity_load': dimension('PARTIAL' if complete_count or srpe or native['garmin_epoc']['items'] else 'UNKNOWN',
            'ACTUAL_CLASSIFICATION_AND_RECORDED_SRPE_V1', 'WORKOUT_LOG_AND_DEVICE_ACTIVITY', {
            'actual_type_counts': types if not truncated else None,
            'recorded_session_rpe_au': round(sum(srpe), 2) if srpe and not truncated else None,
            'rpe_samples': len(srpe), 'classification_coverage': coverage if not truncated else None,
            'native_load_by_source': native},
            ['RECORDED_RPE_ONLY', 'NO_PLAN_TYPE_SUBSTITUTION', 'NO_VENDOR_LOAD_MIXING',
             'DEVICE_SCORES_ARE_PER_ACTIVITY_NOT_ACUTE_OR_CHRONIC_LOAD', *limited],
            complete_count, None if truncated else len(logs)),
        'recovery': _recovery(db, uid, end, dimension, recovery_authorized),
        'training_response': dimension('UNKNOWN', 'EXPLICIT_COMPARISON_REQUIRED_V1', 'NONE', {},
                                       ['USE_COMPARE_ACTIVITIES_WITH_COMPARABLE_ACTUAL_WORKOUT_REFS']),
        'readiness': dimension('UNKNOWN', 'NO_CLEARANCE_V1', 'NONE', {},
                               ['VOLUME_RISK_IS_NOT_RECOVERY_CLEARANCE']),
        'data_confidence': dimension('PARTIAL' if logs else 'UNKNOWN', 'RECORD_COVERAGE_V1', 'WORKOUT_LOG',
            {'classification': coverage if not truncated else None},
            ['DOES_NOT_PROVE_ALL_DEVICE_ACTIVITIES_WERE_IMPORTED', *limited], complete_count, None if truncated else len(logs)),
        'data_freshness': Dimension(status='AVAILABLE' if latest.last_success_at else 'UNKNOWN', source='GARMIN_SYNC_STATE',
            start_date=None, end_date=None, method='LATEST_STORED_ACTIVITY_SYNC_V1', samples=None, eligible=None,
            facts={'freshness': latest.data_freshness,
                   'last_success_at_utc': latest.last_success_at.isoformat()+'Z' if latest.last_success_at else None},
            limitations=['CURRENT_SYNC_WATERMARK_NOT_HISTORICAL_COMPLETENESS', 'READ_DOES_NOT_SYNC']),
    }
    return RunnerIntelligence(as_of=end, dimensions=dimensions)
