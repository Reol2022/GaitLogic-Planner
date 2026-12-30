"""Phase 2.4.1 data consistency tests: timer vs moving pace, unplanned separation, cross-cycle calendar visibility, and count semantics."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from planner_core.database.models import (
    ExternalAccountConnection,
    ExternalActivity,
    PlannedWorkout,
    TrainingBlock,
    TrainingCycle,
    UserAccount,
    WorkoutLog,
    WorkoutLogExternalActivity,
)
from planner_core.enums import (
    PlannedWorkoutLifecycleStatus,
    TrainingCycleStatus,
    WorkoutMainTypeNormalized,
    WorkoutStatusNormalized,
)
from server.integrations.activity_provider.garmin import _activity_from_payload
from server.services.garmin_sync_service import _recalculate_log_from_linked_activities
from server.services.mobile_read_service import read_activities
from server.services.training_calendar_service import get_training_calendar
from server.services.weekly_review_stats_service import local_today


def _sqlite_session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    tables = [
        UserAccount.__table__,
        TrainingCycle.__table__,
        TrainingBlock.__table__,
        PlannedWorkout.__table__,
        WorkoutLog.__table__,
        ExternalAccountConnection.__table__,
        ExternalActivity.__table__,
        WorkoutLogExternalActivity.__table__,
    ]
    with engine.begin() as conn:
        for table in tables:
            ddl = str(CreateTable(table).compile(dialect=engine.dialect)).replace(
                " ON UPDATE CURRENT_TIMESTAMP", ""
            )
            conn.exec_driver_sql(ddl)
    return Session(engine)


def test_garmin_payload_maps_timer_and_moving_duration_distinctly() -> None:
    activity = _activity_from_payload({
        "activityId": 999001,
        "activityName": "轻松跑",
        "activityType": {"typeKey": "running"},
        "startTimeLocal": "2026-12-29 07:00:00",
        "distance": 10000.0,
        "duration": 3300.0,          # 55:00 timer duration (5:30/km)
        "movingDuration": 3180.0,    # 53:00 moving duration (5:18/km)
        "elapsedDuration": 3420.0,   # 57:00 elapsed duration
        "averageSpeed": 10000.0 / 3300.0,
    })
    assert activity.duration_seconds == 3300
    assert activity.timer_time_seconds == 3300
    assert activity.moving_time_seconds == 3180
    assert activity.elapsed_time_seconds == 3420


def test_recalculate_log_uses_canonical_timer_duration_and_pace() -> None:
    db = _sqlite_session()
    try:
        day = date(2026, 12, 29)
        user = UserAccount(id=1, username="pace_runner", password_hash="x", status="active")
        conn = ExternalAccountConnection(id=1, user_id=1, provider="garmin", status="connected")
        log = WorkoutLog(
            id=1,
            user_id=1,
            activity_date=day,
            source_type="garmin_sync",
            status_normalized=WorkoutStatusNormalized.completed_normal,
        )
        # Simulate a legacy row where timer_time_seconds mistakenly held movingDuration (3180)
        act = ExternalActivity(
            id=10,
            user_id=1,
            connection_id=1,
            provider="garmin",
            external_activity_id="ext-10",
            connector_version="v1",
            activity_date=day,
            start_time_local=datetime(2026, 12, 29, 7, 0),
            timezone="Asia/Shanghai",
            activity_name="晨跑",
            activity_type="running",
            distance_m=Decimal("10000"),
            duration_seconds=3300,
            timer_time_seconds=3180,
            moving_time_seconds=3180,
            elapsed_time_seconds=3420,
            average_pace_seconds_per_km=330,
            processing_status="matched",
            workout_log_id=1,
        )
        db.add_all([user, conn, log, act])
        db.flush()
        db.add(WorkoutLogExternalActivity(id=1, user_id=1, workout_log_id=1, external_activity_id=10, link_type="matched"))
        db.commit()

        _recalculate_log_from_linked_activities(db, log)
        db.commit()

        assert log.actual_duration_seconds == 3300
        assert log.moving_time_seconds == 3180
        assert log.elapsed_time_seconds == 3420
        assert log.avg_pace_seconds_per_km == 330
    finally:
        db.close()


def test_calendar_matches_activity_pace_and_separates_unplanned_and_cross_cycle_runs() -> None:
    db = _sqlite_session()
    try:
        dec29 = date(2026, 12, 29)
        dec28 = date(2026, 12, 28)
        user = UserAccount(id=1, username="cal_consistency", password_hash="x", status="active")
        conn = ExternalAccountConnection(id=1, user_id=1, provider="garmin", status="connected")
        cycle_a = TrainingCycle(
            id=1, user_id=1, name="周期 A", status=TrainingCycleStatus.active,
            start_date=date(2026, 12, 1), end_date=date(2026, 12, 31),
        )
        cycle_b = TrainingCycle(
            id=2, user_id=1, name="周期 B", status=TrainingCycleStatus.completed,
            start_date=date(2026, 11, 1), end_date=date(2026, 12, 31),
        )
        block_a = TrainingBlock(
            id=1, cycle_id=1, user_id=1, block_name="W1", block_type="week",
            week_index=1, sort_order=1, start_date=date(2026, 12, 28), end_date=date(2026, 12, 31),
        )
        block_b = TrainingBlock(
            id=2, cycle_id=2, user_id=1, block_name="WB", block_type="week",
            week_index=1, sort_order=1, start_date=date(2026, 12, 28), end_date=date(2026, 12, 31),
        )
        plan_b = PlannedWorkout(
            id=20, cycle_id=2, block_id=2, user_id=1, workout_date=dec28, weekday="周一",
            session_index=1, sort_order=1, planned_content="周期B轻松跑",
            main_type_normalized=WorkoutMainTypeNormalized.easy,
            lifecycle_status=PlannedWorkoutLifecycleStatus.planned,
        )
        db.add_all([user, conn, cycle_a, cycle_b, block_a, block_b, plan_b])
        db.flush()

        # Legacy log on dec29 whose stored avg_pace was moving-time pace (318), linked to Garmin activity with timer pace (330)
        log_29 = WorkoutLog(
            id=101, user_id=1, cycle_id=None, activity_date=dec29,
            title="计划外晨跑", source_type="garmin_sync", is_unplanned=True,
            status_normalized=WorkoutStatusNormalized.completed_normal,
            actual_distance_km=Decimal("10.00"), actual_duration_seconds=3180,
            moving_time_seconds=3180, avg_pace_seconds_per_km=318,
        )
        # Cross-cycle completed log on dec28 belonging to cycle_b
        log_28 = WorkoutLog(
            id=102, user_id=1, cycle_id=2, planned_workout_id=20, activity_date=dec28,
            title="周期B跑", source_type="manual",
            status_normalized=WorkoutStatusNormalized.completed_normal,
            actual_distance_km=Decimal("6.00"), actual_duration_seconds=1980,
            avg_pace_seconds_per_km=330,
        )
        act_29 = ExternalActivity(
            id=501, user_id=1, connection_id=1, provider="garmin", external_activity_id="g501",
            connector_version="v1", activity_date=dec29, start_time_local=datetime(2026, 12, 29, 7, 0),
            timezone="Asia/Shanghai", activity_name="晨间有氧跑", activity_type="running",
            distance_m=Decimal("10000"), duration_seconds=3300, timer_time_seconds=3180,
            moving_time_seconds=3180, elapsed_time_seconds=3420,
            average_pace_seconds_per_km=330, processing_status="matched", workout_log_id=101,
        )
        db.add_all([log_29, log_28, act_29])
        db.flush()
        db.add(WorkoutLogExternalActivity(id=1, user_id=1, workout_log_id=101, external_activity_id=501, link_type="matched"))
        db.commit()

        cal = get_training_calendar(db, 1, cycle_id=1, month="2026-12")
        by_date = {d.date: d for d in cal.days}

        # Unplanned activity MUST NOT pollute planned_content
        d29 = by_date[dec29]
        assert d29.day_state == "unplanned_activity"
        assert d29.has_plan is False
        assert d29.planned_content is None
        assert d29.activity_summary == "计划外晨跑"
        # Pace MUST match ExternalActivity's canonical timer pace (330), NOT legacy moving pace (318)
        assert d29.avg_pace_seconds_per_km == 330
        assert d29.total_duration_seconds == 3300
        assert d29.moving_time_seconds == 3180
        assert d29.pace_basis == "timer"

        # Cross-cycle run on dec28 MUST remain visible even when filtering cycle_id=1
        d28 = by_date[dec28]
        assert d28.actual_distance_km == Decimal("6.00")
        assert d28.actual_activity_count == 1
        assert d28.planned_content is None

        # Summary distinguishes training_days, total_activities, planned_days
        assert cal.summary.training_days == 2
        assert cal.summary.total_activities == 2
        assert cal.summary.planned_days == 0
        assert cal.summary.planned_completed_days == 0
    finally:
        db.close()


def test_mobile_activities_summary_distinguishes_days_logs_and_activities() -> None:
    db = _sqlite_session()
    try:
        today = local_today()
        user = UserAccount(id=1, username="counts_runner", password_hash="x", status="active")
        conn = ExternalAccountConnection(id=1, user_id=1, provider="garmin", status="connected")
        cycle = TrainingCycle(id=1, user_id=1, name="C", status=TrainingCycleStatus.active, start_date=today - timedelta(days=20), end_date=today + timedelta(days=20))
        block1 = TrainingBlock(
            id=1, cycle_id=1, user_id=1, block_name="W1", block_type="week",
            week_index=1, sort_order=1, start_date=today - timedelta(days=7), end_date=today,
        )
        plan1 = PlannedWorkout(id=1, cycle_id=1, block_id=1, user_id=1, workout_date=today - timedelta(days=1), weekday="周一", session_index=1, sort_order=1, planned_content="主课", main_type_normalized=WorkoutMainTypeNormalized.easy, lifecycle_status=PlannedWorkoutLifecycleStatus.planned)
        db.add_all([user, conn, cycle, block1, plan1])
        db.flush()

        # 4 completed logs across 4 distinct days, one log linked to 2 device runs => 5 independent activities!
        logs = [
            WorkoutLog(id=1, user_id=1, planned_workout_id=1, activity_date=today - timedelta(days=1), status_normalized=WorkoutStatusNormalized.completed_normal, actual_distance_km=Decimal("10.00"), source_type="garmin_sync"),
            WorkoutLog(id=2, user_id=1, activity_date=today - timedelta(days=2), status_normalized=WorkoutStatusNormalized.completed_normal, actual_distance_km=Decimal("5.00"), source_type="manual", is_unplanned=True),
            WorkoutLog(id=3, user_id=1, activity_date=today - timedelta(days=3), status_normalized=WorkoutStatusNormalized.completed_normal, actual_distance_km=Decimal("6.00"), source_type="manual", is_unplanned=True),
            WorkoutLog(id=4, user_id=1, activity_date=today - timedelta(days=4), status_normalized=WorkoutStatusNormalized.completed_normal, actual_distance_km=Decimal("7.00"), source_type="manual", is_unplanned=True),
        ]
        acts = [
            ExternalActivity(id=1, user_id=1, connection_id=1, provider="garmin", external_activity_id="a1", connector_version="v1", activity_date=today - timedelta(days=1), start_time_local=datetime.combine(today - timedelta(days=1), datetime.min.time()) + timedelta(hours=7), timezone="Asia/Shanghai", activity_name="热身", activity_type="running", distance_m=Decimal("2000"), duration_seconds=660, average_pace_seconds_per_km=330, processing_status="matched", workout_log_id=1),
            ExternalActivity(id=2, user_id=1, connection_id=1, provider="garmin", external_activity_id="a2", connector_version="v1", activity_date=today - timedelta(days=1), start_time_local=datetime.combine(today - timedelta(days=1), datetime.min.time()) + timedelta(hours=7, minutes=15), timezone="Asia/Shanghai", activity_name="主课", activity_type="running", distance_m=Decimal("8000"), duration_seconds=2400, average_pace_seconds_per_km=300, processing_status="matched", workout_log_id=1),
        ]
        db.add_all(logs + acts)
        db.flush()
        db.add_all([
            WorkoutLogExternalActivity(id=1, user_id=1, workout_log_id=1, external_activity_id=1, link_type="matched"),
            WorkoutLogExternalActivity(id=2, user_id=1, workout_log_id=1, external_activity_id=2, link_type="matched"),
        ])
        db.commit()

        res = read_activities(db, 1, days=7)
        assert res.summary.completed_workout_logs == 4
        assert res.summary.total_activities == 5
        assert res.summary.training_days == 4
        assert res.summary.planned_completed_sessions == 1
        assert res.summary.unplanned_sessions == 3
    finally:
        db.close()
