from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from planner_core.config import get_settings
from planner_core.database.models import (
    ExternalAccountConnection, ExternalActivity, ExternalSyncJob, GiloAutomationPreference,
    PlannedWorkout, TrainingBlock, TrainingCycle, UserAccount, WorkoutLog,
)
from server.api.deps import get_current_user, get_db
from server.api.routes import coach
from server.common.exceptions import AppError, app_error_handler
from server.services import gilo_automation as gilo
from server.services import training_plan_write_service as plan
from tests.test_agent_training_integration import make_database


@pytest.fixture
def lab(monkeypatch, tmp_path):
    monkeypatch.setenv("GILO_PLAN_ACTIONS_ENABLED", "true")
    monkeypatch.setenv("GILO_POST_RUN_ENABLED", "true")
    get_settings.cache_clear()
    engine, factory = make_database("sqlite:///" + (tmp_path / "gilo.db").as_posix())
    day = plan.today() + timedelta(days=1)
    with factory.begin() as db:
        cycle = TrainingCycle(user_id=901, active_user_id=901, status="active", name="synthetic",
                              start_date=day - timedelta(days=2), end_date=day + timedelta(days=6))
        db.add(cycle)
        db.flush()
        cycle_id = cycle.id
        db.add(TrainingBlock(user_id=901, cycle_id=cycle.id, block_name="synthetic", sort_order=1,
                             block_type="week", start_date=cycle.start_date, end_date=cycle.end_date))
    yield factory, day, cycle_id
    engine.dispose()
    get_settings.cache_clear()


def grant(db, day, cycle, mode):
    gilo.configure(db, 901, gilo.PermissionsInput(plan_mode=mode, cycle_id=cycle,
        expected_grant_version=gilo.capabilities(db, 901)["grant_version"],
        through_date=day + timedelta(days=3), allow_create=True, allow_update=True,
        max_operations=3, confirm_plan_scope=True))


def payload(day, execution, key="gilo-test-request", slots=(1,)):
    return gilo.ActionInput(execution=execution, client_request_id=key, operations=[
        {"operation": "CREATE", "date": day, "session_index": slot, "title": "轻松跑", "training_type": "easy", "distance_km": "8"}
        for slot in slots
    ])


def test_gilo_http_execution_defaults_off_then_persists_and_replays(lab):
    factory, day, cycle = lab
    app = FastAPI()
    app.include_router(coach.router, prefix="/api")
    app.add_exception_handler(AppError, app_error_handler)

    def session():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = session
    app.dependency_overrides[get_current_user] = lambda: UserAccount(id=901)
    client = TestClient(app)
    url = "/api/coach/plan-actions"
    body = payload(day, "EXECUTE").model_dump(mode="json")
    assert client.post(url, json=body).status_code == 409
    response = client.put("/api/coach/automation", json={
        "plan_mode": "DIRECT_WRITE", "cycle_id": cycle, "through_date": day.isoformat(),
        "allow_create": True, "confirm_plan_scope": True, "expected_grant_version": 0,
    })
    assert response.status_code == 200
    assert not response.json()["allow_update"]
    assert client.post(url, json=body).status_code == 409
    preview = client.post(url, json={**body, "execution": "PREVIEW"}).json()
    assert preview["state"] == "PREVIEW"
    body.update(preview_ref=preview["preview_ref"], content_hash=preview["content_hash"])
    receipts = [client.post(url, json=body).json() for _ in range(2)]
    assert receipts[0] == receipts[1]
    assert receipts[0]["state"] == "APPLIED" and receipts[0]["result"]["verified"]
    assert receipts[0]["preview"]["source"] == "GILO"
    assert receipts[0]["result"]["workouts"][0]["date"] == day.isoformat()
    assert client.get("/api/coach/plan-actions/calendar", params={"day": day.isoformat()}).json()[0]["title"] == "轻松跑"
    assert client.put("/api/coach/automation", json={"plan_mode": "DISABLED", "expected_grant_version": 1}).status_code == 200
    assert client.put("/api/coach/automation", json={
        "plan_mode": "DIRECT_WRITE", "cycle_id": cycle, "through_date": day.isoformat(),
        "allow_create": True, "confirm_plan_scope": True, "expected_grant_version": 1,
    }).status_code == 409
    assert client.post(url, json=body).status_code == 409


