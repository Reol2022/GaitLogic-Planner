from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from planner_core.config import get_settings
from planner_core.database.models import McpOAuthGrant, PlannedWorkout, ScheduledTemplateSource, TrainingBlock, TrainingCycle, UserAccount, WorkoutLog, WorkoutTemplate
from planner_core.enums import WorkoutStatusNormalized
from server.api.deps import get_db
from server.api.routes import planned_workouts
from server.common.exceptions import AppError, app_error_handler
from server.mcp.catalog import CHANGESET_SCOPE
from server.mcp.http import McpHttpDependencies, create_mcp_http_app
from server.schemas.plan_changes import PlanChanges
from server.services import plan_changes_service as m, training_plan_write_service as p
from tests.test_mcp_training_plan_write import lab, _headers, _request  # noqa: F401


@pytest.fixture
def lab22(lab, monkeypatch):
    _, _, settings, *_ = lab
    for flag in ("MCP_TRAINING_MANAGEMENT_ENABLED", "MCP_TRAINING_MANAGEMENT_WRITE_ENABLED", "MCP_PLAN_CHANGESET_ENABLED"):
        monkeypatch.setenv(flag, "true")
    get_settings.cache_clear()
    yield settings.model_copy(update={"mcp_training_management_enabled": True, "mcp_training_management_write_enabled": True,
                                      "mcp_plan_changes_enabled": True})


def draft(start, end):
    return dict(operation="CREATE_CYCLE", key="@build", name="Synthetic 12 week plan", start=start, end=end,
                race="Synthetic race", race_date=end, target_result="01:28:00")


def phase(start, end):
    return dict(operation="CREATE_PHASE", key="@base", cycle="@build", name="Synthetic base", start=start, end=end)


def put(day, phase="@base", session=1, **opts):
    return dict(operation="CREATE_WORKOUT", phase=phase, workout=dict(operation="CREATE", date=day,
                session_index=session, title="Synthetic run", training_type="easy", **opts))


def req(*ops, key="synthetic-request"):
    return PlanChanges.model_validate({"client_request_id": key, "operations": ops})


def approve(db, uid, proposal):
    return p.approve(db, uid, proposal["proposal_ref"], proposal["content_hash"], preview_contract=m.CONTRACT)


def apply(db, uid, proposal):
    return p.apply(db, uid, proposal["proposal_ref"], proposal["content_hash"], changes_allowed=True)


