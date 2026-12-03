from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect, select

from planner_core.database.models import McpExplicitSyncGrant, PlannedWorkout, ScheduledTemplateSource, WorkoutTemplate
from scripts.upgrade_workout_library import upgrade

from planner_core.config import get_settings
from server.api.deps import get_db
from server.api.routes import planned_workouts, training_intelligence
from server.common.exceptions import AppError, app_error_handler
from server.mcp.catalog import MANAGEMENT_SCOPE
from server.mcp.http import McpHttpDependencies, create_mcp_http_app
from tests.test_mcp_training_plan_write import lab, _headers, _request  # noqa: F401


def test_additive_workout_library_migration(lab):
    engine, _, _, _, _, _, legacy_id = lab
    if engine.dialect.name != 'mysql':
        pytest.skip('production migration uses MySQL DDL')
    with engine.begin() as connection:
        McpExplicitSyncGrant.__table__.drop(connection)
        ScheduledTemplateSource.__table__.drop(connection)
        WorkoutTemplate.__table__.drop(connection)
        assert connection.scalar(select(PlannedWorkout.planned_content).where(PlannedWorkout.id == legacy_id)) == '旧格式轻松跑'
        upgrade(connection)
        upgrade(connection)
        assert inspect(connection).has_table(WorkoutTemplate.__tablename__)
        assert inspect(connection).has_table(ScheduledTemplateSource.__tablename__)
        assert inspect(connection).has_table(McpExplicitSyncGrant.__tablename__)
        assert connection.scalar(select(PlannedWorkout.planned_content).where(PlannedWorkout.id == legacy_id)) == '旧格式轻松跑'


