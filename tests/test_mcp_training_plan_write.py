"""Synthetic contract from OAuth-scoped MCP through the real calendar API."""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from threading import Event
import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateTable

from planner_core.config import Settings, get_settings
from planner_core.database.models import (
    Base, ExternalAccountConnection, ExternalActivity, ExternalActivityResolution, McpOAuthGrant, PlannedWorkout, TrainingBlock, TrainingCycle,
    DailyRecoveryCheckin, GarminSmartSyncState, McpExplicitSyncGrant, PaceProfile, PaceZone, ScheduledTemplateSource, TrainingPlanWritePolicy,
    TrainingPlanWriteProposal, TrainingRuleEvaluation, UserAccount, WorkoutLog, WorkoutLogExternalActivity, WorkoutTemplate,
)
from planner_core.enums import TrainingCycleStatus, WorkoutStatusNormalized
from scripts.upgrade_structured_workout import downgrade, upgrade
from scripts import upgrade_plan_write_policy
from server.api.deps import get_db
from server.api.routes import planned_workouts, training_calendar
from server.api.routes import mcp_oauth
from server.common.exceptions import AppError, ConflictError, app_error_handler
from server.domain.structured_workout import WorkoutSpecification
from server.mcp.catalog import CHANGESET_SCOPE, MANAGEMENT_SCOPE, PLAN_DIRECT_SCOPE, PLAN_WRITE_SCOPE
from server.mcp.http import McpHttpDependencies, create_mcp_http_app
from server.schemas.training_plan_write import SingleWorkoutOperation
from server.services import planned_workout_service
from server.services import training_plan_write_service as service
from server.services.auth_service import create_access_token, create_mcp_access_token
from tests.test_mcp_http import _headers, _request
from tests.test_coach_conversation_service import _compile_big_integer_as_integer  # noqa: F401


@pytest.fixture(params=["sqlite", "mysql"])
def lab(request, tmp_path, monkeypatch):
    mysql = request.param == "mysql"
    if mysql:
        raw = os.getenv("GAITLOGIC_PLAN_WRITE_TEST_DATABASE_URL")
        if not raw:
            pytest.skip("isolated MySQL URL not configured")
        url = make_url(raw)
        assert url.drivername == "mysql+pymysql" and url.host == "127.0.0.1"
        assert url.port == 33307 and re.fullmatch(r"gaitlogic_test_plan_write_[a-z0-9]+", url.database or "")
        engine = create_engine(url)
    else:
        engine = create_engine("sqlite:///" + (tmp_path / "plan.db").as_posix())
    models = (UserAccount, TrainingCycle, TrainingBlock, PlannedWorkout, WorkoutLog, TrainingRuleEvaluation,
              ExternalActivity, WorkoutLogExternalActivity, ExternalActivityResolution, McpOAuthGrant, TrainingPlanWriteProposal,
              TrainingPlanWritePolicy, WorkoutTemplate, ScheduledTemplateSource, PaceProfile, PaceZone,
              GarminSmartSyncState, DailyRecoveryCheckin, McpExplicitSyncGrant)
    tables = {model.__table__ for model in models}
    pending = list(tables)
    while pending:
        for fk in pending.pop().foreign_keys:
            if fk.column.table not in tables:
                tables.add(fk.column.table)
                pending.append(fk.column.table)
    with engine.begin() as connection:
        assert not inspect(connection).get_table_names(), "refusing to touch a non-empty test schema"
        if mysql:
            Base.metadata.create_all(connection, tables=list(tables))
        else:
            for table in Base.metadata.sorted_tables:
                if table in tables:
                    ddl = str(CreateTable(table).compile(dialect=engine.dialect)).replace(" ON UPDATE CURRENT_TIMESTAMP", "")
                    connection.exec_driver_sql(ddl)
    factory = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setenv("JWT_SECRET_KEY", "synthetic-plan-write-test-key")
    monkeypatch.setenv("MCP_TRAINING_PLAN_WRITE_ENABLED", "true")
    get_settings.cache_clear()
    settings = Settings(MCP_HTTP_ENABLED=True, MCP_OAUTH_ENABLED=True, MCP_TRAINING_PLAN_WRITE_ENABLED=True,
                        MCP_ALLOWED_HOSTS="testserver", MCP_ALLOWED_ORIGINS="https://mcp-client.example.test")
    run_day = service.today() + timedelta(days=1)
    with factory.begin() as db:
        owner = UserAccount(username="synthetic-plan-a", password_hash="unused", status="active")
        stranger = UserAccount(username="synthetic-plan-b", password_hash="unused", status="active")
        db.add_all([owner, stranger])
        db.flush()
        user_id = owner.id
        cycle = TrainingCycle(user_id=user_id, active_user_id=user_id, status=TrainingCycleStatus.active, name="synthetic",
                              start_date=run_day - timedelta(days=2), end_date=run_day + timedelta(days=6))
        db.add(cycle)
        db.flush()
        block = TrainingBlock(user_id=user_id, cycle_id=cycle.id, block_name="synthetic", sort_order=1,
                              start_date=cycle.start_date, end_date=cycle.end_date)
        db.add(block)
        db.flush()
        legacy = PlannedWorkout(user_id=user_id, cycle_id=cycle.id, block_id=block.id, workout_date=run_day + timedelta(days=1),
                                planned_content="旧格式轻松跑", sort_order=1)
        db.add(legacy)
        for user in (owner, stranger):
            db.add(McpOAuthGrant(user_id=user.id, client_id="synthetic",
                                 grant_id=f"synthetic-grant-{user.id}",
                                 resource_uri=get_settings().mcp_resource_uri or get_settings().mcp_public_base_url.rstrip("/") + "/mcp"))
        db.flush()
        tokens = {key: create_mcp_access_token(user, grant_id=f"synthetic-grant-{user.id}", scopes=scopes)
                  for key, user, scopes in [
                      ("owner", owner, ["mcp:read", PLAN_WRITE_SCOPE]),
                      ("management", owner, ["mcp:read", PLAN_WRITE_SCOPE, MANAGEMENT_SCOPE]),
                      ("changes", owner, ["mcp:read", PLAN_WRITE_SCOPE, MANAGEMENT_SCOPE, CHANGESET_SCOPE]),
                      ("read", owner, ["mcp:read"]),
                      ("direct", owner, ["mcp:read", PLAN_DIRECT_SCOPE]),
                      ("stranger", stranger, ["mcp:read", PLAN_WRITE_SCOPE]),
                  ]}
        tokens["web"] = create_access_token(owner)
        legacy_id = legacy.id
    try:
        yield engine, factory, settings, run_day, user_id, tokens, legacy_id
    finally:
        get_settings.cache_clear()
        if mysql:
            Base.metadata.drop_all(engine, tables=list(tables))
        engine.dispose()


