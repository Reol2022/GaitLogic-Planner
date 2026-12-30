import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from threading import Barrier, Event
from time import monotonic, sleep
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from planner_core.config import get_settings
from planner_core.database import session as database_session
from planner_core.enums import WorkoutStatusNormalized
from planner_core.database.models import (
    AIPlanDraftWorkout, AIPlanJob, PlannedWorkout, TrainingBlock, TrainingCycle, TrainingPlanWriteProposal, UserAccount, WorkoutLog,
)
from server.agent.enums import AgentIntent
from server.api.deps import get_current_user, get_db
from server.api.routes import ai_plan, coach, training_calendar
from server.common.exceptions import AppError, BadRequestError, app_error_handler
from server.schemas.ai_plan import AIPlanRevisionScope
from server.services import ai_plan_context_service, ai_plan_revision, ai_plan_service, gilo_training_planner
from server.services.coach_conversation_service import CoachConversationService
from tests.test_ai_plan_async_jobs import _create_user, _sample_output, mysql_engine, runtime_mock


WINTER_REQUEST = "帮我制定一下冬训计划，比赛日期2月28日，目标半马1小时10分59秒以内，从今天开始训练。"
START = date(2026, 12, 30)
RACE = date(2027, 2, 28)


@pytest.mark.parametrize("message", [
    "冬训应该怎么安排？",
    "帮我复盘一下我的冬训计划。",
    "帮我修改下一周的训练计划。",
    "帮我安排下周训练计划。",
    "帮我制定我朋友的半马训练计划。",
    "帮我制定半马训练计划并直接覆盖正式课表。",
    "帮我制定冬训计划，等等，先别生成。",
])
def test_only_explicit_personal_plan_creation_routes_to_planner(message):
    assert gilo_training_planner.is_full_plan_request(WINTER_REQUEST)
    assert not gilo_training_planner.is_full_plan_request(message)


def test_revision_output_cannot_change_another_date_or_ignore_target_type():
    scope = AIPlanRevisionScope(
        start_date=date(2027, 1, 6), end_date=date(2027, 1, 6), session_index=2,
        instructions="把第二课改为阈值训练",
    )
    with pytest.raises(BadRequestError, match="修改范围以外"):
        ai_plan_revision.read_revision_workouts({"workouts": [{"date": "2027-01-07", "main_type": "T1"}]}, scope)
    with pytest.raises(BadRequestError, match="目标课型"):
        ai_plan_revision.read_revision_workouts({"workouts": [{"date": "2027-01-06", "main_type": "I"}]}, scope)


