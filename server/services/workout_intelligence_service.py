"""Typed projections over shared deterministic workout calculations."""
from server.common.exceptions import NotFoundError
from server.domain.workout_intelligence import analyze_workout, compare_recorded_sessions
from server.schemas.workout_intelligence import ActivityComparison, WorkoutEvaluation


def evaluate_detail(detail: dict) -> WorkoutEvaluation:
    value = analyze_workout(detail)
    if not value:
        raise NotFoundError('Workout evidence was not found.', error_code='RESOURCE_NOT_FOUND')
    classification = detail.get('activity_classification') or {}
    record = detail.get('record') or {}
    return WorkoutEvaluation.model_validate({**value,
        'plan_record_status': record.get('planned_or_unplanned', 'UNKNOWN'),
        'actual_structure_type': classification.get('primary_type', 'UNKNOWN'),
        'structure_evidence': classification.get('evidence_source'),
    })


def compare_logs(target: dict, candidates: list[dict]) -> ActivityComparison:
    return ActivityComparison.model_validate(compare_recorded_sessions(target, candidates))