def operation(day):
    return {"operation": "CREATE", "date": day.isoformat(), "session_index": 1,
            "title": "1600米法特莱克", "training_type": "mixed",
            "structured_workout": {"name": "1600米法特莱克", "steps": [
                {"kind": "WARMUP", "end": {"kind": "DISTANCE", "meters": 3000}},
                {"kind": "REPEAT", "iterations": 4, "steps": [
                    {"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 1600},
                     "target": {"kind": "PACE_RANGE", "fastest_seconds_per_km": 200, "slowest_seconds_per_km": 210}},
                    {"kind": "RECOVERY", "end": {"kind": "DISTANCE", "meters": 400},
                     "target": {"kind": "PACE_RANGE", "fastest_seconds_per_km": 275, "slowest_seconds_per_km": 290}},
                ]},
                {"kind": "COOLDOWN", "end": {"kind": "DISTANCE", "meters": 2000}},
            ]}}


def _repeat_op(day, session, count, meters, fastest, slowest, rest_seconds):
    run = {"kind": "RUN", "end": {"kind": "DISTANCE", "meters": meters},
           "target": {"kind": "PACE_RANGE", "fastest_seconds_per_km": fastest, "slowest_seconds_per_km": slowest}}
    recovery = {"kind": "RECOVERY", "end": {"kind": "TIME", "seconds": rest_seconds}}
    return {"operation": "CREATE", "date": day.isoformat(), "session_index": session,
            "title": f"Synthetic {count} x {meters}", "training_type": "interval_speed",
            "structured_workout": {"name": "Synthetic", "steps": [
                {"kind": "REPEAT", "iterations": count - 1, "steps": [run, recovery]}, run]}}


def _legacy_ai_week(factory, uid, legacy_id, monkeypatch, shape="complete"):
    """Copy production's schema shape and Thursday boundary, not its content."""
    from datetime import date

    first = date(2026, 12, 3)
    monkeypatch.setattr(service, "today", lambda: first - timedelta(days=1))
    with factory.begin() as db:
        anchor = db.get(PlannedWorkout, legacy_id)
        cycle = db.get(TrainingCycle, anchor.cycle_id)
        cycle.start_date = cycle.actual_start_date = first - timedelta(days=21)
        cycle.end_date = first + timedelta(days=24)
        block = db.get(TrainingBlock, anchor.block_id)
        block.start_date = block.end_date = None
        block.sort_order = 4
        if shape == "explicit_conflict":
            block.start_date, block.end_date = first + timedelta(days=1), first + timedelta(days=6)
        if shape == "one_null":
            block.end_date = first + timedelta(days=6)
        anchor.workout_date = first
        anchor.source_sheet = "AI_PLAN_DRAFT"
        anchor.plan_version = 2
        anchor.sort_order = 22  # old AI draft ordinals are plan-wide, unlike newly created slots
        anchor.focus_note = "Synthetic old pace and duration"
        for offset in range(1, 6 if shape == "incomplete" else 7):
            db.add(PlannedWorkout(user_id=uid, cycle_id=cycle.id, block_id=block.id,
                workout_date=first + timedelta(days=offset), planned_content="Synthetic week day",
                sort_order=offset, source_sheet="MANUAL" if shape == "mixed_source" and offset == 6 else "AI_PLAN_DRAFT"))
        if shape == "multiple_blocks":
            other = TrainingBlock(user_id=uid, cycle_id=cycle.id, block_name="second assignment", sort_order=5)
            db.add(other); db.flush()
            db.add(PlannedWorkout(user_id=uid, cycle_id=cycle.id, block_id=other.id, workout_date=first,
                                  session_index=3, planned_content="Synthetic conflicting assignment", sort_order=3))
    return first