def test_template_revision_approval_and_calendar_snapshot(lab, monkeypatch):
    _, factory, settings, day, _, tokens, _ = lab
    for name in ("MCP_TRAINING_MANAGEMENT_ENABLED", "MCP_TRAINING_MANAGEMENT_WRITE_ENABLED"):
        monkeypatch.setenv(name, "true")
    get_settings.cache_clear()
    settings = settings.model_copy(update={"mcp_training_management_enabled": True,
                                           "mcp_training_management_write_enabled": True})
    rest = FastAPI()
    rest.add_exception_handler(AppError, app_error_handler)
    rest.include_router(planned_workouts.router, prefix="/api")
    rest.include_router(training_intelligence.router, prefix="/api")

    def get_test_db():
        with factory() as db:
            yield db

    rest.dependency_overrides[get_db] = get_test_db
    web_headers = {"Authorization": "Bearer " + tokens["web"]}
    with TestClient(create_mcp_http_app(dependencies=McpHttpDependencies(settings=settings, session_factory=factory))) as mcp, TestClient(rest) as web:
        def call(name, args, token="management"):
            return _request(mcp, _headers(tokens[token]), "tools/call", {"name": name, "arguments": args})["result"]

        def data(name, args, token="management"):
            result = call(name, args, token)
            assert not result.get("isError"), result
            return result["structuredContent"]

        definitions = _request(mcp, _headers(tokens["read"]), "tools/list", {})["result"]["tools"]
        assert {"list_workout_templates", "get_scheduled_workout", "get_workout_template",
                "propose_training_management"} <= {tool["name"] for tool in definitions}
        long_rep = {"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 2000}}
        short_rep = {"kind": "RUN", "end": {"kind": "DISTANCE", "meters": 200}}
        recovery = {"kind": "RECOVERY", "end": {"kind": "TIME", "seconds": 60}}
        steps = [{"kind": "REPEAT", "iterations": 2, "steps": [long_rep, recovery]}, long_rep,
                 {"kind": "REPEAT", "iterations": 3, "steps": [short_rep, recovery]}, short_rep]
        content = {"training_type": "mixed", "scope": "MAIN_SET_ONLY", "specification": {
            "name": "Synthetic main set", "steps": steps}}
        create = {"change": {"operation": "CREATE_TEMPLATE", "client_request_id": "library-create", "content": content}}
        denied = mcp.post("/mcp", headers=_headers(tokens["owner"]), json={
            "jsonrpc": "2.0", "id": 5, "method": "tools/call",
            "params": {"name": "propose_training_management", "arguments": create}})
        assert denied.status_code == 403 and MANAGEMENT_SCOPE in denied.headers["WWW-Authenticate"]

        def stage(args):
            pending = data("propose_training_management", args)
            assert pending["state"] == "PENDING"
            if args["change"]["operation"] == "SCHEDULE_TEMPLATE":
                assert pending["preview"]["impact"]["scope"] == "CHANGED_SLOTS_ONLY"
            return {key: pending[key] for key in ("proposal_ref", "content_hash")}

        def approve(args):
            url = f'/api/training-plan-write/proposals/{args["proposal_ref"]}/approve'
            assert web.post(url, headers=web_headers, json={"content_hash": args["content_hash"]}).status_code == 409
            assert web.post(url, headers=web_headers, json={"content_hash": args["content_hash"],
                        "preview_contract": "TRAINING_MANAGEMENT_V1"}).json()["state"] == "APPROVED"

        pending = stage(create)
        assert pending == stage(create)
        assert data("list_workout_templates", {}, "read")["items"] == []
        assert "USER_APPROVAL_REQUIRED" in str(call("apply_training_plan", pending))
        approve(pending)
        assert "TRAINING_MANAGEMENT_SCOPE_REQUIRED" in str(call("apply_training_plan", pending, "owner"))
        created = data("apply_training_plan", pending)["result"]["template"]
        template_id = created["template_id"]
        assert created == data("apply_training_plan", pending)["result"]["template"]
        assert "TEMPLATE_NOT_FOUND" in str(call("get_workout_template", {"template_id": template_id}, "stranger"))

        action = {"template_id": template_id, "expected_revision": 1}
        scheduled = stage({"change": {**action, "operation": "SCHEDULE_TEMPLATE", "client_request_id": "library-schedule",
                                       "date": day.isoformat(), "session_index": 1}})
        approve(scheduled)
        assert data("apply_training_plan", scheduled)["result"]["verified"]
        window = {"start_date": day.isoformat(), "end_date": day.isoformat()}
        saved = data("get_training_plan", window, "read")["days"][0]["workouts"][0]
        assert [step["kind"] for step in saved["structured_workout"]["steps"]] == ["REPEAT", "RUN", "REPEAT", "RUN"]
        assert [step["iterations"] for step in saved["structured_workout"]["steps"] if step["kind"] == "REPEAT"] == [2, 3]
        updated = stage({"change": {**action, "operation": "UPDATE_TEMPLATE", "client_request_id": "library-update",
                      "content": {**content, "specification": {**content["specification"], "name": "Changed"}}}})
        approve(updated)
        assert data("apply_training_plan", updated)["result"]["template"]["revision"] == 2
        stale = {"change": {**action, "operation": "ARCHIVE_TEMPLATE", "client_request_id": "library-archive"}}
        assert "TEMPLATE_VERSION_CONFLICT" in str(call("propose_training_management", stale))
        archived = stage({"change": {**stale["change"], "expected_revision": 2}})
        approve(archived)
        assert data("apply_training_plan", archived)["result"]["template"]["archived"]
        assert data("list_workout_templates", {}, "read")["items"] == []
        assert web.get("/api/training-intelligence/workout-templates?archived=true", headers=web_headers).json()["items"][0]["revision"] == 3
        workout_args = {"workout_id": saved["workout_id"]}
        read = data("get_scheduled_workout", workout_args, "read")
        assert read["template_source"] == {"template_id": template_id, "revision": 1}
        assert read["structured_workout"]["name"] == "Synthetic main set"
        assert "WORKOUT_NOT_FOUND" in str(call("get_scheduled_workout", workout_args, "stranger"))
        assert "CYCLE_NOT_FOUND" in str(call("get_training_plan", {**window, "cycle_id": read["cycle_id"]}, "stranger"))
