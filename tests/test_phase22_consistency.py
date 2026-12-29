"""Phase 2.2 cross-platform consistency tests: calendar states, multi-activity emission, and parity."""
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
from server.services.mobile_read_service import read_activities, read_training
from server.services.runner_state_service import build_runner_state_snapshot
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


def test_same_day_multiple_activities_emitted_individually_and_deduplicated() -> None:
    db = _sqlite_session()
    try:
        today = local_today()
        run_day = today - timedelta(days=1)
        user = UserAccount(id=1, username="multi_runner", password_hash="x", status="active")
        conn = ExternalAccountConnection(
            id=1,
            user_id=1,
            provider="garmin",
            status="connected",
        )
        db.add_all([user, conn])
        db.flush()

        # Single WorkoutLog linked to 3 independent device runs (warm-up, main, cooldown)
        log1 = WorkoutLog(
            id=10,
            user_id=1,
            activity_date=run_day,
            title="间歇日",
            workout_type="interval_speed",
            source_type="garmin",
            status_normalized=WorkoutStatusNormalized.completed_normal,
            actual_distance_km=Decimal("12.00"),
            actual_duration_seconds=3600,
        )
        # Separate manual evening recovery log on same day
        log2 = WorkoutLog(
            id=11,
            user_id=1,
            activity_date=run_day,
            title="晚间放松跑",
            workout_type="recovery",
            source_type="manual",
            status_normalized=WorkoutStatusNormalized.completed_normal,
            actual_distance_km=Decimal("4.00"),
            actual_duration_seconds=1500,
        )
        db.add_all([log1, log2])
        db.flush()

        acts = [
            ExternalActivity(
                id=101, user_id=1, connection_id=1, provider="garmin", external_activity_id="g101", connector_version="v1",
                activity_date=run_day, start_time_local=datetime.combine(run_day, datetime.min.time()) + timedelta(hours=7),
                timezone="Asia/Shanghai", activity_name="热身跑", activity_type="running",
                distance_m=Decimal("2000"), duration_seconds=660, average_pace_seconds_per_km=330,
                average_heart_rate_bpm=138, processing_status="matched", workout_log_id=10,
            ),
            ExternalActivity(
                id=102, user_id=1, connection_id=1, provider="garmin", external_activity_id="g102", connector_version="v1",
                activity_date=run_day, start_time_local=datetime.combine(run_day, datetime.min.time()) + timedelta(hours=7, minutes=15),
                timezone="Asia/Shanghai", activity_name="正式间歇", activity_type="running",
                distance_m=Decimal("8000"), duration_seconds=2220, average_pace_seconds_per_km=278,
                average_heart_rate_bpm=172, processing_status="matched", workout_log_id=10,
            ),
            ExternalActivity(
                id=103, user_id=1, connection_id=1, provider="garmin", external_activity_id="g103", connector_version="v1",
                activity_date=run_day, start_time_local=datetime.combine(run_day, datetime.min.time()) + timedelta(hours=8),
                timezone="Asia/Shanghai", activity_name="冷身跑", activity_type="running",
                distance_m=Decimal("2000"), duration_seconds=720, average_pace_seconds_per_km=360,
                average_heart_rate_bpm=132, processing_status="matched", workout_log_id=10,
            ),
            # Unlinked external activity on the same evening (must NOT be hidden!)
            ExternalActivity(
                id=104, user_id=1, connection_id=1, provider="garmin", external_activity_id="g104", connector_version="v1",
                activity_date=run_day, start_time_local=datetime.combine(run_day, datetime.min.time()) + timedelta(hours=19),
                timezone="Asia/Shanghai", activity_name="晚间加跑", activity_type="running",
                distance_m=Decimal("3000"), duration_seconds=1050, average_pace_seconds_per_km=350,
                average_heart_rate_bpm=140, processing_status="needs_review",
            ),
        ]
        db.add_all(acts)
        db.flush()
        for idx, aid in enumerate((101, 102, 103), start=1):
            db.add(WorkoutLogExternalActivity(id=idx, user_id=1, workout_log_id=10, external_activity_id=aid, link_type="matched"))
        db.commit()

        result = read_activities(db, 1, days=7)
        # 3 linked runs + 1 manual log + 1 unlinked external activity = 5 independent rows, NO duplicates!
        assert result.summary.total_activities == 5
        assert result.summary.completed_workout_logs == 2
        assert result.summary.total_distance_km == pytest.approx(19.0, abs=0.01)

        # Timed activities ordered chronologically: warm-up -> main -> cooldown -> evening run, untimed manual after
        timed = [item.title for item in result.items if item.start_time_local]
        assert timed == ["热身跑", "正式间歇", "冷身跑", "晚间加跑"]
        unlinked = [item for item in result.items if item.activity_ref == "external_activity:104"]
        assert len(unlinked) == 1 and unlinked[0].association_status == "needs_review"

        # Parity: read_training reports 2 completed WorkoutLogs
        training = read_training(db, 1, days=7)
        assert training.summary.total_sessions == result.summary.completed_workout_logs == 2
    finally:
        db.close()


