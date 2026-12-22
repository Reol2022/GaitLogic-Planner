"""Lifecycle and isolation regressions for FastAPI create_app() with MCP HTTP mounted."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from planner_core.config import get_settings
from server import main as server_main
from server.api.deps import get_current_user
from server.mcp import http as server_mcp_http
from server.mcp.catalog import MCP_SERVER_VERSION


def _enable_mcp_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    base = get_settings()
    configured = base.model_copy(
        update={
            "mcp_http_enabled": True,
            "mcp_allowed_hosts": "testserver,127.0.0.1,localhost",
            "mcp_allowed_origins": "",
        }
    )
    monkeypatch.setattr(server_main, "get_settings", lambda: configured)
    monkeypatch.setattr(server_mcp_http, "get_settings", lambda: configured)


def test_single_app_startup_shutdown_and_route_boundaries(monkeypatch: pytest.MonkeyPatch) -> None:
    _enable_mcp_settings(monkeypatch)
    app = server_main.create_app()
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/mobile/training").status_code == 401
        missing = client.get("/api/does-not-exist")
        assert missing.status_code == 404
        assert missing.json()["code"] == "NOT_FOUND"
        mcp_resp = client.post("/mcp", json={})
        assert mcp_resp.status_code == 401
        assert mcp_resp.headers["X-GaitLogic-MCP-Version"] == MCP_SERVER_VERSION


def test_sequential_independent_app_instances_start_and_stop_cleanly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_mcp_settings(monkeypatch)
    mounted_apps = []
    for _ in range(3):
        app = server_main.create_app()
        mounted = [r.app for r in app.routes if getattr(r, "name", None) == "gaitlogic-mcp-http"]
        assert len(mounted) == 1
        # Retain object references across iterations so identity checks cannot hit reused ids.
        mounted_apps.append(mounted[0])
        with TestClient(app) as client:
            assert client.get("/api/health").status_code == 200
            mcp_resp = client.post("/mcp", json={})
            assert mcp_resp.status_code == 401
    assert len({id(obj) for obj in mounted_apps}) == 3


def test_independent_app_instances_do_not_share_overrides_or_mcp_mount(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_mcp_settings(monkeypatch)
    app_a = server_main.create_app()
    app_b = server_main.create_app()
    app_a.dependency_overrides[get_current_user] = lambda: object()
    assert get_current_user not in app_b.dependency_overrides
    mount_a = next(r.app for r in app_a.routes if getattr(r, "name", None) == "gaitlogic-mcp-http")
    mount_b = next(r.app for r in app_b.routes if getattr(r, "name", None) == "gaitlogic-mcp-http")
    assert mount_a is not mount_b
    assert mount_a.app is not mount_b.app


def test_exception_inside_lifespan_still_allows_subsequent_app_startup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_mcp_settings(monkeypatch)
    with pytest.raises(ValueError, match="synthetic boom"):
        with TestClient(server_main.create_app()) as client:
            assert client.get("/api/health").status_code == 200
            raise ValueError("synthetic boom")
    with TestClient(server_main.create_app()) as client:
        assert client.get("/api/health").status_code == 200
        assert client.post("/mcp", json={}).status_code == 401


def test_same_app_instance_reentering_mcp_lifespan_follows_sdk_single_run_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Documents the MCP SDK 2.0.0 contract: callers must use create_app() per lifespan."""
    _enable_mcp_settings(monkeypatch)
    app = server_main.create_app()
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
    with pytest.raises(RuntimeError, match="only be called once"):
        with TestClient(app):
            pass
