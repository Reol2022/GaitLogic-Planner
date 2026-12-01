"""Synthetic contract from OAuth-scoped MCP through the real calendar API."""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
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
    Base, ExternalActivity, McpOAuthGrant, PlannedWorkout, TrainingBlock, TrainingCycle,
    TrainingPlanWriteProposal, TrainingRuleEvaluation, UserAccount, WorkoutLog, WorkoutLogExternalActivity,
)
from planner_core.enums import TrainingCycleStatus
from scripts.upgrade_structured_workout import downgrade, upgrade
from server.api.deps import get_db
from server.api.routes import planned_workouts, training_calendar
from server.api.routes import mcp_oauth
from server.common.exceptions import AppError, app_error_handler
from server.mcp.catalog import PLAN_WRITE_SCOPE
from server.mcp.http import McpHttpDependencies, create_mcp_http_app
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
              ExternalActivity, WorkoutLogExternalActivity, McpOAuthGrant, TrainingPlanWriteProposal)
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
                      ("read", owner, ["mcp:read"]),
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
        assert "UNSUPPORTED_OPERATION" in str(call("propose_training_plan", {**proposal_args, "operations": [op, op]}))
        pending = data("propose_training_plan", proposal_args)
        assert pending["state"] == "PENDING"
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
        assert data("apply_training_plan", stale_args)["result"] == {"verified": False, "code": "PLAN_CHANGED"}
        pending = data("propose_training_plan", {"operations": [{**changed, "expected_version": updated["revision"]}],
                                                 "client_request_id": "synthetic-protected"})
        args = {"proposal_ref": pending["proposal_ref"], "content_hash": pending["content_hash"]}
        assert web.post(f'/api/training-plan-write/proposals/{args["proposal_ref"]}/approve',
                        headers=wh, json={"content_hash": args["content_hash"]}).status_code == 200
        with factory.begin() as db:
            db.add(WorkoutLog(user_id=uid, planned_workout_id=saved["workout_id"], actual_distance_km=12))
        assert data("apply_training_plan", args)["result"] == {"verified": False, "code": "LOG_ASSOCIATED"}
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