def test_legacy_ai_week_proposal_approved_and_applied(lab, monkeypatch):
    _, factory, settings, _, uid, tokens, legacy_id = lab
    first = _legacy_ai_week(factory, uid, legacy_id, monkeypatch)
    args = {"client_request_id": "legacy-ai-week-synthetic", "operations": [
        {"operation": "CREATE", "date": first.isoformat(), "session_index": 2,
         "title": "Synthetic afternoon workout", "training_type": "tempo", "distance_km": 11, "pace_text": "3:15-3:20/km"},
        {"operation": "UPDATE", "date": first.isoformat(), "session_index": 1, "workout_id": legacy_id,
         "expected_version": 2, "title": "Synthetic morning workout", "training_type": "tempo"},
    ]}
    with TestClient(create_mcp_http_app(dependencies=McpHttpDependencies(settings=settings, session_factory=factory))) as client:
        def data(name, arguments):
            result = _request(client, _headers(tokens["owner"]), "tools/call", {"name": name, "arguments": arguments})["result"]
            assert not result.get("isError"), result
            return result["structuredContent"]

        staged = data("propose_training_plan", args)
        assert staged["state"] == "PENDING"
        receipt = {key: staged[key] for key in ("proposal_ref", "content_hash")}
        with factory.begin() as db:
            service.approve(db, uid, receipt["proposal_ref"], receipt["content_hash"])
        applied = data("apply_training_plan", receipt)
        assert applied["state"] == "APPLIED" and applied["result"]["verified"]
        window = {"start_date": first.isoformat(), "end_date": first.isoformat()}
        morning, afternoon = data("get_training_plan", window)["days"][0]["workouts"]
        assert morning["workout_id"] == legacy_id and morning["revision"] == 3 and morning["focus_note"] is None
        assert morning["block_id"] == afternoon["block_id"] and afternoon["session_index"] == 2
        with factory() as db:
            block = db.get(TrainingBlock, morning["block_id"])
            assert block.start_date is None and block.end_date is None
            assert [w.session_index for w in planned_workout_service.get_today_workouts(db, first, uid)] == [1, 2]


@pytest.mark.parametrize("shape,code", [("explicit_conflict", "SAME_DAY_BLOCK_INVALID"), ("one_null", "SAME_DAY_BLOCK_INVALID"),
                         ("incomplete", "SAME_DAY_BLOCK_INVALID"), ("mixed_source", "SAME_DAY_BLOCK_INVALID"),
                         ("multiple_blocks", "SAME_DAY_BLOCK_CONFLICT")])
def test_legacy_ai_week_rejects_contradictory_boundaries(lab, monkeypatch, shape, code):
    _, factory, _, _, uid, _, legacy_id = lab
    first = _legacy_ai_week(factory, uid, legacy_id, monkeypatch, shape)
    with factory.begin() as db, pytest.raises(ConflictError, match=code):
        service.propose(db, uid, SingleWorkoutOperation.model_validate({**operation(first), "session_index": 2}), "synthetic-reject-dates")


