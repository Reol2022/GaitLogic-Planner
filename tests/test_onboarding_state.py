"""Unit and API tests for unified server-side onboarding & lifecycle state."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from planner_core.database.base import Base
from planner_core.database.models import (
    AIPlanDraft,
    AIPlanJob,
    ExternalAccountConnection,
    PaceProfile,
    TrainingCycle,
    UsageEvent,
    UserAccount,
    WorkoutLog,
)
from planner_core.enums import (
    AIPlanDraftStatus,
    AIPlanJobStatus,
    RaceDistance,
    TrainingCycleStatus,
    UsageEventName,
    WorkoutStatusNormalized,
)
from server.api.deps import get_current_user, get_db
from server.main import create_app
from server.services import onboarding_service
from server.services.weekly_review_stats_service import local_today


from planner_core.config import get_settings


def _isolated_mysql_url():
    import os
    raw = os.getenv("GAITLOGIC_ONBOARDING_TEST_DATABASE_URL") or get_settings().database_url
    url = make_url(raw)
    if url.get_backend_name() != "mysql" or url.host not in {"127.0.0.1", "localhost"}:
        pytest.skip("Explicit isolated loopback MySQL 8 required")
    return url


@pytest.fixture(scope="module")
def mysql_engine():
    url = _isolated_mysql_url()
    schema = "gaitlogic_test_onboard_" + uuid4().hex[:10]
    admin = create_engine(url.set(database="mysql"))
    try:
        with admin.begin() as conn:
            conn.execute(text(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"))
    except Exception:
        admin.dispose()
        pytest.skip("Loopback MySQL server unavailable for isolated test schema")
    engine = create_engine(url.set(database=schema), pool_pre_ping=True)
    try:
        Base.metadata.create_all(engine)
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f"DROP DATABASE `{schema}`"))
        admin.dispose()


@pytest.fixture
def db_session(mysql_engine):
    with Session(mysql_engine, expire_on_commit=False) as session:
        yield session
        session.rollback()


def _create_user(db: Session, username: str) -> UserAccount:
    user = UserAccount(username=username, password_hash="not-a-real-hash", role="user", status="active")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _create_job(db: Session, user_id: int, status: AIPlanJobStatus = AIPlanJobStatus.success) -> AIPlanJob:
    job = AIPlanJob(
        user_id=user_id,
        status=status,
        model_name="synthetic-model",
        prompt_hash="h" * 64,
        input_json={},
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def test_brand_new_user_is_not_initialized(db_session: Session):
    user = _create_user(db_session, "new_runner_1")
    status = onboarding_service.get_onboarding_status(db_session, user.id)
    assert status.should_show_welcome is True
    assert status.lifecycle_stage == "not_initialized"
    assert status.recommended_next_action == "start_onboarding"
    assert status.has_training_records is False
    assert status.has_connected_device is False
    assert status.onboarding_skipped is False


def test_initialized_without_records_or_plan(db_session: Session):
    user = _create_user(db_session, "init_runner_1")
    db_session.add(
        PaceProfile(
            user_id=user.id,
            name="默认档案",
            race_distance=RaceDistance.m5000,
            race_result_seconds=1500,
            vdot=Decimal("40.0"),
        )
    )
    db_session.commit()
    status = onboarding_service.get_onboarding_status(db_session, user.id)
    assert status.should_show_welcome is True
    assert status.lifecycle_stage == "no_records_no_plan"
    assert status.recommended_next_action == "start_onboarding"


def test_has_records_without_plan_shows_real_summary(db_session: Session):
    user = _create_user(db_session, "records_runner_1")
    today = local_today()
    for offset in range(3):
        db_session.add(
            WorkoutLog(
                user_id=user.id,
                activity_date=today - timedelta(days=offset),
                status_normalized=WorkoutStatusNormalized.completed_normal,
                actual_distance_km=Decimal("8.5"),
                is_unplanned=True,
            )
        )
    db_session.commit()
    status = onboarding_service.get_onboarding_status(db_session, user.id)
    assert status.should_show_welcome is False
    assert status.lifecycle_stage == "has_records_no_plan"
    assert status.has_training_records is True
    assert status.recent_record_count_28d == 3
    assert status.recent_distance_km_28d == 25.5
    assert status.recommended_next_action == "create_plan_from_records"


def test_missing_distance_stays_none_not_zero(db_session: Session):
    user = _create_user(db_session, "no_dist_runner")
    today = local_today()
    db_session.add(
        WorkoutLog(
            user_id=user.id,
            activity_date=today,
            status_normalized=WorkoutStatusNormalized.completed_normal,
            actual_distance_km=None,
            is_unplanned=True,
        )
    )
    db_session.commit()
    status = onboarding_service.get_onboarding_status(db_session, user.id)
    assert status.has_training_records is True
    assert status.recent_record_count_28d == 1
    assert status.recent_distance_km_28d is None


def test_pending_draft_stage(db_session: Session):
    user = _create_user(db_session, "draft_runner")
    job = _create_job(db_session, user.id)
    draft = AIPlanDraft(
        user_id=user.id,
        job_id=job.id,
        title="合成半马草稿",
        status=AIPlanDraftStatus.draft,
    )
    db_session.add(draft)
    db_session.commit()
    status = onboarding_service.get_onboarding_status(db_session, user.id)
    assert status.should_show_welcome is False
    assert status.lifecycle_stage == "pending_draft"
    assert status.has_pending_draft is True
    assert status.pending_draft_id == draft.id
    assert status.pending_draft_title == "合成半马草稿"
    assert status.recommended_next_action == "review_draft"


def test_active_cycle_overrides_legacy_and_pending_draft(db_session: Session):
    user = _create_user(db_session, "active_runner")
    today = local_today()
    cycle = TrainingCycle(
        user_id=user.id,
        name="秋季半马",
        status=TrainingCycleStatus.active,
        active_user_id=user.id,
        start_date=today - timedelta(days=7),
        end_date=today + timedelta(days=49),
        actual_start_date=today - timedelta(days=7),
    )
    db_session.add(cycle)
    db_session.commit()
    status = onboarding_service.get_onboarding_status(db_session, user.id)
    assert status.should_show_welcome is False
    assert status.lifecycle_stage == "active_cycle"
    assert status.has_active_cycle is True
    assert status.active_cycle_id == cycle.id
    assert status.active_cycle_name == "秋季半马"
    assert status.recommended_next_action == "view_today_plan"


def test_completed_cycle_stage(db_session: Session):
    user = _create_user(db_session, "done_runner")
    today = local_today()
    cycle = TrainingCycle(
        user_id=user.id,
        name="春季十公里",
        status=TrainingCycleStatus.completed,
        start_date=today - timedelta(days=70),
        end_date=today - timedelta(days=10),
        actual_end_date=today - timedelta(days=10),
        completed_at=datetime.utcnow(),
    )
    db_session.add(cycle)
    db_session.commit()
    status = onboarding_service.get_onboarding_status(db_session, user.id)
    assert status.should_show_welcome is False
    assert status.lifecycle_stage == "completed_cycle"
    assert status.has_completed_cycle is True
    assert status.latest_completed_cycle_id == cycle.id
    assert status.latest_completed_cycle_name == "春季十公里"
    assert status.recommended_next_action == "start_next_cycle"


def test_skip_and_reopen_persist_server_side_and_isolate_users(db_session: Session):
    u1 = _create_user(db_session, "skip_u1")
    u2 = _create_user(db_session, "skip_u2")

    s1 = onboarding_service.skip_onboarding(db_session, u1.id)
    assert s1.lifecycle_stage == "skipped"
    assert s1.onboarding_skipped is True
    assert s1.should_show_welcome is False

    # Other user is unaffected.
    s2 = onboarding_service.get_onboarding_status(db_session, u2.id)
    assert s2.lifecycle_stage == "not_initialized"
    assert s2.onboarding_skipped is False
    assert s2.should_show_welcome is True

    # Reopen returns user 1 to welcome flow.
    s1_reopened = onboarding_service.reopen_onboarding(db_session, u1.id)
    assert s1_reopened.onboarding_skipped is False
    assert s1_reopened.should_show_welcome is True
    assert s1_reopened.lifecycle_stage == "no_records_no_plan"


def test_onboarding_api_routes_roundtrip(db_session: Session):
    user = _create_user(db_session, "api_onboard_user")
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app) as client:
        r0 = client.get("/api/onboarding/status")
        assert r0.status_code == 200
        assert r0.json()["should_show_welcome"] is True
        assert r0.json()["lifecycle_stage"] == "not_initialized"

        r1 = client.post("/api/onboarding/skip")
        assert r1.status_code == 200
        assert r1.json()["lifecycle_stage"] == "skipped"
        assert r1.json()["onboarding_skipped"] is True

        r2 = client.post("/api/onboarding/reopen")
        assert r2.status_code == 200
        assert r2.json()["should_show_welcome"] is True
        assert r2.json()["onboarding_skipped"] is False


def test_connected_device_detected_accurately(db_session: Session):
    user = _create_user(db_session, "garmin_runner")
    db_session.add(
        ExternalAccountConnection(
            user_id=user.id,
            provider="garmin",
            status="connected",
            region="cn",
        )
    )
    db_session.commit()
    status = onboarding_service.get_onboarding_status(db_session, user.id)
    assert status.has_connected_device is True
    assert status.lifecycle_stage == "no_records_no_plan"