def test_calendar_distinguishes_no_plan_unplanned_and_confirmed_rest() -> None:
    db = _sqlite_session()
    try:
        user = UserAccount(id=1, username="cal_runner", password_hash="x", status="active")
        conn = ExternalAccountConnection(
            id=1, user_id=1, provider="garmin", status="connected"
        )
        db.add_all([user, conn])
        db.flush()

        # NO active cycle! Still has an unplanned manual log and an unlinked Garmin run.
        unplanned_day = date(2026, 12, 10)
        unlinked_day = date(2026, 12, 11)
        empty_day = date(2026, 12, 12)
        db.add(WorkoutLog(
            id=20, user_id=1, activity_date=unplanned_day, title="随意轻松跑",
            source_type="manual", status_normalized=WorkoutStatusNormalized.completed_normal,
            actual_distance_km=Decimal("6.50"),
        ))
        db.add(ExternalActivity(
            id=201, user_id=1, connection_id=1, provider="garmin", external_activity_id="g201", connector_version="v1",
            activity_date=unlinked_day, start_time_local=datetime(2026, 12, 11, 7, 30),
            timezone="Asia/Shanghai", activity_name="晨跑", activity_type="running",
            distance_m=Decimal("5200"), duration_seconds=1650, processing_status="unplanned",
        ))
        db.commit()

        cal_no_cycle = get_training_calendar(db, 1, month="2026-12")
        by_date = {d.date: d for d in cal_no_cycle.days}
        assert by_date[unplanned_day].day_state == "unplanned_activity"
        assert by_date[unplanned_day].actual_distance_km == Decimal("6.50")
        assert by_date[unplanned_day].has_confirmed_rest is False

        assert by_date[unlinked_day].day_state == "unplanned_activity"
        assert by_date[unlinked_day].actual_distance_km == Decimal("5.20")
        assert by_date[unlinked_day].has_garmin_activity is True
        assert by_date[unlinked_day].actual_activity_count == 1

        assert by_date[empty_day].day_state == "no_plan_no_record"
        assert by_date[empty_day].has_confirmed_rest is False
        assert by_date[empty_day].status_normalized == WorkoutStatusNormalized.rest  # backward compat

        # Now add a cycle with an explicit confirmed REST workout on 2026-12-13
        cycle = TrainingCycle(
            id=1, user_id=1, name="冬季基础", status=TrainingCycleStatus.active,
            start_date=date(2026, 12, 1), end_date=date(2026, 12, 31),
        )
        block = TrainingBlock(
            id=1, cycle_id=1, user_id=1, block_name="第2周", block_type="week",
            week_index=2, sort_order=1, start_date=date(2026, 12, 8), end_date=date(2026, 12, 14),
        )
        rest_plan = PlannedWorkout(
            id=1, cycle_id=1, block_id=1, user_id=1, workout_date=date(2026, 12, 13),
            weekday="周日", session_index=1, sort_order=1, planned_content="主动休息日",
            main_type_normalized=WorkoutMainTypeNormalized.rest,
            lifecycle_status=PlannedWorkoutLifecycleStatus.planned,
        )
        db.add_all([cycle, block, rest_plan])
        db.commit()

        cal_with_cycle = get_training_calendar(db, 1, cycle_id=1, month="2026-12")
        by_date2 = {d.date: d for d in cal_with_cycle.days}
        assert by_date2[date(2026, 12, 13)].day_state == "confirmed_rest"
        assert by_date2[date(2026, 12, 13)].has_confirmed_rest is True
        assert by_date2[date(2026, 12, 12)].day_state == "no_plan_no_record"
        assert by_date2[date(2026, 12, 12)].has_confirmed_rest is False
    finally:
        db.close()


def test_runner_state_completed_sessions_parity_and_missing_distance() -> None:
    db = _sqlite_session()
    try:
        today = local_today()
        user = UserAccount(id=1, username="parity_runner", password_hash="x", status="active")
        db.add(user)
        db.flush()

        # 4 completed logs (1 with missing distance = None, NOT 0) + 1 missed non-completed log in 7d window
        for i in range(4):
            db.add(WorkoutLog(
                id=30 + i, user_id=1, activity_date=today - timedelta(days=i),
                title=f"跑 {i}", source_type="manual",
                status_normalized=WorkoutStatusNormalized.completed_normal,
                actual_distance_km=None if i == 0 else Decimal("5.00"),
            ))
        db.add(WorkoutLog(
            id=39, user_id=1, activity_date=today - timedelta(days=4),
            title="未跑", source_type="manual",
            status_normalized=WorkoutStatusNormalized.missed,
        ))
        db.commit()

        rows = [(l, None) for l in db.query(WorkoutLog).all()]
        snap = build_runner_state_snapshot(
            runner_id=1, cycle=None, log_rows=rows, planned_workouts=[],
            generated_at=datetime.now(), timezone_name="Asia/Shanghai",
            calculation_window_end=today,
        )
        # Explain 4 vs 5 discrepancy: sessions_7d includes missed/non-completed (5), completed_sessions_7d is 4
        assert snap.recent_training.completed_sessions_7d == 4
        assert snap.recent_training.sessions_7d == 5
        assert snap.recent_training.distance_7d_km == pytest.approx(15.0, abs=0.01)

        mobile_training = read_training(db, 1, days=7)
        assert mobile_training.summary.total_sessions == snap.recent_training.completed_sessions_7d == 4
        # Missing distance item stays None, never coerced to 0
        missing_item = [item for item in mobile_training.items if item.date == today]
        assert len(missing_item) == 1 and missing_item[0].distance_km is None
    finally:
        db.close()