def test_direct_write_http_scope_policy_and_structured_batch(lab, monkeypatch):
    _, factory, settings, day, uid, tokens, legacy_id = lab
    rest = FastAPI()
    rest.add_exception_handler(AppError, app_error_handler)
    rest.include_router(planned_workouts.router, prefix="/api")
    rest.include_router(training_calendar.router, prefix="/api")

    def db_dep():
        with factory() as db:
            yield db

    rest.dependency_overrides[get_db] = db_dep
    old_settings = settings
    settings = settings.model_copy(update={"mcp_training_plan_direct_write_enabled": True})
    monkeypatch.setenv("MCP_TRAINING_PLAN_DIRECT_WRITE_ENABLED", "true")
    get_settings.cache_clear()
    web_headers = {"Authorization": "Bearer " + tokens["web"]}
    policy_path = "/api/training-plan-write/policy"
    existing_day = day + timedelta(days=1)
    am = _repeat_op(existing_day, 1, 3, 2000, 200, 202, 90)
    am.update(operation="UPDATE", workout_id=legacy_id, expected_version=1, training_purpose="新训练目的")
    pm = _repeat_op(existing_day, 2, 15, 400, 195, 200, 30)
    easy = {"operation": "CREATE", "date": day.isoformat(), "session_index": 1,
            "title": "Synthetic easy", "training_type": "easy", "distance_km": 10}
    with factory.begin() as db:
        existing = db.get(PlannedWorkout, legacy_id)
        existing.focus_note = "旧计划125分钟"
        db.add(TrainingBlock(user_id=uid, cycle_id=existing.cycle_id, block_name="overlap", sort_order=2,
                             start_date=existing_day, end_date=existing_day))
    with TestClient(create_mcp_http_app(dependencies=McpHttpDependencies(settings=old_settings, session_factory=factory))) as off:
        assert "write_training_plan" not in {t["name"] for t in _request(off, _headers(tokens["direct"]), "tools/list", {})["result"]["tools"]}
    with TestClient(create_mcp_http_app(dependencies=McpHttpDependencies(settings=settings, session_factory=factory))) as mcp, TestClient(rest) as web:
        def call(name, arguments, token="direct"):
            return _request(mcp, _headers(tokens[token]), "tools/call", {"name": name, "arguments": arguments})["result"]

        def data(name, arguments, token="direct"):
            result = call(name, arguments, token)
            assert not result.get("isError"), result
            return result["structuredContent"]

        tools = {t["name"]: t for t in _request(mcp, _headers(tokens["direct"]), "tools/list", {})["result"]["tools"]}
        for name in ("write_training_plan", "propose_training_plan"):
            schema = tools[name]["inputSchema"]
            assert "$ref" not in str(schema) and "$defs" not in schema
            props = schema["properties"]["operations"]["items"]["properties"]
            assert "interval_speed" in props["training_type"]["enum"]
            assert any("steps" in item.get("properties", {}) for item in props["structured_workout"]["anyOf"])
        args = {"operations": [am, pm, easy], "client_request_id": "synthetic-direct-batch"}
        assert data("get_training_plan_write_capabilities", {})["mode"] == "REQUIRE_APPROVAL"
        assert "PLAN_WRITE_POLICY_DENIED" in str(call("write_training_plan", args))
        assert web.put(policy_path, headers=web_headers, json={"mode": "DIRECT_WRITE"}).status_code == 400
        assert web.put(policy_path, headers={"Authorization": "Bearer " + tokens["direct"]},
                       json={"mode": "DIRECT_WRITE", "confirm_direct_write": True}).status_code == 401
        assert web.put(policy_path, headers=web_headers, json={"mode": "DIRECT_WRITE", "confirm_direct_write": True}).status_code == 200
        denied = mcp.post("/mcp", headers=_headers(tokens["owner"]), json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                         "params": {"name": "write_training_plan", "arguments": args}})
        assert denied.status_code == 403 and PLAN_DIRECT_SCOPE in denied.headers["WWW-Authenticate"]
        assert data("write_training_plan", {**args, "dry_run": True})["state"] == "PREVIEW"
        with factory() as db:
            assert db.scalar(select(func.count(TrainingPlanWriteProposal.id))) == 0
        result = data("write_training_plan", args)
        assert result["state"] == "APPLIED" and result["result"]["verified"]
        assert data("write_training_plan", args) == result
        assert data("get_training_plan_proposal_status", {"proposal_ref": result["proposal_ref"]})["state"] == "APPLIED"
        with factory() as db:
            audit = db.get(TrainingPlanWriteProposal, result["proposal_ref"])
            assert audit.approved_at is None and audit.approved_hash is None
        a, b, _ = result["result"]["workouts"]
        assert a["workout_id"] == legacy_id and a["block_id"] == b["block_id"]
        assert "125" not in a["focus_note"] and "新训练目的" in a["focus_note"] and a["distance_km"] is None
        assert a["structured_totals"]["total_distance_kind"] == "UNKNOWN"
        assert a["structured_totals"]["main_run_distance_target_m"] == 6000
        for record, runs, recoveries in [(a, 3, 2), (b, 15, 14)]:
            steps = WorkoutSpecification.model_validate(record["structured_workout"]).expanded_steps()
            assert sum(s.kind == "RUN" for s in steps) == runs
            assert sum(s.kind == "RECOVERY" for s in steps) == recoveries and steps[-1].kind == "RUN"
        today = web.get("/api/today", headers=web_headers, params={"date": existing_day.isoformat()}).json()
        assert [w["session_index"] for w in today] == [1, 2]
        calendar = web.get("/api/training-calendar", headers=web_headers, params={"month": existing_day.strftime("%Y-%m")}).json()
        sessions = next(item["sessions"] for item in calendar["days"] if item["date"] == existing_day.isoformat())
        assert [w["planned_workout_id"] for w in sessions] == [a["workout_id"], b["workout_id"]]
        with factory.begin() as db:
            db.add_all([WorkoutLog(user_id=uid, planned_workout_id=row["workout_id"], session_index=row["session_index"],
                                   actual_distance_km=6, review_note="synthetic note") for row in (a, b)])
        scope = {"start_date": existing_day.isoformat(), "end_date": existing_day.isoformat()}
        same_day = data("get_training_plan", scope)["days"][0]["workouts"]
        assert [row["session_index"] for row in same_day] == [1, 2]
        assert all(row["conflict"] == "LOG_ASSOCIATED" for row in same_day)
        assert web.put(policy_path, headers=web_headers, json={"mode": "DISABLED"}).status_code == 200
        assert "PLAN_WRITE_POLICY_DENIED" in str(call("write_training_plan", args))
        assert "PLAN_WRITE_POLICY_DENIED" in str(call("propose_training_plan", args, "owner"))


def test_approved_batch_rolls_back_after_second_write(lab, monkeypatch):
    _, factory, _, day, uid, _, _ = lab
    ops = [SingleWorkoutOperation.model_validate(operation(day + timedelta(days=offset))) for offset in (0, 2)]
    with factory.begin() as db:
        staged = service.propose(db, uid, ops, "synthetic-batch-rollback")
        service.approve(db, uid, staged["proposal_ref"], staged["content_hash"])

    original = service.mark_stale_for_context

    def fail(db, **kwargs):
        assert db.scalar(select(func.count(PlannedWorkout.id))) == 3
        raise service.conflict("SYNTHETIC_POST_WRITE_CONFLICT")

    monkeypatch.setattr(service, "mark_stale_for_context", fail)
    with factory.begin() as db:
        applied = service.apply(db, uid, staged["proposal_ref"], staged["content_hash"])
        assert applied["state"] == "CONFLICT" and not applied["result"]["verified"]
    monkeypatch.setattr(service, "mark_stale_for_context", original)
    with factory() as db:
        assert db.scalar(select(func.count(PlannedWorkout.id))) == 1