def test_real_http_twelve_weeks_with_forward_refs_and_template(lab, lab22):
    _, factory, _, day, uid, tokens, legacy = lab
    start = day+timedelta(days=8)
    end = start+timedelta(days=83)
    specification = {"name": "Synthetic tempo", "steps": [{"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 4000}}]}
    t = dict(operation="CREATE_TEMPLATE", key="@tempo", content={"training_type": "tempo",
             "scope": "MAIN_SET_ONLY", "specification": specification})
    scheduled = dict(operation="SCHEDULE_TEMPLATE", phase="@base", template="@tempo", revision=1, day=start, session=2)
    workouts = [put(start+timedelta(days=i), distance_km="5.00") for i in range(84)]
    body = req(scheduled, *workouts, phase(start, end), t, draft(start, end)).model_dump(mode="json")
    rest = FastAPI()
    rest.add_exception_handler(AppError, app_error_handler)
    rest.include_router(planned_workouts.router, prefix="/api")

    def test_db():
        with factory() as db:
            yield db

    rest.dependency_overrides[get_db] = test_db
    deps = McpHttpDependencies(settings=lab22, session_factory=factory)
    with TestClient(create_mcp_http_app(dependencies=deps)) as mcp, TestClient(rest) as web:
        def call(name, arguments, token="changes"):
            return _request(mcp, _headers(tokens[token]), "tools/call", {"name": name, "arguments": arguments})["result"]

        definitions = _request(mcp, _headers(tokens["changes"]), "tools/list", {})["result"]["tools"]
        assert "propose_training_plan_changes" in {tool["name"] for tool in definitions}
        denied = mcp.post("/mcp", headers=_headers(tokens["management"]), json={"jsonrpc": "2.0", "id": 5,
            "method": "tools/call", "params": {"name": "propose_training_plan_changes", "arguments": {"request": body}}})
        assert denied.status_code == 403 and CHANGESET_SCOPE in denied.headers["WWW-Authenticate"]
        tool = "propose_training_plan_changes"
        staged = call(tool, {"request": body})["structuredContent"]
        assert call(tool, {"request": body})["structuredContent"]["proposal_ref"] == staged["proposal_ref"]
        entries = staged["preview"]["entries"]
        assert len(entries) == 88
        assert [e["operation"] for e in entries].index("CREATE_CYCLE") < [e["operation"] for e in entries].index("SCHEDULE_TEMPLATE")
        args = {k: staged[k] for k in ("proposal_ref", "content_hash")}
        assert "USER_APPROVAL_REQUIRED" in str(call("apply_training_plan", args))
        with factory() as db:
            assert db.scalar(select(func.count()).select_from(TrainingCycle)) == 1
            assert db.get(PlannedWorkout, legacy).planned_content == "旧格式轻松跑"
        url = f'/api/training-plan-write/proposals/{args["proposal_ref"]}/approve'
        web_headers = {"Authorization": "Bearer " + tokens["web"]}
        assert web.post(url, headers=web_headers, json={"content_hash": args["content_hash"]}).status_code == 409
        assert web.post(url, headers=web_headers, json={"content_hash": args["content_hash"],
                        "preview_contract": m.CONTRACT}).json()["state"] == "APPROVED"
        assert "PLAN_CHANGESET_SCOPE_REQUIRED" in str(call("apply_training_plan", args, "management"))
        applied = call("apply_training_plan", args)["structuredContent"]
        assert applied["state"] == "APPLIED", applied["result"]
        assert call("apply_training_plan", args)["structuredContent"] == applied
        assert len(staged["preview"]["impact"]["weekly"]) in {12, 13}
        assert staged["preview"]["impact"]["weekly"][0]["after"]["quality_run_distance_km"] == {"kind": "EXACT", "value": 4.0}
        with factory() as db:
            cycle = db.scalar(select(TrainingCycle).where(TrainingCycle.name == "Synthetic 12 week plan"))
            assert not cycle.active_user_id and cycle.status.value == "draft"
            assert db.scalar(select(func.count()).select_from(PlannedWorkout).where(PlannedWorkout.cycle_id == cycle.id)) == 85
            planned = p.query_plan(db, uid, start, start, cycle.id)["days"][0]["workouts"]
            assert len(planned) == 2
            assert planned[1]["structured_workout"]["steps"][0]["end"]["meters"] == 4000
            assert db.get(ScheduledTemplateSource, planned[1]["workout_id"]).template_revision == 1
            existing = db.scalar(select(TrainingCycle).where(TrainingCycle.active_user_id == uid))
            assert existing.id != cycle.id
        with factory.begin() as db:
            db.scalar(select(McpOAuthGrant).where(McpOAuthGrant.user_id == uid)).revoked_at = p.now()
        res = mcp.post("/mcp", headers=_headers(tokens["changes"]), json={"jsonrpc": "2.0", "id": 9,
            "method": "tools/list", "params": {}})
        assert res.status_code == 401


def test_move_cancel_stale_and_history(lab, lab22):
    _, factory, _, day, uid, _, legacy = lab
    with factory.begin() as db:
        w = db.get(PlannedWorkout, legacy)
        source_id, block, cycle = w.id, w.block_id, w.cycle_id
        request = req(put(day, block, session=2, distance_km="6.00"))
        created = m.propose(db, uid, request)
        approve(db, uid, created)
        receipt = apply(db, uid, created)
        assert receipt["state"] == "APPLIED"
        two = receipt["result"]["operations"][0]["id"]
    move = dict(operation="MOVE_WORKOUT", workout_id=source_id, revision=1, from_day=day+timedelta(days=1),
                phase=block, day=day, session=1)
    cancel = dict(operation="CANCEL_WORKOUT", workout_id=two, revision=1, from_day=day, reason="Synthetic rest")
    with factory.begin() as db:
        stranger = db.scalar(select(UserAccount.id).where(UserAccount.id != uid))
        with pytest.raises(AppError, match="RESOURCE_UNAVAILABLE"):
            m.propose(db, stranger, req(move, key="cross-user-move"))
        proposal = m.propose(db, uid, req(move, cancel, key="move-cancel"))
        previews = proposal["preview"]["entries"]
        assert previews[0]["before"]["workout_date"] != previews[0]["after"]["workout_date"]
        assert previews[1]["cancellation_reason"] == "Synthetic rest"
        approve(db, uid, proposal)
        applied = apply(db, uid, proposal)
        assert applied["state"] == "APPLIED"
        assert db.get(PlannedWorkout, two).lifecycle_status.value == "superseded"
        assert db.get(PlannedWorkout, source_id).planned_content == "旧格式轻松跑"
        assert [w["workout_id"] for w in p.query_plan(db, uid, day, day, cycle)["days"][0]["workouts"]] == [source_id]
        new_cancel = {**cancel, "workout_id": source_id, "revision": 2}
        staged = m.propose(db, uid, req(new_cancel, key="stale-cancel"))
        approve(db, uid, staged)
    with factory.begin() as db:
        db.add(WorkoutLog(user_id=uid, cycle_id=cycle, planned_workout_id=source_id,
                          activity_date=day, status_normalized=WorkoutStatusNormalized.completed_normal))
    with factory.begin() as db:
        refused = apply(db, uid, staged)
        assert refused["state"] == "CONFLICT"
        assert db.get(PlannedWorkout, source_id).lifecycle_status.value == "planned"


def test_cycles_invalid_refs_bounds_and_savepoint_rollback(lab, lab22, monkeypatch):
    _, factory, _, day, uid, _, legacy = lab
    start = day+timedelta(days=10)
    finish = start+timedelta(days=15)
    with factory.begin() as db:
        w = db.get(PlannedWorkout, legacy)
        cycle = db.get(TrainingCycle, w.cycle_id)
        block = db.get(TrainingBlock, w.block_id)
        resize = dict(operation="RESIZE_CYCLE", cycle=cycle.id, revision=m.revision("cycle", cycle), end=day+timedelta(days=8))
        adjust = dict(operation="UPDATE_PHASE", phase=block.id, revision=m.revision("phase", block),
                      start=block.start_date, end=resize["end"], name=block.block_name)
        with pytest.raises(AppError, match="INVALID_LOCAL_REFERENCE"):
            m.propose(db, uid, req(phase(start, finish)))
        with pytest.raises(AppError, match="CYCLE_OVERLAP_KEEP_EXISTING"):
            m.propose(db, uid, req(draft(day, finish)))
        with pytest.raises(AppError, match="DUPLICATE_LOCAL_REFERENCE"):
            m.propose(db, uid, req(draft(start, finish), draft(start, finish)))
        with pytest.raises(AppError, match="PHASE_OUTSIDE_CYCLE"):
            m.propose(db, uid, req({**resize, "end": day}))
        extended = m.propose(db, uid, req(resize, adjust, key="resize-extend"))
        approve(db, uid, extended)
        assert apply(db, uid, extended)["state"] == "APPLIED"
        assert db.get(TrainingBlock, block.id).end_date == resize["end"]
        resized = dict(resize, revision=m.revision("cycle", cycle), end=day+timedelta(days=4))
        adjusted = dict(adjust, revision=m.revision("phase", block), end=resized["end"])
        cut = m.propose(db, uid, req(resized, adjusted, key="resize-close"))
        approve(db, uid, cut)
        assert apply(db, uid, cut)["state"] == "APPLIED"
        assert db.get(TrainingCycle, cycle.id).end_date == resized["end"]
        staged = m.propose(db, uid, req(draft(start, finish), phase(start, finish),
                          put(start, distance_km=5), key="rollback-mixed"))
        approve(db, uid, staged)
    def fail_after_all(db, **kwargs):
        assert db.scalar(select(func.count()).select_from(TrainingCycle)) == 2
        assert db.scalar(select(func.count()).select_from(PlannedWorkout)) == 2
        raise p.conflict("SYNTHETIC_LATE_FAILURE")
    monkeypatch.setattr(p, "mark_stale_for_context", fail_after_all)
    with factory.begin() as db:
        assert apply(db, uid, staged)["result"]["code"] == "SYNTHETIC_LATE_FAILURE"
        assert db.scalar(select(func.count()).select_from(TrainingCycle)) == 1
        assert db.scalar(select(func.count()).select_from(TrainingBlock)) == 1
        assert db.scalar(select(func.count()).select_from(PlannedWorkout)) == 1
        assert db.scalar(select(func.count()).select_from(WorkoutTemplate)) == 0


def test_archive_empty_phase_and_metric_distinctions(lab, lab22):
    _, factory, _, day, uid, _, _ = lab
    start, end = day+timedelta(days=18), day+timedelta(days=24)
    with factory.begin() as db:
        created = m.propose(db, uid, req(draft(start, end), phase(start, end)))
        approve(db, uid, created)
        phase_id = apply(db, uid, created)["result"]["operations"][1]["id"]
        b = db.get(TrainingBlock, phase_id)
        archive = dict(operation="ARCHIVE_PHASE", phase=phase_id, revision=m.revision("phase", b), reason="Synthetic archive")
        change = m.propose(db, uid, req(archive, key="archive-empty"))
        approve(db, uid, change)
        assert apply(db, uid, change)["state"] == "APPLIED"
        assert db.get(TrainingBlock, phase_id).archived
        assert db.get(TrainingBlock, phase_id).start_date == start
        with pytest.raises(AppError, match="PHASE_ARCHIVED"):
            m.propose(db, uid, req(put(start, phase_id), key="cannot-schedule"))
    known, duration = m._workout_metrics({"main_type_normalized": "easy", "planned_distance_km": "4.00",
        "structured_workout": {"name": "Synthetic", "steps": [{"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 4000}}]}})
    assert known == {"kind": "EXACT", "value": 4.0} and duration["kind"] == "UNKNOWN"
    known, duration = m._workout_metrics({"main_type_normalized": "easy", "planned_distance_km": "5.00"})
    assert known["kind"] == "ESTIMATED" and duration["kind"] == "UNKNOWN"


def test_phase_archive_mysql_additive_migration(lab):
    engine, _, _, _, _, _, _ = lab
    if engine.dialect.name != "mysql":
        pytest.skip("MySQL DDL only")
    from scripts.upgrade_plan_changes import upgrade
    with engine.begin() as db:
        db.exec_driver_sql("ALTER TABLE training_blocks DROP COLUMN archived")
        upgrade(db)
        upgrade(db)
        assert db.scalar(select(TrainingBlock.archived)) is False


def test_phase4_move_only_preserves_other_workout_and_prescription(lab,lab22):
    _,factory,_,day,uid,_,legacy=lab
    with factory.begin() as db:
        source=db.get(PlannedWorkout,legacy)
        block=source.block_id
        created=m.propose(db,uid,req(put(day,block,session=2,distance_km="6.00"),key="phase4-other-workout"))
        approve(db,uid,created)
        receipt=apply(db,uid,created)
        other_id=receipt["result"]["operations"][0]["id"]
    with factory.begin() as db:
        other=db.get(PlannedWorkout,other_id)
        before_other=m.snapshot("workout",other)
        before_source=m.snapshot("workout",db.get(PlannedWorkout,legacy))
        operation=dict(operation="MOVE_WORKOUT",workout_id=legacy,revision=1,
                       from_day=day+timedelta(days=1),phase=block,day=day,session=1)
        proposal=m.propose(db,uid,req(operation,key="phase4-single-move"))
        assert len(proposal["preview"]["entries"])==1
        approve(db,uid,proposal)
        result=apply(db,uid,proposal)
        assert result["state"]=="APPLIED"
        db.refresh(other)
        assert m.snapshot("workout",other)==before_other
        moved=m.snapshot("workout",db.get(PlannedWorkout,legacy))
        for key in ("planned_content","planned_distance_km","main_type_normalized","structured_workout","focus_note"):
            assert moved.get(key)==before_source.get(key)
