"""Tests for AI plan async jobs, regular_training goal, anti-duplicate, failure recovery, and isolation."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal
from threading import Barrier, Event
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from planner_core.config import get_settings

from planner_core.database.base import Base
from planner_core.database.models import AIPlanDraft, AIPlanJob, AIPlanQuota, TrainingCycle, UserAccount, WorkoutLog
from planner_core.enums import AIPlanDraftStatus, AIPlanJobStatus, TrainingCycleStatus, WorkoutStatusNormalized
from server.api.deps import get_current_user, get_db
from server.common.exceptions import ConflictError
from server.knowledge_retrieval.context_retriever import ContextAwareHybridRetriever
from server.knowledge_retrieval.enums import KnowledgeCategory
from server.main import create_app
from server.schemas.ai_plan import AIPlanGenerateRequest, PlanContextRead, WEEKDAYS
from server.schemas.runner_state import RiskFlagCode, RiskSeverity, RunnerStateRiskFlag, SuggestedActionType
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
                "target_pace_text": "",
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


@pytest.mark.parametrize("asynchronous", [False, True])
def test_plan_retrieval_uses_runner_state_risk_code_without_private_details(
    db_session: Session, runtime_mock, monkeypatch, asynchronous
):
    user = _create_user(db_session, f"risk_plan_{asynchronous}")
    start = local_today()
    private_marker = "synthetic-private-risk-description"
    flag = RunnerStateRiskFlag(
        code=RiskFlagCode.VOLUME_SPIKE,
        severity=RiskSeverity.WARNING,
        message=private_marker,
        suggested_action_type=SuggestedActionType.REDUCE_LOAD,
        triggered_rule="synthetic-rule",
    )
    context = PlanContextRead(
        as_of_date=start,
        timezone="Asia/Shanghai",
        runner_facts={"runner_state": {"risk_flags": [flag.model_dump(mode="json")]}},
    )
    requests = []
    retrieve = ContextAwareHybridRetriever.retrieve

    def record_retrieval(self, request, *, retrieval_context, include_cards):
        requests.append((request, retrieval_context))
        return retrieve(self, request, retrieval_context=retrieval_context, include_cards=include_cards)

    def fake_provider(system_prompt, user_prompt, *args):
        assert private_marker in user_prompt
        return service.DeepSeekResult(content=json.dumps(_sample_output(start=start)))

    monkeypatch.setattr(service, "build_plan_context", lambda *args: context)
    monkeypatch.setattr(service, "call_deepseek", fake_provider)
    monkeypatch.setattr(ContextAwareHybridRetriever, "retrieve", record_retrieval)
    payload = _make_payload(start)

    if asynchronous:
        monkeypatch.setattr(service, "background_runner", lambda *args: service.execute_ai_plan_job(db_session, *args))
        submitted, _ = service.submit_ai_plan_job(db_session, user.id, payload)
        job = db_session.get(AIPlanJob, submitted.job_id)
    else:
        draft = service.generate_ai_plan(db_session, user.id, payload)
        job = db_session.get(AIPlanJob, draft.job_id)

    assert job.status == AIPlanJobStatus.success
    assert len(requests) == 1
    request, retrieval_context = requests[0]
    assert retrieval_context.recovery_risk_flags == [RiskFlagCode.VOLUME_SPIKE.value]
    assert request.categories == [KnowledgeCategory.RECOVERY, KnowledgeCategory.INJURY_PREVENTION, KnowledgeCategory.LOAD_MANAGEMENT]
    assert private_marker not in request.model_dump_json()
    assert private_marker not in retrieval_context.model_dump_json()
    assert job.output_json["knowledge_references"]


@pytest.mark.parametrize(("asynchronous", "retrieval_status"), [(False, "UNAVAILABLE"), (True, "EMPTY"), (True, "USED")])
def test_plan_api_preserves_race_and_pace_choice_with_retrieval_status(
    db_session: Session, runtime_mock, monkeypatch, asynchronous, retrieval_status
):
    user = _create_user(db_session, f"plan_metadata_{retrieval_status}")
    start = local_today()
    race_name = "合成城市目标赛事"
    references = [{"document_id": "synthetic", "excerpt": "合成知识摘要"}] if retrieval_status == "USED" else []
    payload = _make_payload(
        start,
        target_race_name=race_name,
        include_pace_guidance=False,
        require_structured_prescription=True,
        daily_available_minutes={WEEKDAYS[start.weekday()]: 30},
    )
    candidate = _sample_output(start=start)
    candidate.update(target_race_name="模型自行命名", prescription_version="1.0", knowledge_retrieval_status="UNAVAILABLE")
    week = candidate["weeks"][0]
    week["planned_distance_km"] = None
    week["workouts"][0].update(
        planned_distance_km=None,
        planned_duration_minutes=30,
        target_pace_text="",
        structured_workout={
            "name": "合成定时轻松跑",
            "steps": [{"kind": "RUN", "end": {"kind": "TIME", "seconds": 1800}, "intensity_zone": "E"}],
        },
    )

    def retrieve(**kwargs):
        assert race_name not in repr(kwargs)
        return {"status": retrieval_status, "references": references}

    def provider(system_prompt, user_prompt, *args):
        assert race_name in user_prompt and '"include_pace_guidance": false' in user_prompt
        return service.DeepSeekResult(content=json.dumps(candidate))

    monkeypatch.setattr(service, "retrieve_ai_plan_knowledge", retrieve)
    monkeypatch.setattr(service, "call_deepseek", provider)
    monkeypatch.setattr(service, "background_runner", lambda *args: service.execute_ai_plan_job(db_session, *args))
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app) as client:
        payload_json = payload.model_dump(mode="json")
        context = client.post("/api/ai-plan/context/assess", json=payload_json)
        assert context.json()["hard_constraints"]["target_race_name"] == race_name
        assert context.json()["hard_constraints"]["include_pace_guidance"] is False
        response = client.post("/api/ai-plan/jobs" if asynchronous else "/api/ai-plan/generate", json=payload_json)
        assert response.status_code == (202 if asynchronous else 201)
        if asynchronous:
            status = client.get(f"/api/ai-plan/jobs/{response.json()['job_id']}").json()
            assert status["status"] == "success"
            draft_id = status["draft_id"]
        else:
            assert response.json()["target_race_name"] == race_name
            assert response.json()["knowledge_retrieval_status"] == retrieval_status
            draft_id = response.json()["draft_id"]
        detail = client.get(f"/api/ai-plan/drafts/{draft_id}").json()
        assert detail["target_race_name"] == race_name
        assert detail["knowledge_retrieval_status"] == retrieval_status
        assert detail["knowledge_references"] == references
        assert detail["workouts"][0]["planned_distance_km"] is None
        assert detail["workouts"][0]["target_pace_text"] == ""
        assert detail["workouts"][0]["structured_workout"]["steps"][0]["end"]["seconds"] == 1800
        assert detail["prescription_validation"]["weeks"][0]["planned_distance_km"] is None
        if retrieval_status == "EMPTY":
            stored = db_session.get(AIPlanJob, detail["job_id"])
            stored.output_json = {key: value for key, value in stored.output_json.items() if key != "knowledge_retrieval_status"}
            db_session.commit()
            assert client.get(f"/api/ai-plan/drafts/{draft_id}").json()["knowledge_retrieval_status"] is None
        cycle = service.apply_draft_to_training_plan(db_session, draft_id, user.id, confirm_high=True)
        assert cycle.target_race_name == race_name


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("case", ["all-rest", "unfounded-pace", "volume-review"])
def test_plan_quality_at_api_and_quota_boundary(db_session, runtime_mock, monkeypatch, asynchronous, case):
    user = _create_user(db_session, f"plan_quality_{asynchronous}_{case}")
    start = local_today()
    payload = _make_payload(start)
    candidate = _sample_output(start=start)
    week = candidate["weeks"][0]
    workout = week["workouts"][0]
    reason = None
    if case == "all-rest":
        workout.update(main_type="Rest", planned_content="完全休息", planned_distance_km=0)
        week["planned_distance_km"] = 0
        reason = "全部是休息"
    elif case == "unfounded-pace":
        workout["target_pace_text"] = "4:40/km"
        reason = "跑力依据"
    else:
        workout.update(planned_content="轻松跑 40 km", planned_distance_km=40)
        week["planned_distance_km"] = 40

    calls = []

    def provider(system_prompt, user_prompt, *args):
        calls.append(user_prompt)
        return service.DeepSeekResult(content=json.dumps(candidate))

    monkeypatch.setattr(service, "retrieve_ai_plan_knowledge", lambda **kwargs: {"status": "EMPTY", "references": []})
    monkeypatch.setattr(service, "call_deepseek", provider)
    monkeypatch.setattr(service, "background_runner", lambda *args: service.execute_ai_plan_job(db_session, *args))
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app) as client:
        endpoint = "/api/ai-plan/jobs" if asynchronous else "/api/ai-plan/generate"
        response = client.post(endpoint, json=payload.model_dump(mode="json"))
        assert response.status_code == (202 if asynchronous else 400 if reason else 201)
        outcome = response.json()
        if asynchronous:
            outcome = client.get(f"/api/ai-plan/jobs/{outcome['job_id']}").json()
            assert outcome["status"] == ("failed" if reason else "success")
        if reason:
            assert reason in outcome["error_message" if asynchronous else "message"]
        else:
            detail = client.get(f"/api/ai-plan/drafts/{outcome['draft_id']}").json()
            assert any("首周计划跑量 40 km" in note for note in detail["risk_notes"])
            assert Decimal(detail["workouts"][0]["planned_distance_km"]) == 40

    assert len(calls) == 1 and '"numeric_pace_basis": "INSUFFICIENT"' in calls[0]
    quota = db_session.scalar(select(AIPlanQuota.used_count).where(AIPlanQuota.user_id == user.id))
    drafts = db_session.scalar(select(func.count()).select_from(AIPlanDraft).where(AIPlanDraft.user_id == user.id))
    assert (quota, drafts) == ((0, 0) if reason else (1, 1))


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

    def sync_runner(job_id, user_id):
        service.execute_ai_plan_job(db_session, job_id, user_id)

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
    monkeypatch.setattr(service, "background_runner", lambda job_id, user_id: deferred.append((job_id, user_id)))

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


@pytest.mark.parametrize("warm", [True, False])
def test_mysql_concurrent_submissions_share_job_draft_and_quota(db_session, mysql_engine, runtime_mock, monkeypatch, warm):
    user_id = _create_user(db_session, f"concurrent_plan_submit_{warm}").id
    payload = _make_payload(local_today())
    if warm:
        service.get_or_create_preference(db_session, user_id)
        service.get_quota_status(db_session, user_id)
    dispatched = []
    calls = []
    first_admission = Event()
    second_admission = Event()
    check_quota = service.check_ai_plan_quota

    def overlap_admission(*args, **kwargs):
        if not first_admission.is_set():
            first_admission.set()
            second_admission.wait(3)
        else:
            second_admission.set()
        return check_quota(*args, **kwargs)

    def submit():
        with Session(mysql_engine) as session:
            return service.submit_ai_plan_job(session, user_id, payload)[0].job_id

    def provider(*args):
        calls.append(1)
        return service.DeepSeekResult(content=json.dumps(_sample_output(start=payload.plan_start_date)))

    monkeypatch.setattr(service, "background_runner", lambda *args: dispatched.append(args))
    monkeypatch.setattr(service, "check_ai_plan_quota", overlap_admission)
    monkeypatch.setattr(service, "call_deepseek", provider)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(submit)
        assert first_admission.wait(8)
        second = pool.submit(submit)
        job_ids = [first.result(timeout=20), second.result(timeout=20)]
    monkeypatch.setattr(service, "check_ai_plan_quota", check_quota)

    for args in dispatched:
        with Session(mysql_engine) as worker:
            service.execute_ai_plan_job(worker, *args)

    with Session(mysql_engine) as read:
        jobs = read.scalars(select(AIPlanJob).where(AIPlanJob.user_id == user_id)).all()
        drafts = read.scalars(select(AIPlanDraft).where(AIPlanDraft.user_id == user_id)).all()
        quota = read.scalar(select(AIPlanQuota.used_count).where(AIPlanQuota.user_id == user_id))
        assert (len(set(job_ids)), len(dispatched), len(calls), len(jobs), len(drafts), quota) == (1, 1, 1, 1, 1, 1)
        assert jobs[0].status == AIPlanJobStatus.success and drafts[0].job_id == job_ids[0]


def test_mysql_two_workers_claim_one_job_once(db_session, mysql_engine, runtime_mock, monkeypatch):
    user_id = _create_user(db_session, "concurrent_plan_claim").id
    payload = _make_payload(local_today())
    monkeypatch.setattr(service, "background_runner", lambda *args: None)
    job, _ = service.submit_ai_plan_job(db_session, user_id, payload)
    entered_provider = Event()
    unblock_provider = Event()
    second_started = Barrier(2)
    calls = []

    def provider(*args):
        calls.append(1)
        entered_provider.set()
        assert unblock_provider.wait(15)
        return service.DeepSeekResult(content=json.dumps(_sample_output(start=payload.plan_start_date)))

    def work(*, second=False):
        with Session(mysql_engine) as worker:
            if second:
                second_started.wait(timeout=10)
            return service.execute_ai_plan_job(worker, job.job_id, user_id) is not None

    monkeypatch.setattr(service, "call_deepseek", provider)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(work)
        try:
            assert entered_provider.wait(10)
            second = pool.submit(work, second=True)
            second_started.wait(timeout=10)
            # A losing worker returns before the winner's model call completes.
            assert second.result(timeout=4) is False
        finally:
            unblock_provider.set()
        assert first.result(timeout=15) is True

    with Session(mysql_engine) as read:
        assert read.get(AIPlanJob, job.job_id).status == AIPlanJobStatus.success
        assert read.scalar(select(func.count()).select_from(AIPlanDraft).where(AIPlanDraft.job_id == job.job_id)) == 1
        assert read.scalar(select(AIPlanQuota.used_count).where(AIPlanQuota.user_id == user_id)) == 1
    assert calls == [1]


@pytest.mark.parametrize("dispatch_state", ["lost", "failed", "legacy"])
def test_mysql_pending_job_recovers_on_app_start(db_session, mysql_engine, runtime_mock, monkeypatch, dispatch_state):
    from planner_core.database import session as database_session

    user_id = _create_user(db_session, f"restart_pending_plan_{dispatch_state}").id
    payload = _make_payload(local_today())

    def omit_dispatch(*args):
        if dispatch_state == "failed":
            raise RuntimeError("Synthetic dispatch failure")

    monkeypatch.setattr(service, "background_runner", omit_dispatch)
    job, _ = service.submit_ai_plan_job(db_session, user_id, payload)
    assert job.status == AIPlanJobStatus.pending
    if dispatch_state == "legacy":
        legacy = db_session.get(AIPlanJob, job.job_id)
        legacy.async_attempts = None
        legacy.input_json = {**legacy.input_json, "ai_plan_output_contract": "2.2.0"}
        db_session.commit()
    monkeypatch.setattr(database_session, "SessionLocal", lambda: Session(mysql_engine))
    finished = Event()
    calls = []

    def provider(*args):
        calls.append(1)
        return service.DeepSeekResult(content=json.dumps(_sample_output(start=payload.plan_start_date)))

    def run_recovered(job_id, owner_id):
        if job_id != job.job_id:
            return
        with Session(mysql_engine) as session:
            if service.execute_ai_plan_job(session, job_id, owner_id) is not None:
                finished.set()

    monkeypatch.setattr(service, "background_runner", run_recovered)
    monkeypatch.setattr(service, "call_deepseek", provider)
    with TestClient(create_app(recover_ai_plans=True)):
        assert finished.wait(5), "persisted pending job was stranded after app startup"

    with Session(mysql_engine) as read:
        assert read.get(AIPlanJob, job.job_id).status == AIPlanJobStatus.success
        assert read.scalar(select(func.count()).select_from(AIPlanDraft).where(AIPlanDraft.job_id == job.job_id)) == 1
        assert read.scalar(select(AIPlanQuota.used_count).where(AIPlanQuota.user_id == user_id)) == 1
    assert calls == [1]


def test_mysql_restart_reclaims_expired_lease_and_fences_old_writer(db_session, mysql_engine, runtime_mock, monkeypatch):
    user_id = _create_user(db_session, "recover_expired_plan").id
    payload = _make_payload(local_today())
    monkeypatch.setattr(service, "background_runner", lambda *args: None)
    job_id = service.submit_ai_plan_job(db_session, user_id, payload)[0].job_id
    first_call = Event()
    allow_old_response = Event()
    calls = []

    def provider(*args):
        attempt = len(calls) + 1
        calls.append(attempt)
        if attempt == 1:
            first_call.set()
            assert allow_old_response.wait(15)
        output = _sample_output(start=payload.plan_start_date)
        output["title"] = f"Synthetic response {attempt}"
        return service.DeepSeekResult(content=json.dumps(output))

    def work():
        with Session(mysql_engine) as worker:
            draft = service.execute_ai_plan_job(worker, job_id, user_id)
            return draft.id if draft else None

    monkeypatch.setattr(service, "call_deepseek", provider)
    with ThreadPoolExecutor(max_workers=2) as pool:
        old_worker = pool.submit(work)
        try:
            assert first_call.wait(10)
            with Session(mysql_engine) as restarted:
                job = restarted.get(AIPlanJob, job_id)
                assert job.async_attempts == 1
                assert (job_id, user_id) not in service._recoverable_async_jobs(restarted)
                # Advance only the persisted deadline. The old process still has its original token.
                job.lease_until = datetime.utcnow() - timedelta(seconds=2)
                restarted.commit()
                assert (job_id, user_id) in service._recoverable_async_jobs(restarted)
            new_draft_id = pool.submit(work).result(timeout=12)
            assert new_draft_id is not None
        finally:
            allow_old_response.set()
        assert old_worker.result(timeout=12) is None

    with Session(mysql_engine) as read:
        job = read.get(AIPlanJob, job_id)
        drafts = read.scalars(select(AIPlanDraft).where(AIPlanDraft.job_id == job_id)).all()
        assert job.status == AIPlanJobStatus.success and job.async_attempts == 2
        assert job.lease_token is None and job.lease_until is None
        assert [(draft.id, draft.title) for draft in drafts] == [(new_draft_id, "Synthetic response 2")]
        assert read.scalar(select(AIPlanQuota.used_count).where(AIPlanQuota.user_id == user_id)) == 1
    assert calls == [1, 2]


def test_mysql_worker_with_expired_claim_does_not_start_provider(db_session, mysql_engine, runtime_mock, monkeypatch):
    user_id = _create_user(db_session, "plan_lease_expired_before_model").id
    payload = _make_payload(local_today())
    monkeypatch.setattr(service, "background_runner", lambda *args: None)
    job_id = service.submit_ai_plan_job(db_session, user_id, payload)[0].job_id
    claim = service._claim_async_job
    calls = []

    def expire_after_claim(db, job_id, user_id):
        token = claim(db, job_id, user_id)
        db.get(AIPlanJob, job_id).lease_until = datetime.utcnow() - timedelta(seconds=2)
        db.commit()
        return token

    def provider(*args):
        calls.append(1)
        return service.DeepSeekResult(content=json.dumps(_sample_output(start=payload.plan_start_date)))

    monkeypatch.setattr(service, "_claim_async_job", expire_after_claim)
    monkeypatch.setattr(service, "call_deepseek", provider)
    with Session(mysql_engine) as worker:
        assert service.execute_ai_plan_job(worker, job_id, user_id) is None
        assert calls == []
        assert worker.scalar(select(AIPlanQuota.used_count).where(AIPlanQuota.user_id == user_id)) == 0

    monkeypatch.setattr(service, "_claim_async_job", claim)
    with Session(mysql_engine) as recovered:
        assert service.execute_ai_plan_job(recovered, job_id, user_id) is not None
        assert recovered.scalar(select(AIPlanQuota.used_count).where(AIPlanQuota.user_id == user_id)) == 1
    assert calls == [1]


def test_mysql_recovery_stops_exhausted_lease_and_leaves_other_job_types(db_session, mysql_engine, runtime_mock, monkeypatch):
    user_id = _create_user(db_session, "exhausted_plan_lease").id
    monkeypatch.setattr(service, "background_runner", lambda *args: None)
    job_id = service.submit_ai_plan_job(db_session, user_id, _make_payload(local_today()))[0].job_id
    expired = db_session.get(AIPlanJob, job_id)
    expired.status = AIPlanJobStatus.running
    expired.async_attempts = service.ASYNC_JOB_MAX_ATTEMPTS
    expired.lease_token = "a" * 32
    expired.lease_until = datetime.utcnow() - timedelta(seconds=2)
    unrelated = AIPlanJob(
        user_id=user_id, status=AIPlanJobStatus.pending, model_name="synthetic-model",
        prompt_hash="w" * 64, input_json={"usage_type": "weekly_review"},
    )
    db_session.add(unrelated)
    db_session.flush()
    unrelated_id = unrelated.id
    db_session.commit()

    with Session(mysql_engine) as restarted:
        ready = service._recoverable_async_jobs(restarted)
        assert (job_id, user_id) not in ready and (unrelated_id, user_id) not in ready
        failed = restarted.get(AIPlanJob, job_id)
        assert failed.status == AIPlanJobStatus.failed and failed.finished_at is not None
        assert failed.lease_token is None and failed.lease_until is None
        assert restarted.get(AIPlanJob, unrelated_id).status == AIPlanJobStatus.pending
        assert restarted.scalar(select(func.count()).select_from(AIPlanDraft).where(AIPlanDraft.job_id == job_id)) == 0
        assert restarted.scalar(select(AIPlanQuota.used_count).where(AIPlanQuota.user_id == user_id)) == 0


@pytest.mark.parametrize("legacy", [False, True])
def test_worker_uses_submitted_runner_facts_and_coach_preferences(
    db_session: Session, runtime_mock, monkeypatch, legacy
):
    user = _create_user(db_session, f"snapshot_{legacy}")
    start = local_today()
    preference = service.get_or_create_preference(db_session, user.id)
    preference.additional_notes = "synthetic-original-preference"
    db_session.commit()
    deferred = []
    monkeypatch.setattr(service, "background_runner", lambda *args: deferred.append(args))

    def fake_provider(system_prompt, user_prompt, weeks, runtime, attempt):
        assert "synthetic-original-preference" in user_prompt
        assert "synthetic-updated-preference" not in user_prompt
        assert '"record_count": 0' in user_prompt
        assert runtime.ai_api_key == "ROTATED_TEST_KEY"
        return service.DeepSeekResult(content=json.dumps(_sample_output(start=start)))

    monkeypatch.setattr(service, "call_deepseek", fake_provider)
    submitted, _ = service.submit_ai_plan_job(db_session, user.id, _make_payload(start))
    job = db_session.get(AIPlanJob, submitted.job_id)
    if legacy:
        old_keys = {"model", "base_url", "temperature", "top_p", "thinking_enabled"}
        job.input_json = {
            **job.input_json,
            "ai_plan_output_contract": "2.1.0",
            "ai_runtime_settings": {
                **{key: job.input_json["ai_runtime_settings"][key] for key in old_keys},
                "daily_limit": runtime_mock.ai_plan_daily_limit,
                "cooldown_seconds": runtime_mock.ai_plan_cooldown_seconds,
            },
        }
    submitted_input = job.input_json
    assert submitted_input["plan_context"]["runner_facts"]["training"]["record_count"] == 0
    assert runtime_mock.ai_api_key not in json.dumps(submitted_input)

    preference.additional_notes = "synthetic-updated-preference"
    preference.disabled_workout_types = ["E"]
    db_session.add(WorkoutLog(
        user_id=user.id,
        activity_date=start,
        status_normalized=WorkoutStatusNormalized.completed_normal,
        actual_distance_km=5,
        actual_duration_seconds=1800,
        workout_type="easy",
        is_unplanned=True,
    ))
    db_session.commit()
    runtime_mock.ai_api_key = "ROTATED_TEST_KEY"
    assert service.build_plan_context(db_session, user.id).runner_facts["training"]["record_count"] == 1

    with Session(db_session.bind) as worker:
        draft = service.execute_ai_plan_job(worker, *deferred[0])
        assert draft is not None
        draft_id = draft.id
    db_session.rollback()  # End the reader transaction before observing the worker's commit.
    db_session.refresh(job)
    assert job.status == AIPlanJobStatus.success
    assert job.input_json == submitted_input
    cycle = service.apply_draft_to_training_plan(db_session, draft_id, user.id, confirm_high=True)
    assert cycle.status == TrainingCycleStatus.draft
    assert db_session.get(AIPlanDraft, draft_id).status == AIPlanDraftStatus.accepted


@pytest.mark.parametrize("problem", ["provider_changed", "missing_context"])
def test_worker_rejects_unusable_input_without_provider_call_or_quota(
    db_session: Session, runtime_mock, monkeypatch, problem
):
    user = _create_user(db_session, f"unusable_snapshot_{problem}")
    deferred = []
    calls = []
    monkeypatch.setattr(service, "background_runner", lambda *args: deferred.append(args))
    monkeypatch.setattr(service, "call_deepseek", lambda *args: calls.append(args))
    submitted, _ = service.submit_ai_plan_job(db_session, user.id, _make_payload(local_today()))
    job = db_session.get(AIPlanJob, submitted.job_id)
    if problem == "provider_changed":
        runtime_mock.ai_base_url = "https://updated.example.invalid"
    else:
        job.input_json = {key: value for key, value in job.input_json.items() if key != "plan_context"}
        db_session.commit()

    with Session(db_session.bind) as worker:
        assert service.execute_ai_plan_job(worker, *deferred[0]) is None
    db_session.rollback()
    db_session.refresh(job)
    assert job.status == AIPlanJobStatus.failed and job.finished_at is not None
    assert "重新提交" in job.error_message
    assert calls == []
    assert db_session.scalar(select(AIPlanQuota.used_count).where(AIPlanQuota.user_id == user.id)) == 0
    assert db_session.scalar(select(func.count()).select_from(AIPlanDraft).where(AIPlanDraft.user_id == user.id)) == 0


@pytest.mark.parametrize("status", [AIPlanDraftStatus.accepted, AIPlanDraftStatus.rejected])
@pytest.mark.parametrize("asynchronous", [False, True])
def test_plan_cache_only_reuses_drafts_pending_confirmation(
    db_session: Session, runtime_mock, monkeypatch, status, asynchronous
):
    user = _create_user(db_session, f"terminal_cache_{status.value}_{asynchronous}")
    start = local_today()
    payload = _make_payload(start)
    calls = []

    def fake_provider(*args):
        calls.append(1)
        return service.DeepSeekResult(content=json.dumps(_sample_output(start=start)))

    def generate():
        if asynchronous:
            submission, cached = service.submit_ai_plan_job(db_session, user.id, payload)
            read = service.get_ai_plan_job(db_session, submission.job_id, user.id)
            assert read.status == AIPlanJobStatus.success
            return db_session.get(AIPlanDraft, read.draft_id), cached
        return service.generate_ai_plan(db_session, user.id, payload), None

    monkeypatch.setattr(service, "call_deepseek", fake_provider)
    monkeypatch.setattr(service, "background_runner", lambda *args: service.execute_ai_plan_job(db_session, *args))
    first, _ = generate()
    cached_draft, cached = generate()
    assert cached_draft.id == first.id and len(calls) == 1
    if asynchronous:
        assert cached is True
    first.status = status  # Keep runner facts identical so only draft status can invalidate the cache.
    db_session.commit()

    next_draft, cached = generate()
    assert next_draft.id != first.id and len(calls) == 2
    if asynchronous:
        assert cached is False
    assert next_draft.status == AIPlanDraftStatus.draft and first.status == status
    assert db_session.scalar(select(AIPlanQuota.used_count).where(AIPlanQuota.user_id == user.id)) == 2


def test_async_job_failure_and_timeout_do_not_charge_quota_and_allow_retry(db_session: Session, runtime_mock, monkeypatch):
    user = _create_user(db_session, "fail_u1")
    start = local_today()

    def timeout_call(*args, **kwargs):
        raise TimeoutError("Read timed out")

    monkeypatch.setattr(service, "call_deepseek", timeout_call)
    monkeypatch.setattr(service, "background_runner", lambda j, u: service.execute_ai_plan_job(db_session, j, u))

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


def test_get_latest_job_ignores_weekly_review_jobs(db_session: Session, runtime_mock):
    user = _create_user(db_session, "ignore_weekly_u1")
    plan_job = AIPlanJob(
        user_id=user.id,
        status=AIPlanJobStatus.success,
        model_name="synthetic-model",
        prompt_hash="p" * 64,
        input_json={"plan_weeks": 4},
        finished_at=datetime.utcnow(),
    )
    weekly_job = AIPlanJob(
        user_id=user.id,
        status=AIPlanJobStatus.running,
        model_name="synthetic-model",
        prompt_hash="w" * 64,
        input_json={"usage_type": "weekly_review"},
    )
    db_session.add_all([plan_job, weekly_job])
    db_session.commit()

    latest = service.get_latest_ai_plan_job(db_session, user.id)
    assert latest is not None
    assert latest.job_id == plan_job.id
    assert latest.status == AIPlanJobStatus.success
    assert latest.progress_percent == 100


def test_job_read_exposes_running_progress_from_output_json(db_session: Session, runtime_mock):
    user = _create_user(db_session, "progress_u1")
    job = AIPlanJob(
        user_id=user.id,
        status=AIPlanJobStatus.running,
        model_name="synthetic-model",
        prompt_hash="g" * 64,
        input_json={"plan_weeks": 8},
        output_json={
            "_progress": {
                "stage": "generating_weeks",
                "percent": 62,
                "message": "正在并发生成结构化课表（已完成 2 / 4 批）",
            }
        },
        async_attempts=1,
        lease_token="t" * 32,
        lease_until=datetime.utcnow() + timedelta(minutes=5),
    )
    db_session.add(job)
    db_session.commit()

    read = service.get_ai_plan_job(db_session, job.id, user.id)
    assert read.progress_percent == 62
    assert read.progress_stage == "generating_weeks"
    assert "2 / 4" in (read.progress_message or "")


def test_expired_leased_job_exhausted_reconciles_to_failed(db_session: Session, runtime_mock):
    user = _create_user(db_session, "expired_lease_u1")
    expired = AIPlanJob(
        user_id=user.id,
        status=AIPlanJobStatus.running,
        model_name="synthetic-model",
        prompt_hash="e" * 64,
        input_json={"plan_weeks": 4},
        async_attempts=service.ASYNC_JOB_MAX_ATTEMPTS,
        lease_token="l" * 32,
        lease_until=datetime.utcnow() - timedelta(minutes=5),
    )
    db_session.add(expired)
    db_session.commit()

    read = service.get_ai_plan_job(db_session, expired.id, user.id)
    assert read.status == AIPlanJobStatus.failed
    assert "中断" in (read.error_message or "")


def test_parallel_two_phase_8_week_generation_reports_progress(monkeypatch):
    start = date(2026, 11, 2)
    payload = _make_payload(start, plan_weeks=8, available_training_days_per_week=5, require_structured_prescription=True)
    outline = {
        "outline_version": "1.0",
        "title": "8周半马并行计划",
        "goal": "半马稳步准备",
        "summary": "循序渐进提升耐力。",
        "risk_notes": ["控制强度，注意恢复。"],
        "weeks": [
            {
                "week_index": i,
                "block_name": f"Week {i+1}：建立期",
                "phase_name": "基础期",
                "focus": "轻松有氧",
                "target_distance_km": 10.0,
                "high_intensity_days": [],
            }
            for i in range(8)
        ],
    }

    def fake_provider(system_prompt, user_prompt, plan_weeks, runtime, attempt=0):
        if "阶段 1：规划宏观周期骨架" in user_prompt:
            return service.DeepSeekResult(content=json.dumps(outline, ensure_ascii=False), input_tokens=100, output_tokens=120, total_tokens=220, finish_reason="stop")
        import re
        match = re.search(r"第 \[([0-9, ]+)\] 周", user_prompt)
        assert match is not None
        week_nums = [int(x.strip()) for x in match.group(1).split(",")]
        weeks = []
        for wn in week_nums:
            w_start = start + timedelta(days=(wn - 1) * 7)
            workouts = [
                {
                    "date": w_start.isoformat(),
                    "weekday": "周一",
                    "planned_content": "轻松跑 10km",
                    "focus_note": "目的：有氧；注意：轻松；降级：减量",
                    "planned_distance_km": 10.0,
                    "main_type": "E",
                    "target_pace_text": "",
                    "structured_workout": {
                        "name": "轻松跑",
                        "steps": [{"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 10000}, "target": {"kind": "OPEN"}, "intensity_zone": "E"}],
                    },
                }
            ]
            weeks.append({
                "block_name": f"Week {wn}：建立期",
                "phase_name": "基础期",
                "focus": "轻松有氧",
                "planned_distance_km": 10.0,
                "workouts": workouts,
            })
        return service.DeepSeekResult(content=json.dumps({"weeks": weeks}, ensure_ascii=False), input_tokens=80, output_tokens=200, total_tokens=280, finish_reason="stop")

    monkeypatch.setattr(service, "call_deepseek", fake_provider)
    events = []
    output, usage = service.generate_validated_plan(
        "sys",
        "usr",
        payload,
        SimpleNamespace(ai_timeout_seconds=120),
        progress_callback=lambda stage, pct, msg: events.append((stage, pct, msg)),
    )
    assert output["prescription_version"] == "1.0"
    assert len(output["weeks"]) == 8
    assert usage.total_tokens == 220 + 4 * 280
    stages = [e[0] for e in events]
    assert "designing_outline" in stages
    assert "generating_weeks" in stages
    assert "validating" in stages
    assert [e[1] for e in events] == sorted(e[1] for e in events)


def test_parallel_generation_normalizes_distance_open_duration_and_mechanical_quirks(monkeypatch):
    start = date(2026, 11, 2)
    payload = _make_payload(
        start,
        plan_weeks=4,
        available_training_days_per_week=5,
        require_structured_prescription=True,
    )
    outline = {
        "outline_version": "1.0",
        "title": "4周结构化修复验证",
        "goal": "有氧巩固",
        "summary": "循序渐进提升耐力。",
        "risk_notes": ["控制强度，注意恢复。"],
        "weeks": [
            {
                "week_index": i,
                "block_name": f"Week {i+1}",
                "phase_name": "基础期",
                "focus": "轻松有氧",
                "target_distance_km": 18.0,
                "high_intensity_days": [],
            }
            for i in range(4)
        ],
    }

    def fake_provider(system_prompt, user_prompt, plan_weeks, runtime, attempt=0):
        if "阶段 1：规划宏观周期骨架" in user_prompt:
            return service.DeepSeekResult(content=json.dumps(outline, ensure_ascii=False), finish_reason="stop")
        import re
        match = re.search(r"第 \[([0-9, ]+)\] 周", user_prompt)
        assert match is not None
        week_nums = [int(x.strip()) for x in match.group(1).split(",")]
        weeks = []
        for wn in week_nums:
            w_start = start + timedelta(days=(wn - 1) * 7)
            w_tue = w_start + timedelta(days=1)
            workouts = [
                # Exact production failure pattern: DISTANCE + OPEN with planned_duration_minutes,
                # plus float meters, extra key, iterations=1, and slight distance mental-math drift.
                {
                    "date": w_start.isoformat(),
                    "weekday": "周一",
                    "planned_content": "轻松跑",
                    "focus_note": "目的：有氧；注意：轻松；降级：减量",
                    "planned_distance_km": 9.5,
                    "planned_duration_minutes": 60,
                    "main_type": "E",
                    "target_pace_text": "",
                    "structured_workout": {
                        "name": "轻松跑",
                        "extra_top_key": "ignored",
                        "estimated_distance_m": 9999,
                        "steps": [
                            {
                                "kind": "REPEAT",
                                "iterations": 1,
                                "steps": [
                                    {
                                        "kind": "RUN",
                                        "notes": "extra step note",
                                        "end": {"kind": "DISTANCE", "meters": 10000.0},
                                        "target": {"kind": "OPEN"},
                                        "intensity_zone": "E",
                                    }
                                ],
                            }
                        ],
                    },
                },
                # Mixed DISTANCE interval + timed OPEN recovery (<=300s) + REST with intensity_zone.
                {
                    "date": w_tue.isoformat(),
                    "weekday": "周二",
                    "planned_content": "阈值间歇",
                    "focus_note": "目的：阈值；注意：受控；降级：改轻松跑",
                    "planned_distance_km": 6.0,
                    "planned_duration_minutes": 50,
                    "main_type": "T1",
                    "target_pace_text": "",
                    "structured_workout": {
                        "name": "阈值间歇",
                        "steps": [
                            {"kind": "WARMUP", "end": {"kind": "DISTANCE", "meters": 2000.0}, "target": {"kind": "OPEN"}, "intensity_zone": "T1"},
                            {
                                "kind": "REPEAT",
                                "iterations": 3,
                                "steps": [
                                    {"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 1000}, "target": {"kind": "OPEN"}, "intensity_zone": "T1"},
                                    {"kind": "RECOVERY", "end": {"kind": "TIME", "seconds": 90}, "target": {"kind": "OPEN"}, "intensity_zone": "REC"},
                                ],
                            },
                            {"kind": "REST", "end": {"kind": "TIME", "seconds": 60}, "target": {"kind": "OPEN"}, "intensity_zone": "REC"},
                            {"kind": "COOLDOWN", "end": {"kind": "DISTANCE", "meters": 1000}, "target": {"kind": "OPEN"}, "intensity_zone": "E"},
                        ],
                    },
                },
            ]
            weeks.append({
                "block_name": f"Week {wn}",
                "phase_name": "基础期",
                "focus": "有氧与阈值",
                "planned_distance_km": 15.5,
                "training_days": 99,  # stale optional aggregate
                "workouts": workouts,
            })
        return service.DeepSeekResult(content=json.dumps({"weeks": weeks}, ensure_ascii=False), finish_reason="stop")

    monkeypatch.setattr(service, "call_deepseek", fake_provider)
    output, _ = service.generate_validated_plan(
        "sys",
        "usr",
        payload,
        SimpleNamespace(ai_timeout_seconds=120),
    )
    assert output["prescription_validation"]["status"] == "STRUCTURED_CHECKED"
    first_week = output["weeks"][0]
    assert first_week["workouts"][0]["planned_distance_km"] == 10.0
    assert "planned_duration_minutes" not in first_week["workouts"][0]
    assert first_week["workouts"][1]["planned_distance_km"] == 6.0
    assert first_week["planned_distance_km"] == 16.0


def test_canonicalization_swaps_reversed_pace_range_but_preserves_safety_checks():
    raw_struct = {
        "name": "节奏跑",
        "steps": [
            {
                "kind": "RUN",
                "end": {"kind": "DISTANCE", "meters": 5000.0},
                "target": {"kind": "PACE_RANGE", "fastest_seconds_per_km": 320, "slowest_seconds_per_km": 300},
                "intensity_zone": "E",
            }
        ],
    }
    sanitized = service._sanitize_structured_workout(raw_struct)
    step = sanitized["steps"][0]
    assert step["end"]["meters"] == 5000
    assert step["target"]["fastest_seconds_per_km"] == 300
    assert step["target"]["slowest_seconds_per_km"] == 320

    # Real safety violation (consecutive high-intensity days) is still rejected.
    start = date(2026, 11, 2)
    payload = _make_payload(start, plan_weeks=1, available_training_days_per_week=5, require_structured_prescription=True)
    bad = {
        "prescription_version": "1.0",
        "title": "连续高强度测试",
        "risk_notes": ["测试风险"],
        "weeks": [
            {
                "block_name": "Week 1",
                "planned_distance_km": 10.0,
                "workouts": [
                    {
                        "date": start.isoformat(),
                        "weekday": "周一",
                        "planned_content": "阈值",
                        "focus_note": "目的：阈值；注意：受控；降级：轻松跑",
                        "planned_distance_km": 5.0,
                        "main_type": "T1",
                        "target_pace_text": "",
                        "structured_workout": {
                            "name": "阈值",
                            "steps": [{"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 5000}, "target": {"kind": "OPEN"}, "intensity_zone": "T1"}],
                        },
                    },
                    {
                        "date": (start + timedelta(days=1)).isoformat(),
                        "weekday": "周二",
                        "planned_content": "间歇",
                        "focus_note": "目的：间歇；注意：受控；降级：轻松跑",
                        "planned_distance_km": 5.0,
                        "main_type": "I",
                        "target_pace_text": "",
                        "structured_workout": {
                            "name": "间歇",
                            "steps": [{"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 5000}, "target": {"kind": "OPEN"}, "intensity_zone": "I"}],
                        },
                    },
                ],
            }
        ],
    }
    normalized = service._normalize_raw_llm_plan_json(json.dumps(bad), payload)
    with pytest.raises(service.AIPlanOutputError) as exc:
        service.validate_generated_plan(normalized, payload)
    assert exc.value.category == "SAFETY_BOUNDARY"


def test_canonicalization_rejects_unfounded_pace_range_and_daily_budget_overflow():
    start = date(2026, 11, 2)
    payload_pace = _make_payload(start, plan_weeks=1, available_training_days_per_week=5, require_structured_prescription=True)
    paced_plan = {
        "prescription_version": "1.0",
        "title": "无依据配速测试",
        "risk_notes": ["测试"],
        "weeks": [
            {
                "block_name": "Week 1",
                "planned_distance_km": 5.0,
                "workouts": [
                    {
                        "date": start.isoformat(),
                        "weekday": "周一",
                        "planned_content": "轻松跑",
                        "focus_note": "目的：有氧；注意：轻松；降级：减量",
                        "planned_distance_km": 5.0,
                        "main_type": "E",
                        "target_pace_text": "",
                        "structured_workout": {
                            "name": "轻松跑",
                            "steps": [{"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 5000}, "target": {"kind": "PACE_RANGE", "fastest_seconds_per_km": 300, "slowest_seconds_per_km": 320}, "intensity_zone": "E"}],
                        },
                    }
                ],
            }
        ],
    }
    normalized_pace = service._normalize_raw_llm_plan_json(json.dumps(paced_plan), payload_pace)
    with pytest.raises(service.AIPlanOutputError, match="跑力依据"):
        service.validate_generated_plan(normalized_pace, payload_pace)

    payload_budget = _make_payload(
        start,
        plan_weeks=1,
        available_training_days_per_week=5,
        require_structured_prescription=True,
        daily_available_minutes={"周一": 30},
    )
    over_budget = {
        "prescription_version": "1.0",
        "title": "超时预算测试",
        "risk_notes": ["测试"],
        "weeks": [
            {
                "block_name": "Week 1",
                "planned_distance_km": None,
                "workouts": [
                    {
                        "date": start.isoformat(),
                        "weekday": "周一",
                        "planned_content": "轻松跑",
                        "focus_note": "目的：有氧；注意：轻松；降级：减量",
                        "planned_distance_km": None,
                        "planned_duration_minutes": 45,
                        "main_type": "E",
                        "target_pace_text": "",
                        "structured_workout": {
                            "name": "轻松跑",
                            "steps": [{"kind": "RUN", "end": {"kind": "TIME", "seconds": 2700}, "target": {"kind": "OPEN"}, "intensity_zone": "E"}],
                        },
                    }
                ],
            }
        ],
    }
    normalized_budget = service._normalize_raw_llm_plan_json(json.dumps(over_budget), payload_budget)
    with pytest.raises(service.AIPlanOutputError, match="每日可用训练时间"):
        service.validate_generated_plan(normalized_budget, payload_budget)


def test_canonicalization_does_not_drop_duration_when_daily_budget_is_set():
    start = date(2026, 11, 2)
    payload = _make_payload(
        start,
        plan_weeks=1,
        available_training_days_per_week=5,
        require_structured_prescription=True,
        daily_available_minutes={"周一": 40},
    )
    plan = {
        "prescription_version": "1.0",
        "title": "预算保留测试",
        "risk_notes": ["测试"],
        "weeks": [
            {
                "block_name": "Week 1",
                "planned_distance_km": 10.0,
                "workouts": [
                    {
                        "date": start.isoformat(),
                        "weekday": "周一",
                        "planned_content": "轻松跑",
                        "focus_note": "目的：有氧；注意：轻松；降级：减量",
                        "planned_distance_km": 10.0,
                        "planned_duration_minutes": 60,
                        "main_type": "E",
                        "target_pace_text": "",
                        "structured_workout": {
                            "name": "轻松跑",
                            "steps": [{"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 10000}, "target": {"kind": "OPEN"}, "intensity_zone": "E"}],
                        },
                    }
                ],
            }
        ],
    }
    normalized = json.loads(service._normalize_raw_llm_plan_json(json.dumps(plan), payload))
    assert normalized["weeks"][0]["workouts"][0]["planned_duration_minutes"] == 60
    with pytest.raises(service.AIPlanOutputError):
        service.validate_generated_plan(json.dumps(normalized), payload)


def test_parallel_generation_compiles_prescription_intents_and_retries_pinpointed(monkeypatch):
    import re
    from planner_core.config import get_settings
    from planner_core.enums import RaceDistance

    start = date(2026, 11, 2)
    race_day = start + timedelta(days=27)  # end of Week 4
    payload = _make_payload(
        start,
        plan_weeks=4,
        available_training_days_per_week=6,
        require_structured_prescription=True,
        include_pace_guidance=False,
        target_race_date=race_day,
        target_distance=RaceDistance.half_marathon,
    )
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_plan_parallel_generation_enabled", True)
    monkeypatch.setattr(settings, "ai_plan_parallel_weeks_per_batch", 2)
    monkeypatch.setattr(settings, "ai_plan_parallel_max_workers", 2)
    monkeypatch.setattr(settings, "ai_plan_generation_thinking_mode", "disabled")
    monkeypatch.setattr(settings, "provider_task_max_retries", 1)

    batch2_calls = []

    def fake_provider(system_prompt, user_prompt, plan_weeks, runtime, attempt=0):
        if "阶段 1" in user_prompt:
            outline = {
                "outline_version": "1.0",
                "title": "4周半马编译测试",
                "goal": "安全完赛",
                "summary": "基于教练处方编译的结构化测试计划。",
                "risk_notes": ["结合当日恢复状态调整强度。"],
                "weeks": [
                    {
                        "week_index": i,
                        "block_name": f"Week {i + 1}",
                        "phase_name": "强化期" if i < 3 else "比赛周",
                        "focus": "有氧与专项",
                        "target_distance_km": 20,
                        "high_intensity_days": [],
                    }
                    for i in range(4)
                ],
            }
            return service.DeepSeekResult(content=json.dumps(outline, ensure_ascii=False), finish_reason="stop")

        match = re.search(r"第 \[([0-9, ]+)\] 周", user_prompt)
        assert match is not None
        week_nums = [int(x.strip()) for x in match.group(1).split(",")]
        if week_nums == [3, 4]:
            batch2_calls.append(user_prompt)

        weeks = []
        for wn in week_nums:
            w_start = start + timedelta(days=(wn - 1) * 7)
            workouts = [
                {
                    "date": w_start.isoformat(),
                    "weekday": "周一",
                    "planned_content": "轻松跑含加速跑",
                    "focus_note": "目的：巩固有氧与步频；注意：轻松；降级：跳过加速跑",
                    "planned_distance_km": 8.0,
                    "main_type": "E",
                    "target_pace_text": "",
                    "prescription": {
                        "name": "轻松跑含加速跑",
                        "style": "continuous",
                        "distance_km": 8,
                        "strides": {"reps": 4, "distance_m": 100, "recovery_m": 100},
                    },
                },
                {
                    "date": (w_start + timedelta(days=2)).isoformat(),
                    "weekday": "周三",
                    "planned_content": "阈值间歇",
                    "focus_note": "目的：提升阈值；注意：受控；降级：减为2组",
                    "planned_distance_km": 8.0,
                    "main_type": "T1",
                    "target_pace_text": "",
                    "prescription": {
                        "name": "阈值间歇 3×1.5km",
                        "style": "intervals",
                        "warmup_km": 2,
                        "reps": 3,
                        "rep_distance_m": 1500,
                        "recovery_s": 90,
                        "cooldown_km": 1,
                    },
                },
            ]
            if wn == 4:
                # On first attempt of batch [3, 4], return a real easy/quality mismatch to verify pinpointed retry.
                if len(batch2_calls) == 1:
                    workouts.append(
                        {
                            "date": race_day.isoformat(),
                            "weekday": "周日",
                            "planned_content": "半马比赛",
                            "focus_note": "目的：完赛；注意：配速平稳；降级：放慢",
                            "planned_distance_km": 21.1,
                            "main_type": "E",
                            "target_pace_text": "",
                            "prescription": {
                                "name": "半马比赛",
                                "style": "segments",
                                "segments": [{"role": "run", "distance_km": 21.1, "zone": "T1"}],
                            },
                        }
                    )
                else:
                    workouts.append(
                        {
                            "date": race_day.isoformat(),
                            "weekday": "周日",
                            "planned_content": "半马比赛",
                            "focus_note": "目的：完赛；注意：配速平稳；降级：放慢",
                            "planned_distance_km": 21.1,
                            "main_type": "M",
                            "target_pace_text": "",
                            "prescription": {
                                "name": "半马比赛",
                                "style": "continuous",
                                "distance_km": 21.1,
                            },
                        }
                    )
            weeks.append(
                {
                    "block_name": f"Week {wn}",
                    "phase_name": "强化期" if wn < 4 else "比赛周",
                    "focus": "有氧与专项",
                    "planned_distance_km": 16.0,
                    "workouts": workouts,
                }
            )
        return service.DeepSeekResult(content=json.dumps({"weeks": weeks}, ensure_ascii=False), finish_reason="stop")

    monkeypatch.setattr(service, "call_deepseek", fake_provider)
    output, _ = service.generate_validated_plan(
        "sys",
        "usr",
        payload,
        SimpleNamespace(ai_timeout_seconds=120),
    )
    assert len(batch2_calls) == 2
    assert race_day.isoformat() in batch2_calls[1]
    assert "prescription.strides" in batch2_calls[1]
    assert output["prescription_validation"]["status"] == "STRUCTURED_CHECKED"
    assert output["weeks"][0]["workouts"][0]["planned_distance_km"] == 8.7
    assert output["weeks"][0]["workouts"][1]["planned_distance_km"] == 7.5
    assert output["weeks"][0]["planned_distance_km"] == 16.2
    assert output["weeks"][3]["workouts"][2]["planned_distance_km"] == 21.1
    assert output["weeks"][3]["planned_distance_km"] == 37.3