def test_policy_migration_and_rollback(lab):
    engine, factory, _, _, uid, _, legacy_id = lab
    if engine.dialect.name != "mysql":
        pytest.skip("MySQL migration only")
    with engine.begin() as connection:
        upgrade_plan_write_policy.downgrade(connection)
        assert not inspect(connection).has_table("training_plan_write_policies")
        upgrade_plan_write_policy.upgrade(connection)
        upgrade_plan_write_policy.upgrade(connection)
    with factory.begin() as db:
        assert service.policy(db, uid) == "REQUIRE_APPROVAL"
        service.set_policy(db, uid, "DISABLED")
        assert db.get(PlannedWorkout, legacy_id).plan_version == 1
    with engine.begin() as connection:
        with pytest.raises(RuntimeError, match="PLAN_WRITE_POLICIES_EXIST"):
            upgrade_plan_write_policy.downgrade(connection)


def test_mysql_direct_concurrent_distinct_requests_cannot_duplicate_slot(lab):
    engine, factory, _, day, uid, _, _ = lab
    if engine.dialect.name != "mysql":
        pytest.skip("MySQL row locking only")
    with factory.begin() as db:
        service.set_policy(db, uid, "DIRECT_WRITE")
    op = SingleWorkoutOperation.model_validate(operation(day))

    def submit(index):
        try:
            with factory.begin() as db:
                return service.direct_write(db, uid, [op], f"synthetic-slot-{index}")["state"]
        except ConflictError as exc:
            return exc.error_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, range(2))) == ["APPLIED", "SLOT_OCCUPIED"]
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(PlannedWorkout).where(PlannedWorkout.workout_date == day)) == 1