def test_gilo_winter_plan_creation_revision_and_cancellation_leave_formal_plan_unchanged(mysql_engine, runtime_mock, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "coach_agent_enabled", True)
    monkeypatch.setattr(settings, "gilo_training_planner_enabled", True)
    monkeypatch.setattr(settings, "runner_memory_enabled", False)
    monkeypatch.setattr(settings, "ai_plan_parallel_generation_enabled", False)
    monkeypatch.setattr(settings, "ai_plan_generation_thinking_mode", "disabled")
    monkeypatch.setattr(ai_plan_context_service, "local_today", lambda: START)
    monkeypatch.setattr(CoachConversationService, "_decision_now", lambda self: datetime.combine(
        START, datetime.min.time(), ZoneInfo("Asia/Shanghai")
    ))
    monkeypatch.setattr(database_session, "SessionLocal", lambda: Session(mysql_engine))

    with Session(mysql_engine) as db:
        owner = _create_user(db, f"gilo-planner-owner-{uuid4().hex}")
        other = _create_user(db, f"gilo-planner-other-{uuid4().hex}")
        owner_id, other_id = owner.id, other.id
        cycle = TrainingCycle(
            user_id=owner_id, name="现有正式周期", status="active", active_user_id=owner_id,
            start_date=START - timedelta(days=30), end_date=START + timedelta(days=100),
        )
        db.add(cycle)
        db.flush()
        cycle_id = cycle.id
        block = TrainingBlock(cycle_id=cycle_id, user_id=owner_id, block_name="现有训练周", block_type="week", sort_order=1)
        db.add(block)
        db.flush()
        db.add(PlannedWorkout(
            user_id=owner_id, cycle_id=cycle_id, block_id=block.id, workout_date=START,
            planned_content="已有轻松跑 12 公里", planned_distance_km=12, sort_order=1,
        ))
        for week in range(4):
            for days_ago in (1, 3, 6):
                db.add(WorkoutLog(
                    user_id=owner_id, cycle_id=cycle_id, activity_date=START - timedelta(days=week * 7 + days_ago),
                    status_normalized=WorkoutStatusNormalized.completed_normal, actual_distance_km=20,
                    actual_duration_seconds=5400,
                ))
        db.commit()

    def official_rows():
        with Session(mysql_engine) as db:
            return tuple(
                db.execute(select(model.__table__).where(model.user_id == owner_id).order_by(model.id)).all()
                for model in (TrainingCycle, TrainingBlock, PlannedWorkout, WorkoutLog, TrainingPlanWriteProposal)
            )

    candidate = _sample_output(start=START, weeks=9)
    candidate.update(end_date=RACE.isoformat(), target_race_date=RACE.isoformat(),
                     target_result="1:10:59", prescription_version="1.0")
    for index, week in enumerate(candidate["weeks"]):
        kind = "I" if index == 1 else "E"
        week["workouts"][0]["main_type"] = kind
        week["workouts"][0]["structured_workout"] = {
            "name": "合成间歇" if kind == "I" else "合成轻松跑",
            "steps": [{"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 5000}, "intensity_zone": kind}],
        }
    candidate["weeks"][-1]["workouts"].append({
        "date": RACE.isoformat(), "weekday": "周日", "main_type": "M", "planned_distance_km": 21.1,
        "planned_content": "半马比赛", "focus_note": "目的：完成比赛；注意：均匀用力；降级：按当天状态放慢。",
        "target_pace_text": "", "structured_workout": {
            "name": "合成半马比赛",
            "steps": [{"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 21100}, "intensity_zone": "M"}],
        },
    })
    candidate["weeks"][-1]["planned_distance_km"] = 26.1
    release_provider = Event()
    provider_calls = []

    def provider(_system, user_prompt, weeks, *_args, **_kwargs):
        provider_calls.append(weeks)
        assert "2027-02-28" in user_prompt and "1:10:59" in user_prompt
        if not release_provider.wait(10):
            raise RuntimeError("test did not release the generation provider")
        return ai_plan_service.DeepSeekResult(content=json.dumps(candidate), finish_reason="stop")

    def knowledge(**kwargs):
        assert kwargs["target_distance"] == "half_marathon"
        assert set(kwargs) == {"training_goal_type", "target_distance", "preferred_training_systems", "runner_level", "recovery_risk_flags"}
        return {"status": "EMPTY", "references": []}

    monkeypatch.setattr(ai_plan_service, "call_deepseek", provider)
    monkeypatch.setattr(ai_plan_service, "retrieve_ai_plan_knowledge", knowledge)
    current_user = owner_id

    def db_dependency():
        with Session(mysql_engine) as db:
            yield db

    app = FastAPI()
    app.add_exception_handler(AppError, app_error_handler)
    for router in (coach.router, ai_plan.router, training_calendar.router):
        app.include_router(router, prefix="/api")
    app.dependency_overrides[get_db] = db_dependency
    app.dependency_overrides[get_current_user] = lambda: UserAccount(id=current_user)

    with TestClient(app) as client:
        calendar_url = f"/api/training-calendar?month=2026-12&cycle_id={cycle_id}"
        before = client.get(calendar_url)
        assert before.status_code == 200 and "已有轻松跑" in before.text
        formal_before = official_rows()
        direct = client.post("/api/coach/query", json={
            "message": WINTER_REQUEST, "intent": AgentIntent.TRAINING_PLAN_DRAFT.value,
        })
        assert direct.status_code == 403 and direct.json()["plan_job_id"] is None
        root = "/api/coach/conversations"
        conversation = client.post(root, json={}).json()["id"]
        path = f"{root}/{conversation}"
        request = {"client_turn_id": "winter-plan-draft", "message": WINTER_REQUEST}
        try:
            with client.stream("POST", f"{path}/stream", json=request) as stream:
                assert stream.status_code == 200
                final = next(json.loads(line[6:]) for line in stream.iter_lines()
                             if line.startswith("data: ") and '"response":{' in line)
            assert final["response"]["intent"] == AgentIntent.TRAINING_PLAN_DRAFT.value
            job_id = final["response"]["plan_job_id"]
            assert final["status"] == "completed" and job_id > 0
            job_url = f"/api/ai-plan/jobs/{job_id}"
            assert client.get(job_url).json()["status"] in {"pending", "running"}
            assert client.post(f"{path}/messages", json=request).json()["response"]["plan_job_id"] == job_id
            new_turn = client.post(f"{path}/messages", json={**request, "client_turn_id": "same-plan-new-turn"})
            assert new_turn.json()["response"]["plan_job_id"] == job_id
        finally:
            release_provider.set()

        deadline = monotonic() + 15
        while True:
            status = client.get(job_url).json()
            if status["status"] not in {"pending", "running"}:
                break
            assert monotonic() < deadline, status
            sleep(.05)
        assert status["status"] == "success", status
        draft_id = status["draft_id"]
        draft_url = f"/api/ai-plan/drafts/{draft_id}"
        draft = client.get(draft_url).json()
        assert draft["status"] == "draft" and draft["job_id"] == job_id
        assert draft["start_date"] == START.isoformat() and draft["end_date"] == RACE.isoformat()
        assert draft["target_result"] == "1:10:59"
        assert len(draft["workouts"]) == 19 and draft["workouts"][-1]["structured_workout"]
        assert any(item["id"] == draft_id for item in client.get("/api/ai-plan/drafts").json())
        messages = client.get(f"{path}/timeline").json()["items"]
        assert [item["plan_job_id"] for item in messages if item["role"] == "assistant"] == [job_id, job_id]
        assert client.get(calendar_url).json() == before.json()
        assert official_rows() == formal_before
        assert provider_calls == [9]
        with Session(mysql_engine) as db:
            job, = db.scalars(select(AIPlanJob).where(AIPlanJob.user_id == owner_id))
            assert job.input_json["recent_4w_avg_mileage_km"] == 60
            assert job.input_json["available_training_days_per_week"] == 3

        single_draft_id, owner_apply_token = _verify_winter_revision_and_cancel(
            client, path, draft_id, job_id, mysql_engine, calendar_url, before.json(),
            official_rows, formal_before, owner_id, monkeypatch,
        )

        current_user = other_id
        assert client.get(job_url).status_code == 404
        assert client.post(f"{job_url}/cancel").status_code == 404
        assert client.get(draft_url).status_code == 404
        assert client.post(f"/api/ai-plan/drafts/{single_draft_id}/apply-preview", json={"activate": False}).status_code == 404
        assert client.post(
            f"/api/ai-plan/drafts/{single_draft_id}/apply",
            json={"activate": False, "approval_token": owner_apply_token},
        ).status_code == 404
        assert client.get(f"/api/ai-plan/drafts/{single_draft_id}/apply-receipt").status_code == 404
        assert client.get(f"{path}/timeline").status_code == 404
        empty_conversation = client.post(root, json={}).json()["id"]
        clarification = client.post(f"{root}/{empty_conversation}/messages", json=request).json()["response"]
        assert clarification["plan_needs_input"] and clarification["plan_job_id"] is None
        assert "周跑量" in clarification["answer"]


def _verify_winter_revision_and_cancel(
    client, path, base_draft, base_job, engine, calendar_url, calendar_before,
    official_rows, formal_before, owner_id, monkeypatch,
):
    weekly_text = "只修改下一周训练安排，周五固定休息，周日安排长距离。"
    quality_text = "只把 2027-01-06 的质量课改为长距离阈值训练。"
    calls = []
    release = Event()
    worker_finished = Event()
    cancel_this_attempt = True
    execute_job = ai_plan_service.execute_ai_plan_job

    def observe_worker(db, job_id, user_id):
        try:
            return execute_job(db, job_id, user_id)
        finally:
            worker_finished.set()

    def make_workout(day, main_type, km):
        return {
            "date": day, "main_type": main_type, "planned_distance_km": km,
            "planned_content": "合成测试课", "focus_note": "控制剂量，状态不佳时减少总量。", "target_pace_text": "",
            "structured_workout": {
                "name": f"合成 {main_type} 课",
                "steps": [{"kind": "RUN", "end": {"kind": "DISTANCE", "meters": int(km * 1000)},
                           "intensity_zone": "E" if main_type == "LSD" else main_type}],
            },
        }

    def scoped_provider(_system, prompt, weeks, *_args, **_kwargs):
        change = json.loads(prompt)["change"]
        calls.append(change)
        assert weeks == 1
        if cancel_this_attempt:
            assert release.wait(15)
        if change["session_index"] is not None:
            workouts = [make_workout("2027-01-06", "T1", 6)]
        else:
            workouts = [make_workout("2027-01-06", "I", 5), make_workout("2027-01-10", "LSD", 8)]
        return ai_plan_service.DeepSeekResult(content=json.dumps({"workouts": workouts}), finish_reason="stop")

    monkeypatch.setattr(ai_plan_service, "execute_ai_plan_job", observe_worker)
    monkeypatch.setattr(ai_plan_service, "call_deepseek", scoped_provider)

    def send(text_value, turn, conversation_path=path):
        response = client.post(f"{conversation_path}/messages", json={"client_turn_id": turn, "message": text_value})
        assert response.status_code == 200, response.text
        return response.json()["response"]

    def wait_status(job_id):
        until = monotonic() + 15
        while True:
            read = client.get(f"/api/ai-plan/jobs/{job_id}").json()
            if read["status"] not in {"pending", "running"}:
                return read
            assert monotonic() < until, read
            sleep(.05)

    def stored_rows(job_id):
        with Session(engine) as db:
            return [row for week in db.get(AIPlanJob, job_id).output_json["weeks"] for row in week["workouts"]]

    try:
        conversations = "/api/coach/conversations"
        second = client.post(conversations, json={}).json()["id"]
        start_together = Barrier(2, timeout=5)

        def submit_concurrently(text_value, turn, conversation_path):
            start_together.wait()
            return send(text_value, turn, conversation_path)["plan_job_id"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            primary = pool.submit(submit_concurrently, weekly_text, "cancel-revision-first", path)
            duplicate = pool.submit(submit_concurrently, f"草稿 #{base_draft} {weekly_text}",
                                    "parallel-same-edit", f"{conversations}/{second}")
            cancelled_id = primary.result(timeout=15)
            assert duplicate.result(timeout=15) == cancelled_id
        assert cancelled_id and cancelled_id != base_job
        until = monotonic() + 10
        while not calls:
            assert monotonic() < until
            sleep(.02)
        assert send(weekly_text, "same-revision-in-flight")["plan_job_id"] == cancelled_id
        assert send("取消生成", "gilo-cancel-revision")["plan_job_id"] == cancelled_id
        assert client.post(f"/api/ai-plan/jobs/{cancelled_id}/cancel").json()["status"] == "cancelled"
    finally:
        release.set()
        assert worker_finished.wait(15)
    cancelled = wait_status(cancelled_id)
    assert cancelled["status"] == "cancelled" and cancelled["draft_id"] is None
    assert client.get("/api/ai-plan/quota").json()["used_count"] == 1
    assert client.get(f"/api/ai-plan/drafts/{base_draft}").json()["is_current_version"]

    cancel_this_attempt = False
    weekly_id = send(weekly_text, "retry-weekly-revision")["plan_job_id"]
    assert weekly_id != cancelled_id
    weekly = wait_status(weekly_id)
    assert weekly["status"] == "success", weekly
    weekly_draft = weekly["draft_id"]
    assert send(weekly_text, "repeat-completed-weekly")["plan_job_id"] == weekly_id
    start, end = "2027-01-04", "2027-01-10"
    assert calls[0]["start_date"] == start and calls[0]["end_date"] == end
    assert [row for row in stored_rows(weekly_id) if not start <= row["date"] <= end] == [
        row for row in stored_rows(base_job) if not start <= row["date"] <= end
    ]
    assert any(row["date"] == end and row["main_type"] == "LSD" for row in stored_rows(weekly_id))

    # Issue a preview on v2 (weekly_draft) before revising to v3 (single_id)
    v2_preview = client.post(f"/api/ai-plan/drafts/{weekly_draft}/apply-preview", json={"activate": False})
    assert v2_preview.status_code == 200, v2_preview.text
    v2_token = v2_preview.json()["approval_token"]

    single_id = send(quality_text, "single-quality-edit")["plan_job_id"]
    single = wait_status(single_id)
    assert single["status"] == "success", single
    assert send(quality_text, "repeat-single-quality")["plan_job_id"] == single_id
    # New revision must not inherit parent draft's preview or receipt, and old token must fail everywhere
    with Session(engine) as db:
        single_job_input = db.get(AIPlanJob, single_id).input_json or {}
        assert "_apply_preview" not in single_job_input
        assert "_apply_receipt" not in single_job_input
    assert client.post(
        f"/api/ai-plan/drafts/{weekly_draft}/apply",
        json={"activate": False, "approval_token": v2_token},
    ).status_code == 409
    assert client.post(
        f"/api/ai-plan/drafts/{single['draft_id']}/apply",
        json={"activate": False, "approval_token": v2_token},
    ).status_code == 409
    day = "2027-01-06"
    assert [row for row in stored_rows(single_id) if row["date"] != day] == [
        row for row in stored_rows(weekly_id) if row["date"] != day
    ]
    assert [row["main_type"] for row in stored_rows(single_id) if row["date"] == day] == ["T1"]
    detail = client.get(f"/api/ai-plan/drafts/{single['draft_id']}").json()
    assert detail["status"] == "draft" and detail["is_current_version"]
    assert [version["draft_id"] for version in detail["versions"]] == [single["draft_id"], weekly_draft, base_draft]
    assert [version["number"] for version in detail["versions"]] == [3, 2, 1]
    assert [version["parent_draft_id"] for version in detail["versions"]] == [weekly_draft, base_draft, None]
    assert detail["versions"][0]["changed_workout_count"] == 1
    assert client.get(f"/api/ai-plan/drafts/{base_draft}").json()["is_current_version"] is False
    assert client.post(f"/api/ai-plan/drafts/{base_draft}/apply", json={"activate": False}).status_code == 409
    assert client.post(f"/api/ai-plan/jobs/{single_id}/cancel").json()["status"] == "success"
    assert len(calls) == 3

    dispatched = []
    monkeypatch.setattr(ai_plan_service, "background_runner", lambda *args: dispatched.append(args))
    queued_id = send("只改第 3 周训练安排，降低周跑量。", "cancel-queued-revision")["plan_job_id"]
    assert dispatched == [(queued_id, owner_id)]
    assert client.get(f"/api/ai-plan/jobs/{queued_id}").json()["status"] == "pending"
    queued_cancelled = client.post(f"/api/ai-plan/jobs/{queued_id}/cancel")
    assert queued_cancelled.json()["status"] == "cancelled"
    with Session(engine) as db:
        assert execute_job(db, queued_id, owner_id) is None
    assert client.get(f"/api/ai-plan/jobs/{queued_id}").json()["draft_id"] is None
    assert official_rows() == formal_before
    assert client.get(calendar_url).json() == calendar_before
    assert client.get("/api/ai-plan/quota").json()["used_count"] == 3

    owner_apply_token = _verify_application(
        client, single["draft_id"], base_draft, calendar_url, calendar_before, engine, single_id, owner_id,
        official_rows, formal_before, monkeypatch,
    )
    return single["draft_id"], owner_apply_token


def _verify_application(
    client, draft_id, old_draft, old_calendar_url, calendar_before, engine, job_id, owner_id,
    official_rows, formal_before, monkeypatch,
):
    base = f"/api/ai-plan/drafts/{draft_id}"
    assert client.post(f"/api/ai-plan/drafts/{old_draft}/apply-preview", json={"activate": False}).status_code == 409
    assert client.post(base + "/apply", json={"activate": False}).status_code == 409
    issued = client.post(base + "/apply-preview", json={"activate": False})
    assert issued.status_code == 200, issued.text
    assert issued.headers.get("cache-control") == "no-store"
    preview = issued.json()
    assert preview["version"] == 3 and preview["draft_id"] == draft_id
    receipt_check = client.get(base + "/apply-receipt")
    assert receipt_check.headers.get("cache-control") == "no-store"
    assert receipt_check.json() is None
    assert client.post(base + "/apply", json={"activate": True, "approval_token": preview["approval_token"]}).status_code == 409

    # Mutating draft workout content invalidates the old preview token
    with Session(engine) as db:
        first_workout = db.scalars(
            select(AIPlanDraftWorkout).where(AIPlanDraftWorkout.draft_id == draft_id).order_by(AIPlanDraftWorkout.sort_order)
        ).first()
        original_content = first_workout.planned_content
        first_workout.planned_content = original_content + "（临时变动）"
        db.commit()
    try:
        assert client.post(base + "/apply", json={"activate": False, "approval_token": preview["approval_token"]}).status_code == 409
        assert official_rows() == formal_before
    finally:
        with Session(engine) as db:
            first_workout = db.scalars(
                select(AIPlanDraftWorkout).where(AIPlanDraftWorkout.draft_id == draft_id).order_by(AIPlanDraftWorkout.sort_order)
            ).first()
            first_workout.planned_content = original_content
            db.commit()

    # Changing rule evaluation result invalidates the old preview token
    real_validation = ai_plan_service._application_validation

    def changed_rule_validation(db, draft):
        result = real_validation(db, draft)
        return result.model_copy(update={"facts_hash": "changed-" + str(result.facts_hash)})

    monkeypatch.setattr(ai_plan_service, "_application_validation", changed_rule_validation)
    try:
        assert client.post(base + "/apply", json={"activate": False, "approval_token": preview["approval_token"]}).status_code == 409
        assert official_rows() == formal_before
    finally:
        monkeypatch.setattr(ai_plan_service, "_application_validation", real_validation)

    # Expired token is rejected
    with Session(engine) as db:
        job = db.get(AIPlanJob, job_id)
        metadata = job.input_json
        job.input_json = {**metadata, "_apply_preview": {**metadata["_apply_preview"], "expires_at": "2000-01-01T00:00:00+00:00"}}
        db.commit()
    assert client.post(base + "/apply", json={"activate": False, "approval_token": preview["approval_token"]}).status_code == 409
    assert client.get(old_calendar_url).json() == calendar_before
    assert official_rows() == formal_before

    draft_detail = client.get(base).json()
    issued = client.post(base + "/apply-preview", json={"activate": False})
    assert issued.status_code == 200, issued.text
    preview = issued.json()
    payload = {"activate": False, "approval_token": preview["approval_token"]}
    barrier = Barrier(2, timeout=5)

    def confirm():
        barrier.wait()
        return client.post(base + "/apply?confirm_high=true", json=payload)

    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [pool.submit(confirm), pool.submit(confirm)]
        responses = [future.result(timeout=15) for future in requests]
    assert [response.status_code for response in responses] == [200, 200], [response.text for response in responses]
    receipt = responses[0].json()
    assert responses[1].json() == receipt == client.get(base + "/apply-receipt").json()
    # Different token after application is rejected
    assert client.post(base + "/apply?confirm_high=true", json={"activate": False, "approval_token": "x" * 43}).status_code == 409
    assert receipt["workout_count"] == preview["workout_count"]
    assert not receipt["activated"] and receipt["calendar_month"] == "2026-12"

    # Full calendar readback across all plan months matches draft workouts verbatim
    expected_sessions = sorted(
        (
            row["workout_date"],
            row["planned_content"],
            float(row["planned_distance_km"]) if row["planned_distance_km"] is not None else None,
        )
        for row in draft_detail["workouts"]
    )
    calendar_sessions = []
    for month_str in ("2026-12", "2027-01", "2027-02"):
        cal = client.get(f"/api/training-calendar?month={month_str}&cycle_id={receipt['cycle_id']}")
        assert cal.status_code == 200, cal.text
        for day in cal.json()["days"]:
            for session in day["sessions"]:
                calendar_sessions.append((
                    day["date"],
                    session["planned_content"],
                    float(session["planned_distance_km"]) if session["planned_distance_km"] is not None else None,
                ))
    assert sorted(calendar_sessions) == expected_sessions

    expected_db_rows = sorted(
        (
            row["workout_date"],
            row["planned_content"],
            float(row["planned_distance_km"]) if row["planned_distance_km"] is not None else None,
            row["main_type_raw"],
        )
        for row in draft_detail["workouts"]
    )
    with Session(engine) as db:
        assert len(db.scalars(select(TrainingCycle).where(TrainingCycle.user_id == owner_id)).all()) == 2
        saved_rows = db.scalars(
            select(PlannedWorkout).where(PlannedWorkout.user_id == owner_id, PlannedWorkout.cycle_id == receipt["cycle_id"])
        ).all()
        assert sorted(
            (
                row.workout_date.isoformat(),
                row.planned_content,
                float(row.planned_distance_km) if row.planned_distance_km is not None else None,
                row.main_type_raw,
            )
            for row in saved_rows
        ) == expected_db_rows
    assert client.get(old_calendar_url).json() == calendar_before
    return preview["approval_token"]