def test_direct_preview_binds_original_cycle_after_reauthorization(lab):
    factory, day, cycle = lab
    with factory.begin() as db:
        grant(db, day, cycle, "DIRECT_WRITE")
        preview = gilo.actions(db, 901, payload(day, "PREVIEW"))
        assert not plan.recent_proposals(db, 901)
        old = db.get(TrainingCycle, cycle)
        old.status, old.active_user_id = "archived", None
        db.flush()
        new = TrainingCycle(user_id=901, active_user_id=901, status="active", name="replacement",
                            start_date=old.start_date, end_date=old.end_date)
        db.add(new)
        db.flush()
        db.add(TrainingBlock(user_id=901, cycle_id=new.id, block_name="replacement", sort_order=1,
                             block_type="week", start_date=new.start_date, end_date=new.end_date))
        grant(db, day, new.id, "DIRECT_WRITE")
        with pytest.raises(AppError, match="GILO_PREVIEW_CHANGED"):
            gilo.actions(db, 901, execution(day, preview))
        assert not list(db.scalars(select(PlannedWorkout)))


def execution(day, preview):
    return gilo.ActionInput(**payload(day, "EXECUTE").model_dump(exclude_unset=True),
                            preview_ref=preview["preview_ref"], content_hash=preview["content_hash"])


def test_direct_preview_expiry_owner_content_and_request_binding(lab):
    factory, day, cycle = lab
    with factory.begin() as db:
        grant(db, day, cycle, "DIRECT_WRITE")
        preview = gilo.actions(db, 901, payload(day, "PREVIEW"))
        changed = execution(day, preview)
        changed.operations[0].title = "changed"
        for invalid in (changed, execution(day, preview).model_copy(update={"client_request_id": "changed-id"}),
                        execution(day, preview).model_copy(update={"content_hash": "0" * 64})):
            with pytest.raises(AppError):
                gilo.actions(db, 901, invalid)
        with pytest.raises(AppError):
            gilo.actions(db, 902, execution(day, preview))
        row = plan._proposal(db, 901, preview["preview_ref"])
        row.expires_at = plan.now() - timedelta(seconds=1)
        db.flush()
        with pytest.raises(AppError, match="GILO_PREVIEW_INVALID"):
            gilo.actions(db, 901, execution(day, preview))
        assert not list(db.scalars(select(PlannedWorkout)))


def test_direct_preview_rejects_extra_guidance_and_missing_distance(lab):
    factory, day, cycle = lab
    with factory.begin() as db:
        grant(db, day, cycle, "DIRECT_WRITE")
        for key in ("training_purpose", "fallback_plan", "execution_notes", "pace_text", "distance_km"):
            request = payload(day, "PREVIEW")
            setattr(request.operations[0], key, None if key == "distance_km" else "threshold")
            with pytest.raises(AppError, match="GILO_DIRECT_REQUIRES_SIMPLE_SINGLE_WORKOUT"):
                gilo.actions(db, 901, request)


def test_gilo_approval_isolated_and_batch_replay_after_readback(lab):
    factory, day, cycle = lab
    with factory.begin() as db:
        grant(db, day, cycle, "REQUIRE_APPROVAL")
        batch = payload(day, "PROPOSE", slots=(1, 2))
        batch.operations[1].title = "下午恢复跑"
        batch.operations[1].pace_text = "5:00/km"
        draft = gilo.actions(db, 901, batch)
        assert draft["state"] == "PENDING"
        assert not list(db.scalars(select(PlannedWorkout)))
        args = draft["proposal_ref"], draft["content_hash"]
        with pytest.raises(AppError):
            plan.approve(db, 901, *args)
        with pytest.raises(AppError):
            gilo.confirm(db, 902, *args)
        with pytest.raises(AppError):
            gilo.confirm(db, 901, args[0], "0" * 64)
        receipt = gilo.confirm(db, 901, *args)
        assert receipt["state"] == "APPLIED"
        assert len(receipt["result"]["workouts"]) == 2
        from types import SimpleNamespace
        from server.agent.tools.planning_tools import GetTodayWorkoutTool, WorkoutDateInput
        from server.agent.tools.dependencies import CoachAgentToolDependencies
        from server.agent.professional_training_analysis import render_plan_fact
        tool = GetTodayWorkoutTool(CoachAgentToolDependencies(db, None, None))
        read = tool.execute(WorkoutDateInput(target_date=day), SimpleNamespace(user_id=901))
        answer = render_plan_fact(SimpleNamespace(today_workout=read.model_dump(mode="json"),
                                                   analysis_profile={"start_date": day.isoformat()}))
        assert "第 1 堂：轻松跑" in answer
        assert "第 2 堂：下午恢复跑；8.00 km；5:00/km" in answer
        assert gilo.confirm(db, 901, *args) == receipt
        grant(db, day, cycle, "REQUIRE_APPROVAL")
        with pytest.raises(AppError, match="GILO_GRANT_CHANGED"):
            gilo.confirm(db, 901, *args)


