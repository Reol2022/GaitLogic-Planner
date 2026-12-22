"""Tests for AI plan async jobs, regular_training goal, anti-duplicate, failure recovery, and isolation."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from planner_core.config import get_settings

from planner_core.database.base import Base
from planner_core.database.models import AIPlanDraft, AIPlanJob, AIPlanQuota, TrainingCycle, UserAccount
from planner_core.enums import AIPlanDraftStatus, AIPlanJobStatus, TrainingCycleStatus
from server.api.deps import get_current_user, get_db
from server.common.exceptions import ConflictError
from server.main import create_app
from server.schemas.ai_plan import AIPlanGenerateRequest
from server.services import ai_plan_service as service
from server.services.weekly_review_stats_service import local_today


def _sample_output(*, start: date, target_distance: str | None = "half_marathon", weeks: int = 1):
    end = start + timedelta(days=weeks * 7 - 1)
    week_list = []
    for w in range(weeks):
        w_start = start + timedelta(days=w * 7)
        workouts = [
            {
                "date": (w_start + timedelta(days=0)).isoformat(),
                "weekday": "周一",
                "planned_content": "轻松跑 5 km",
                "focus_note": "目的：建立有氧基础；注意：保持对话配速；降级：改快走 30 分钟",
                "planned_distance_km": 5,
                "main_type": "E",
                "target_pace_text": "6:00-6:30/km",
            },
            {
                "date": (w_start + timedelta(days=1)).isoformat(),
                "weekday": "周二",
                "planned_content": "休息",
                "focus_note": "完全休息恢复",
                "planned_distance_km": 0,
                "main_type": "Rest",
                "target_pace_text": "",
            },
        ]
        week_list.append(
            {
                "block_name": f"Week {w + 1}",
                "phase_name": "基础期",
                "focus": "循序渐进",
                "planned_distance_km": 5,
                "workouts": workouts,
            }
        )
    return {
        "title": "合成训练计划" + ("（规律跑）" if target_distance is None else ""),
        "goal": "健康规律跑" if target_distance is None else "半马完赛",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "target_race_date": None,
        "target_result": None,
        "target_distance": target_distance,
        "summary": "合成测试计划",
        "risk_notes": ["AI 建议仅供参考，不替代专业教练或医疗评估。"],
        "weeks": week_list,
    }


@pytest.fixture(scope="module")
def mysql_engine():
    import os
    raw = os.getenv("GAITLOGIC_AI_PLAN_TEST_DATABASE_URL") or get_settings().database_url
    url = make_url(raw)
    if url.get_backend_name() != "mysql" or url.host not in {"127.0.0.1", "localhost"}:
        pytest.skip("Explicit isolated loopback MySQL 8 required")
    schema = "gaitlogic_test_ai_jobs_" + uuid4().hex[:10]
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


@pytest.fixture
def runtime_mock(monkeypatch):
    runtime = SimpleNamespace(
        ai_api_key="PLACEHOLDER_TEST_KEY",
        ai_model="synthetic-model",
        ai_base_url="https://example.invalid",
        ai_timeout_seconds=120,
        ai_plan_daily_limit=5,
        ai_plan_cooldown_seconds=0,
        temperature=0.2,
        top_p=0.9,
        max_tokens_per_week=1600,
        max_tokens_cap=24000,
    )
    monkeypatch.setattr(service, "get_effective_ai_settings", lambda db: runtime)
    return runtime


def _create_user(db: Session, username: str) -> UserAccount:
    user = UserAccount(username=username, password_hash="not-a-login", role="user", status="active")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _make_payload(start: date, **overrides) -> AIPlanGenerateRequest:
    base = dict(
        runner_level="beginner",
        current_weekly_mileage_km=20,
        recent_4w_avg_mileage_km=18,
        available_training_days_per_week=3,
        training_goal_type="race",
        target_distance="half_marathon",
        plan_start_date=start,
        plan_weeks=1,
        require_structured_prescription=False,
    )
    base.update(overrides)
    return AIPlanGenerateRequest(**base)


def test_regular_training_goal_allows_null_target_distance():
    start = local_today()
    req = _make_payload(start, training_goal_type="regular_training", target_distance=None, goal_description="每周健康跑 3 次")
    assert req.target_distance is None
    with pytest.raises(ValueError, match="备赛目标请选择目标距离"):
        _make_payload(start, training_goal_type="race", target_distance=None)


def test_async_job_submit_execute_cache_and_isolation(db_session: Session, runtime_mock, monkeypatch):
    u1 = _create_user(db_session, "job_u1")
    u2 = _create_user(db_session, "job_u2")
    start = local_today()
    calls = []

    def fake_call(*args, **kwargs):
        calls.append(1)
        return service.DeepSeekResult(
            content=json.dumps(_sample_output(start=start, target_distance=None, weeks=1)),
            input_tokens=50,
            output_tokens=100,
            total_tokens=150,
        )

    def sync_runner(job_id, user_id, payload_dict):
        service.execute_ai_plan_job(db_session, job_id, user_id, payload_dict)

    monkeypatch.setattr(service, "call_deepseek", fake_call)
    monkeypatch.setattr(service, "background_runner", sync_runner)

    payload = _make_payload(start, training_goal_type="regular_training", target_distance=None)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: u1

    with TestClient(app) as client:
        resp = client.post("/api/ai-plan/jobs", json=payload.model_dump(mode="json"))
        assert resp.status_code == 202
        job_id = resp.json()["job_id"]
        assert len(calls) == 1

        polled = client.get(f"/api/ai-plan/jobs/{job_id}")
        assert polled.status_code == 200
        assert polled.json()["status"] == "success"
        draft_id = polled.json()["draft_id"]
        assert draft_id is not None

        latest = client.get("/api/ai-plan/jobs/latest")
        assert latest.status_code == 200
        assert latest.json()["job_id"] == job_id

        # Cache hit within 24h returns 200 and does not invoke provider again.
        cached = client.post("/api/ai-plan/jobs", json=payload.model_dump(mode="json"))
        assert cached.status_code == 200
        assert cached.json()["cached"] is True
        assert cached.json()["draft_id"] == draft_id
        assert len(calls) == 1

        # Cross-user isolation: user 2 gets 404 for user 1's job.
        app.dependency_overrides[get_current_user] = lambda: u2
        other = client.get(f"/api/ai-plan/jobs/{job_id}")
        assert other.status_code == 404


def test_async_job_duplicate_guard_and_idempotency(db_session: Session, runtime_mock, monkeypatch):
    user = _create_user(db_session, "dup_u1")
    start = local_today()
    deferred = []
    monkeypatch.setattr(service, "background_runner", lambda j, u, p: deferred.append((j, u, p)))

    p1 = _make_payload(start, current_weekly_mileage_km=20)
    p2 = _make_payload(start, current_weekly_mileage_km=35)

    j1, c1 = service.submit_ai_plan_job(db_session, user.id, p1)
    assert not c1 and j1.status == AIPlanJobStatus.pending
    # Same prompt returns existing pending job idempotently.
    j1_again, c1_again = service.submit_ai_plan_job(db_session, user.id, p1)
    assert j1_again.job_id == j1.job_id and not c1_again and len(deferred) == 1

    # Different prompt while active raises 409 ConflictError.
    with pytest.raises(ConflictError):
        service.submit_ai_plan_job(db_session, user.id, p2)


def test_async_job_failure_and_timeout_do_not_charge_quota_and_allow_retry(db_session: Session, runtime_mock, monkeypatch):
    user = _create_user(db_session, "fail_u1")
    start = local_today()

    def timeout_call(*args, **kwargs):
        raise TimeoutError("Read timed out")

    monkeypatch.setattr(service, "call_deepseek", timeout_call)
    monkeypatch.setattr(service, "background_runner", lambda j, u, p: service.execute_ai_plan_job(db_session, j, u, p))

    payload = _make_payload(start)
    submitted, _ = service.submit_ai_plan_job(db_session, user.id, payload)
    result = service.get_ai_plan_job(db_session, submitted.job_id, user.id)
    assert result.status == AIPlanJobStatus.failed
    assert result.error_code == "AI_PLAN_TIMEOUT"
    assert db_session.scalar(select(AIPlanQuota.used_count).where(AIPlanQuota.user_id == user.id)) == 0
    assert db_session.scalar(select(func.count()).select_from(AIPlanDraft).where(AIPlanDraft.user_id == user.id)) == 0

    # Safe retry succeeds after provider recovers.
    monkeypatch.setattr(
        service,
        "call_deepseek",
        lambda *a, **k: service.DeepSeekResult(content=json.dumps(_sample_output(start=start))),
    )
    retried, _ = service.submit_ai_plan_job(db_session, user.id, payload)
    retried_status = service.get_ai_plan_job(db_session, retried.job_id, user.id)
    assert retried_status.status == AIPlanJobStatus.success
    assert retried_status.draft_id is not None
    assert db_session.scalar(select(AIPlanQuota.used_count).where(AIPlanQuota.user_id == user.id)) == 1


def test_stale_running_job_reconciles_to_failed_timeout(db_session: Session, runtime_mock):
    user = _create_user(db_session, "stale_u1")
    stale = AIPlanJob(
        user_id=user.id,
        status=AIPlanJobStatus.running,
        model_name="synthetic-model",
        prompt_hash="s" * 64,
        input_json={},
        created_at=datetime.utcnow() - timedelta(minutes=30),
    )
    db_session.add(stale)
    db_session.commit()

    latest = service.get_latest_ai_plan_job(db_session, user.id)
    assert latest is not None
    assert latest.status == AIPlanJobStatus.failed
    assert latest.error_code == "AI_PLAN_TIMEOUT"


def test_weekly_total_float_rounding_tolerance():
    start = local_today()
    payload = _make_payload(start, require_structured_prescription=False)
    out = _sample_output(start=start)
    # Benign 0.01 rounding difference must not reject valid plan.
    out["weeks"][0]["planned_distance_km"] = 5.05
    validated = service.validate_generated_plan(json.dumps(out), payload)
    assert validated["weeks"][0]["planned_distance_km"] == 5.0


def test_apply_draft_protects_existing_active_cycle(db_session: Session, runtime_mock, monkeypatch):
    user = _create_user(db_session, "protect_u1")
    start = local_today()
    active = TrainingCycle(
        user_id=user.id,
        name="现有正式周期",
        status=TrainingCycleStatus.active,
        active_user_id=user.id,
        start_date=start - timedelta(days=7),
        end_date=start + timedelta(days=28),
        actual_start_date=start - timedelta(days=7),
    )
    db_session.add(active)
    db_session.commit()

    monkeypatch.setattr(
        service,
        "call_deepseek",
        lambda *a, **k: service.DeepSeekResult(content=json.dumps(_sample_output(start=start))),
    )
    draft = service.generate_ai_plan(db_session, user.id, _make_payload(start))

    from server.common.exceptions import BadRequestError
    with pytest.raises(BadRequestError, match="已有启用周期"):
        service.apply_draft_to_training_plan(db_session, draft.id, user.id, activate=True, confirm_high=True)

    # Draft remains unapplied and existing cycle remains active.
    db_session.refresh(draft)
    db_session.refresh(active)
    assert draft.status == AIPlanDraftStatus.draft
    assert active.status == TrainingCycleStatus.active
