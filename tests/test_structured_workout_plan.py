import pytest
from pydantic import ValidationError
from sqlalchemy import JSON, Column, Integer, MetaData, Table, create_engine, select

from server.domain.structured_workout import WorkoutSpecification, preview
from planner_core.database.models import PlannedWorkout
from server.schemas.training_plan_write import SingleWorkoutProposalInput


def test_multiple_repeat_blocks_keep_explicit_final_recovery():
    workout = WorkoutSpecification.model_validate({
        "name": "Synthetic fartlek",
        "steps": [
            {"kind": "WARMUP", "end": {"kind": "DISTANCE", "meters": 3000}},
            {"kind": "REPEAT", "iterations": 4, "steps": [
                {"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 1600},
                 "target": {"kind": "PACE_RANGE", "fastest_seconds_per_km": 205, "slowest_seconds_per_km": 210}},
                {"kind": "RECOVERY", "end": {"kind": "DISTANCE", "meters": 400}},
            ]},
            {"kind": "COOLDOWN", "end": {"kind": "DISTANCE", "meters": 2000}},
        ],
    })
    assert preview(workout).distance_target_m == 13000
    assert len(workout.expanded_steps()) == 10
    assert workout.expanded_steps()[-2].kind == "RECOVERY"
    assert workout.content_hash() == WorkoutSpecification.model_validate_json(workout.model_dump_json()).content_hash()


def test_empty_and_inverted_pace_rejected():
    with pytest.raises(ValidationError):
        WorkoutSpecification.model_validate({"name": "Synthetic", "steps": []})
    with pytest.raises(ValidationError):
        WorkoutSpecification.model_validate({"name": "Synthetic", "steps": [{
            "kind": "RUN", "end": {"kind": "TIME", "seconds": 60},
            "target": {"kind": "PACE_RANGE", "fastest_seconds_per_km": 250, "slowest_seconds_per_km": 200},
        }]})


def test_structured_columns_are_nullable_for_legacy_workouts():
    assert PlannedWorkout.__table__.c.structured_workout.nullable
    assert PlannedWorkout.__table__.c.workout_schema_version.nullable


def test_synthetic_structured_workout_round_trip_and_legacy_null():
    engine = create_engine("sqlite://")
    metadata = MetaData()
    table = Table("synthetic_plans", metadata, Column("id", Integer, primary_key=True),
                  Column("structured_workout", JSON, nullable=True),
                  Column("workout_schema_version", Integer, nullable=True))
    metadata.create_all(engine)
    workout = WorkoutSpecification.model_validate({
        "name": "Synthetic double threshold",
        "steps": [{"kind": "REPEAT", "iterations": 3, "steps": [
            {"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 2000}},
            {"kind": "RECOVERY", "end": {"kind": "TIME", "seconds": 90}},
        ]}],
    })
    with engine.begin() as connection:
        connection.execute(table.insert(), [{"id": 1, "structured_workout": None, "workout_schema_version": None},
                                             {"id": 2, "structured_workout": workout.model_dump(mode="json"),
                                              "workout_schema_version": 1}])
        rows = connection.execute(select(table).order_by(table.c.id)).all()
        assert rows[0].structured_workout is None
        assert WorkoutSpecification.model_validate(rows[1].structured_workout) == workout
    engine.dispose()


def test_proposal_accepts_bounded_batch_and_rejects_identity_injection_and_unversioned_update():
    operation = {"operation": "CREATE", "date": "2026-12-03", "session_index": 1,
                 "title": "Synthetic", "training_type": "easy"}
    data = {"operations": [operation], "client_request_id": "synthetic-0001"}
    assert SingleWorkoutProposalInput.model_validate(data).operations[0].session_index == 1
    assert len(SingleWorkoutProposalInput.model_validate({**data, "operations": [
        operation, {**operation, "session_index": 2},
    ]}).operations) == 2
    for invalid in (
        {**data, "user_id": 1},
        {**data, "operations": [operation] * 15},
        {**data, "operations": [{**operation, "operation": "UPDATE", "workout_id": 1}]},
        {**data, "operations": [{**operation, "session_index": 0}]},
    ):
        with pytest.raises(ValidationError):
            SingleWorkoutProposalInput.model_validate(invalid)