def test_single_workout_http_and_calendar(lab):
    engine, factory, settings, day, uid, tokens, legacy_id = lab
    deps = McpHttpDependencies(settings=settings, session_factory=factory)
    rest = FastAPI()
    rest.add_exception_handler(AppError, app_error_handler)
    rest.include_router(planned_workouts.router, prefix="/api")
    rest.include_router(training_calendar.router, prefix="/api")
    def db_dep():
        with factory() as db:
            yield db
    rest.dependency_overrides[get_db] = db_dep
    wh = {"Authorization": "Bearer " + tokens["web"]}
    with TestClient(create_mcp_http_app(dependencies=deps)) as mcp, TestClient(rest) as web:
        def call(name, arguments, token="owner"):
            return _request(mcp, _headers(tokens[token]), "tools/call", {"name": name, "arguments": arguments})["result"]
        def data(name, arguments, token="owner"):
            result = call(name, arguments, token)
            assert not result.get("isError"), result
            return result["structuredContent"]
        names = {t["name"] for t in _request(mcp, _headers(tokens["read"]), "tools/list", {})["result"]["tools"]}
        assert {"get_training_plan", "propose_training_plan", "apply_training_plan",
                "get_training_plan_proposal_status", "get_today_plan"} <= names
        window = {"start_date": day.isoformat(), "end_date": (day + timedelta(days=1)).isoformat()}
        initial = data("get_training_plan", window, "read")["days"]
        assert initial[0]["status"] == "UNSCHEDULED"
        assert initial[1]["workouts"][0]["structured_workout"] is None
        op = operation(day)
        proposal_args = {"operations": [op], "client_request_id": "synthetic-create"}
        denied = mcp.post("/mcp", headers=_headers(tokens["read"]), json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "propose_training_plan", "arguments": proposal_args},
        })
        assert denied.status_code == 403 and PLAN_WRITE_SCOPE in denied.headers["WWW-Authenticate"]
        assert "DUPLICATE_BATCH_SLOT" in str(call("propose_training_plan", {**proposal_args, "operations": [op, op]}))
        pending = data("propose_training_plan", proposal_args)
        assert pending["state"] == "PENDING"
        assert pending["preview"]["impact"]["weekly"][0]["planned_distance_delta_km"] == "13.00"
        ref = {"proposal_ref": pending["proposal_ref"]}
        args = {**ref, "content_hash": pending["content_hash"]}
        assert data("propose_training_plan", proposal_args)["proposal_ref"] == ref["proposal_ref"]
        assert "USER_APPROVAL_REQUIRED" in str(call("apply_training_plan", args))
        assert "PROPOSAL_NOT_FOUND" in str(call("get_training_plan_proposal_status", ref, "stranger"))
        assert "PROPOSAL_NOT_FOUND" in str(call("apply_training_plan", args, "stranger"))
        approve = f'/api/training-plan-write/proposals/{ref["proposal_ref"]}/approve'
        assert web.post(approve, headers={"Authorization": "Bearer " + tokens["owner"]},
                        json={"content_hash": pending["content_hash"]}).status_code == 401
        assert web.post(approve, headers=wh, json={"content_hash": "0"*64}).status_code == 409
        assert web.get("/api/training-plan-write/proposals", headers=wh).json()[0]["state"] == "PENDING"
        assert web.post(approve, headers=wh, json={"content_hash": pending["content_hash"]}).json()["state"] == "APPROVED"
        if engine.dialect.name == "mysql":
            with ThreadPoolExecutor(max_workers=2) as pool:
                receipts = list(pool.map(lambda _: data("apply_training_plan", args), range(2)))
            assert receipts[0] == receipts[1]
            applied = receipts[0]
        else:
            applied = data("apply_training_plan", args)
        assert applied["state"] == "APPLIED" and applied["result"]["verified"]
        assert data("apply_training_plan", args)["result"] == applied["result"]
        assert data("get_training_plan_proposal_status", ref)["state"] == "APPLIED"
        saved = data("get_training_plan", window)["days"][0]["workouts"][0]
        assert saved["structured_workout"]["steps"][1]["iterations"] == 4
        assert saved["distance_km"] == "13.00"
        calendar = web.get("/api/training-calendar", headers=wh, params={"month": day.strftime("%Y-%m")}).json()
        day_data = next(item for item in calendar["days"] if item["date"] == day.isoformat())
        assert "4 组" in day_data["planned_content"] and "3:20–3:30/km" in day_data["planned_content"]
        assert day_data["sessions"][0]["planned_workout_id"] == saved["workout_id"]
        today_payload = web.get("/api/today", headers=wh, params={"date": day.isoformat()}).json()
        assert today_payload[0]["id"] == saved["workout_id"]
        assert today_payload[0]["structured_workout"]["steps"][1]["iterations"] == 4
        with factory() as db:
            assert db.scalar(select(func.count(PlannedWorkout.id)).where(PlannedWorkout.workout_date == day)) == 1

        changed = {**op, "operation": "UPDATE", "workout_id": saved["workout_id"],
                   "expected_version": saved["revision"], "title": "修订后的结构化课"}
        pending = data("propose_training_plan", {"operations": [changed], "client_request_id": "synthetic-update"})
        args = {"proposal_ref": pending["proposal_ref"], "content_hash": pending["content_hash"]}
        assert web.post(f'/api/training-plan-write/proposals/{args["proposal_ref"]}/approve',
                        headers=wh, json={"content_hash": args["content_hash"]}).status_code == 200
        updated = data("apply_training_plan", args)["result"]["workout"]
        assert updated["workout_id"] == saved["workout_id"] and updated["revision"] == saved["revision"] + 1
        legacy_op = {**op, "operation": "UPDATE", "date": (day + timedelta(days=1)).isoformat(),
                     "workout_id": legacy_id, "expected_version": 1}
        stale = data("propose_training_plan", {"operations": [legacy_op], "client_request_id": "synthetic-stale"})
        stale_args = {"proposal_ref": stale["proposal_ref"], "content_hash": stale["content_hash"]}
        assert web.post(f'/api/training-plan-write/proposals/{stale_args["proposal_ref"]}/approve',
                        headers=wh, json={"content_hash": stale_args["content_hash"]}).status_code == 200
        with factory.begin() as db:
            db.get(PlannedWorkout, legacy_id).planned_content = "其他客户端修改，但未更新版本"
        stale_result = data("apply_training_plan", stale_args)["result"]
        assert (stale_result["verified"], stale_result["code"], stale_result["operation_index"]) == (False, "PLAN_CHANGED", 0)
        pending = data("propose_training_plan", {"operations": [{**changed, "expected_version": updated["revision"]}],
                                                 "client_request_id": "synthetic-protected"})
        args = {"proposal_ref": pending["proposal_ref"], "content_hash": pending["content_hash"]}
        assert web.post(f'/api/training-plan-write/proposals/{args["proposal_ref"]}/approve',
                        headers=wh, json={"content_hash": args["content_hash"]}).status_code == 200
        with factory.begin() as db:
            db.add(WorkoutLog(user_id=uid, planned_workout_id=saved["workout_id"], actual_distance_km=12))
        protected_result = data("apply_training_plan", args)["result"]
        assert (protected_result["verified"], protected_result["code"], protected_result["operation_index"]) == (False, "LOG_ASSOCIATED", 0)
        with factory() as db:
            assert db.get(PlannedWorkout, saved["workout_id"]).plan_version == updated["revision"]
            assert db.scalar(select(WorkoutLog.actual_distance_km)) == 12


def test_scope_is_disabled_by_default_and_requires_explicit_consent(monkeypatch):
    requested = {"scope": f"mcp:read {PLAN_WRITE_SCOPE}", "approve": "yes"}
    monkeypatch.setattr(mcp_oauth, "get_settings", lambda: Settings(_env_file=None, MCP_TRAINING_PLAN_WRITE_ENABLED=False))
    assert mcp_oauth._requested_scopes(requested) is None
    monkeypatch.setattr(mcp_oauth, "get_settings", lambda: Settings(_env_file=None, MCP_TRAINING_PLAN_WRITE_ENABLED=True))
    assert mcp_oauth._consented_scopes(requested) is None
    assert PLAN_WRITE_SCOPE in mcp_oauth._consented_scopes({**requested, "approve_training_plan_write": "yes"})
    assert PLAN_WRITE_SCOPE not in mcp_oauth._consented_scopes({"approve": "yes", "approve_training_plan_write": "yes"})