def test_gilo_expiry_and_direct_intensity_rules(lab):
    factory, day, cycle = lab
    with factory.begin() as db:
        grant(db, day, cycle, "DIRECT_WRITE")
        with pytest.raises(AppError, match="GILO_DIRECT_REQUIRES_SIMPLE_SINGLE_WORKOUT"):
            gilo.actions(db, 901, payload(day, "EXECUTE", slots=(1, 2)))
        with pytest.raises(AppError, match="GILO_DATE_OUTSIDE_SCOPE"):
            gilo.actions(db, 901, payload(day + timedelta(days=4), "EXECUTE"))
        db.get(GiloAutomationPreference, 901).expires_at = plan.now() - timedelta(seconds=1)
        db.flush()
        with pytest.raises(AppError, match="GILO_AUTHORIZATION_REQUIRED"):
            gilo.actions(db, 901, payload(day, "EXECUTE"))


def test_command_is_a_read_only_resolution_and_cannot_guess_doubles(lab):
    factory, day, cycle = lab
    with factory.begin() as db:
        grant(db, day, cycle, "REQUIRE_APPROVAL")
        with pytest.raises(AppError):
            gilo.resolve_command(db, 901, "明天改为8公里恢复跑怎么样？")
        resolved = gilo.resolve_command(db, 901, "新增明天：8公里恢复跑")
        assert resolved.date == day and resolved.operation == "CREATE"
        assert not list(db.scalars(select(PlannedWorkout)))
        draft = gilo.actions(db, 901, payload(day, "PROPOSE", slots=(1, 2)))
        gilo.confirm(db, 901, draft["proposal_ref"], draft["content_hash"])
        with pytest.raises(AppError):
            gilo.resolve_command(db, 901, "把明天改为8公里恢复跑")
        resolved = gilo.resolve_command(db, 901, "把明天第2堂改为8公里恢复跑")
        assert resolved.operation == "UPDATE" and resolved.expected_version == 1 and resolved.session_index == 2


def test_gilo_cannot_apply_an_approval_after_training_is_recorded(lab):
    factory, day, cycle = lab
    with factory.begin() as db:
        grant(db, day, cycle, "REQUIRE_APPROVAL")
        draft = gilo.actions(db, 901, payload(day, "PROPOSE"))
        gilo.confirm(db, 901, draft["proposal_ref"], draft["content_hash"])
        update = gilo.resolve_command(db, 901, "把明天第1堂改为7公里恢复跑")
        proposal = gilo.actions(db, 901, gilo.ActionInput(
            execution="PROPOSE", client_request_id="gilo-update-test", operations=[update]))
        db.add(WorkoutLog(user_id=901, cycle_id=cycle, planned_workout_id=update.workout_id,
            activity_date=day, actual_distance_km=8, workout_type="easy", status_normalized="completed_normal"))
        db.flush()
        with pytest.raises(AppError, match="LOG_ASSOCIATED"):
            gilo.confirm(db, 901, proposal["proposal_ref"], proposal["content_hash"])
        assert db.get(PlannedWorkout, update.workout_id).plan_version == 1


def test_post_run_requires_opt_in_commit_and_ownership_updates_one_card(lab):
    factory, day, _ = lab
    with factory.begin() as db:
        assert gilo.post_run_cards(db, 901) == []
        gilo.configure_reviews(db, 901, True)
        conn = ExternalAccountConnection(user_id=901)
        db.add(conn)
        db.flush()
        job = ExternalSyncJob(user_id=901, connection_id=conn.id, sync_mode="recent")
        log = WorkoutLog(user_id=901, activity_date=day - timedelta(days=1), actual_distance_km=8,
                         workout_type="easy", status_normalized="completed_normal")
        db.add_all([job, log])
        db.flush()
        start = plan.now()
        for i in range(2):
            db.add(ExternalActivity(user_id=901, connection_id=conn.id, sync_job_id=job.id,
                external_activity_id=f"synthetic-{i}", connector_version="test", activity_type="outdoor_running",
                start_time_local=start, start_time_utc=start, activity_date=log.activity_date,
                apply_status="log_created", workout_log_id=log.id))
        db.flush()
        assert gilo.post_run_cards(db, 901) == []
        job.status, job.is_committed = "succeeded", True
        db.flush()
        assert len(gilo.post_run_cards(db, 901)) == 1
        assert gilo.post_run_cards(db, 902) == []
        from planner_core.database.models import WorkoutLogExternalActivity
        from server.services.garmin_sync_service import _match_and_apply
        for activity in db.scalars(select(ExternalActivity).where(ExternalActivity.workout_log_id == log.id)):
            db.add(WorkoutLogExternalActivity(user_id=901, external_activity_id=activity.id, workout_log_id=log.id))
            db.flush()
            _match_and_apply(db, job, activity)
            assert activity.apply_status == "linked_existing"
        db.flush()
        assert len(gilo.post_run_cards(db, 901)) == 1
        log.actual_distance_km = 9
        db.flush()
        assert gilo.post_run_cards(db, 901)[0]["distance_km"] == 9
        gilo.configure_reviews(db, 901, False)
        assert gilo.post_run_cards(db, 901) == []