def _update(db, workout_id):
    w = db.get(PlannedWorkout, workout_id)
    return SingleWorkoutOperation.model_validate({
        **operation(w.workout_date), "operation": "UPDATE", "workout_id": w.id,
        "expected_version": w.plan_version, "session_index": w.session_index,
    })


def _placeholder(factory, uid, workout_id):
    with factory.begin() as db:
        log = WorkoutLog(user_id=uid, planned_workout_id=workout_id)
        db.add(log)
        db.flush()
        return log.id


def test_blank_placeholder_and_second_session(lab):
    _, factory, _, day, uid, _, workout_id = lab
    log_id = _placeholder(factory, uid, workout_id)
    with factory.begin() as db:
        op = _update(db, workout_id)
        plan = service.query_plan(db, uid, op.date, op.date)["days"][0]["workouts"][0]
        assert plan["modifiable"] and plan["conflict"] is None and plan["completion_status"] == "not_started"
        proposal = service.propose(db, uid, op, "update-placeholder")
    ref, digest = proposal["proposal_ref"], proposal["content_hash"]
    # Exercise the real Web approval endpoint with the linked placeholder.
    app = FastAPI()
    app.add_exception_handler(AppError, app_error_handler)
    app.include_router(planned_workouts.router, prefix="/api")
    def db_dep():
        with factory() as db:
            yield db
    app.dependency_overrides[get_db] = db_dep
    with TestClient(app) as client:
        resp = client.post(f"/api/training-plan-write/proposals/{ref}/approve",
                           headers={"Authorization": "Bearer " + lab[5]["web"]}, json={"content_hash": digest})
        assert resp.status_code == 200 and resp.json()["state"] == "APPROVED"
    with factory.begin() as db:
        applied = service.apply(db, uid, ref, digest)
        assert applied["result"]["workout"]["workout_id"] == workout_id
        assert applied["result"]["workout"]["revision"] == op.expected_version + 1
        preserved = db.get(WorkoutLog, log_id)
        assert preserved.planned_workout_id == workout_id and preserved.status_normalized == WorkoutStatusNormalized.not_started
        assert preserved.actual_distance_km is None
        with pytest.raises(ConflictError, match="SLOT_OCCUPIED"):
            service.propose(db, uid, SingleWorkoutOperation.model_validate(operation(op.date)), "occupied-first-slot")
        pm = service.propose(db, uid, SingleWorkoutOperation.model_validate({
            **operation(op.date), "session_index": 2, "title": "第二课",
        }), "create-second-slot")
    with factory.begin() as db:
        service.approve(db, uid, pm["proposal_ref"], pm["content_hash"])
    with factory.begin() as db:
        result = service.apply(db, uid, pm["proposal_ref"], pm["content_hash"])
        assert result["state"] == "APPLIED"
        rows = service.query_plan(db, uid, op.date, op.date)["days"][0]["workouts"]
        assert [w["session_index"] for w in rows] == [1, 2]
        assert rows[0]["workout_id"] == workout_id
        assert db.get(WorkoutLog, log_id).planned_workout_id == workout_id


@pytest.mark.parametrize("field,value", [
    ("status_normalized", WorkoutStatusNormalized.completed_normal),
    ("actual_duration_seconds", 0), ("review_note", "手工备注"),
    ("rpe", 3), ("completion_rate", 0), ("source_type", "garmin_sync"),
    ("field_sources_json", {"distance": "manual"}), ("status_raw", "partial"),
])
def test_log_fact_classifier_fails_closed(field, value):
    log = WorkoutLog(user_id=1, planned_workout_id=9, status_normalized=WorkoutStatusNormalized.not_started,
                     session_index=1, sport_type="running", is_unplanned=False, source_type="manual",
                     subjective_status="pending", cycle_assignment_status="assigned", pain_scale_version="native_0_10")
    workout = PlannedWorkout(id=9, user_id=1, cycle_id=2, session_index=1)
    assert service._blank_placeholder(log, workout)
    setattr(log, field, value)
    assert not service._blank_placeholder(log, workout)


def test_log_and_version_rechecked_at_approval(lab):
    _, factory, _, day, uid, _, workout_id = lab
    log_id = _placeholder(factory, uid, workout_id)
    with factory.begin() as db:
        op = _update(db, workout_id)
        first = service.propose(db, uid, op, "before-manual-entry")
    with factory.begin() as db:
        db.get(WorkoutLog, log_id).review_note = "手工记录"
    with factory.begin() as db:
        assert service.query_plan(db, uid, op.date, op.date)["days"][0]["workouts"][0]["conflict"] == "LOG_ASSOCIATED"
        with pytest.raises(ConflictError, match="LOG_ASSOCIATED"):
            service.approve(db, uid, first["proposal_ref"], first["content_hash"])
        assert service.status(db, uid, first["proposal_ref"])["state"] == "PENDING"
        with pytest.raises(ConflictError, match="LOG_ASSOCIATED"):
            service.propose(db, uid, op, "after-manual-entry")
    with factory.begin() as db:
        db.get(WorkoutLog, log_id).review_note = None
        second = service.propose(db, uid, op, "before-other-editor")
    with factory.begin() as db:
        db.get(PlannedWorkout, workout_id).plan_version += 1
    with factory.begin() as db:
        with pytest.raises(ConflictError, match="VERSION_CONFLICT"):
            service.approve(db, uid, second["proposal_ref"], second["content_hash"])
        w = db.get(PlannedWorkout, workout_id)
        w.workout_date = service.today() - timedelta(days=1)
        past = _update(db, workout_id)
        assert service.query_plan(db, uid, past.date, past.date)["days"][0]["workouts"][0]["conflict"] == "PAST_DATE"
        with pytest.raises(ConflictError, match="PAST_DATE"):
            service.propose(db, uid, past, "past-placeholder")


@pytest.mark.parametrize("association", ["plan", "log", "link", "resolution"])
def test_garmin_association_protects_empty_log(lab, association):
    _, factory, _, _, uid, _, workout_id = lab
    log_id = _placeholder(factory, uid, workout_id)
    with factory.begin() as db:
        op = _update(db, workout_id)
        proposal = service.propose(db, uid, op, "before-device-association")
        service.approve(db, uid, proposal["proposal_ref"], proposal["content_hash"])
    with factory.begin() as db:
        connection = ExternalAccountConnection(user_id=uid, provider="garmin")
        db.add(connection)
        db.flush()
        activity = ExternalActivity(user_id=uid, connection_id=connection.id, external_activity_id="synthetic-activity",
                                    connector_version="test", activity_type="running", activity_date=op.date,
                                    start_time_local=datetime.combine(op.date,time(8)))
        db.add(activity)
        db.flush()
        if association == "plan":
            activity.planned_workout_id = workout_id
        elif association == "log":
            activity.workout_log_id = log_id
        elif association == "link":
            db.add(WorkoutLogExternalActivity(user_id=uid, workout_log_id=log_id, external_activity_id=activity.id))
        else:
            db.add(ExternalActivityResolution(user_id=uid, workout_log_id=log_id, external_activity_id=activity.id, action="synthetic"))
    with factory.begin() as db:
        assert service.query_plan(db, uid, op.date, op.date)["days"][0]["workouts"][0]["conflict"] == "LOG_ASSOCIATED"
        result = service.apply(db, uid, proposal["proposal_ref"], proposal["content_hash"])
        assert result["state"] == "CONFLICT" and result["result"]["code"] == "LOG_ASSOCIATED"
        assert db.get(PlannedWorkout, workout_id).plan_version == op.expected_version


def test_mysql_apply_waits_for_sync_transaction_and_reads_committed_facts(lab, monkeypatch):
    engine, factory, _, _, uid, _, workout_id = lab
    if engine.dialect.name != "mysql":
        pytest.skip("MySQL row locking only")
    log_id = _placeholder(factory, uid, workout_id)
    with factory.begin() as db:
        op = _update(db, workout_id)
        proposal = service.propose(db, uid, op, "before-concurrent-sync")
        service.approve(db, uid, proposal["proposal_ref"], proposal["content_hash"])
    reading = Event()
    original = service._load_workout_evidence
    def before_read(db, workouts, *, lock=False):
        if lock:
            reading.set()
        return original(db, workouts, lock=lock)
    monkeypatch.setattr(service, "_load_workout_evidence", before_read)
    def execute():
        with factory.begin() as db:
            return service.apply(db, uid, proposal["proposal_ref"], proposal["content_hash"])
    with ThreadPoolExecutor(max_workers=1) as pool:
        with factory.begin() as sync:
            log = sync.scalar(select(WorkoutLog).where(WorkoutLog.id == log_id).with_for_update())
            log.actual_distance_km = 5
            sync.flush()
            pending = pool.submit(execute)
            assert reading.wait(timeout=8)
            assert not pending.done()
        result = pending.result(timeout=8)
    assert not result["result"]["verified"] and result["result"]["code"] == "LOG_ASSOCIATED"
    with factory.begin() as db:
        assert db.get(WorkoutLog, log_id).actual_distance_km == 5
        assert db.get(PlannedWorkout, workout_id).plan_version == op.expected_version


def test_mysql_migration_round_trip(lab):
    engine, _, _, _, _, _, legacy_id = lab
    if engine.dialect.name != "mysql":
        pytest.skip("MySQL only")
    with engine.begin() as connection:
        downgrade(connection)
        assert "structured_workout" not in {c["name"] for c in inspect(connection).get_columns("planned_workouts")}
        upgrade(connection)
        upgrade(connection)
        table = PlannedWorkout.__table__
        assert connection.execute(select(table.c.planned_content, table.c.structured_workout)
                                  .where(table.c.id == legacy_id)).one() == ("旧格式轻松跑", None)
        connection.execute(table.update().where(table.c.id == legacy_id).values(structured_workout={"test": True}))
        with pytest.raises(RuntimeError, match="STRUCTURED_WORKOUT_DATA_EXISTS"):
            downgrade(connection)
        connection.execute(table.update().where(table.c.id == legacy_id).values(structured_workout=None))
        downgrade(connection)
        upgrade(connection)
