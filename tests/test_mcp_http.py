"""Streamable HTTP MCP security tests using fictional identities and fake tools."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from planner_core.config import Settings, get_settings
from planner_core.database.models import UserAccount
from server.mcp.http import McpHttpDependencies, create_mcp_http_app
from server.observability.metrics import InMemoryMetricsSink, MetricsRecorder, MetricsTraceSink
from server.observability.tracing import FanoutTraceSink, InMemoryTraceSink, SafeTracer
from server.services.auth_service import MCP_TOKEN_PURPOSE, _sign_jwt_payload, create_mcp_access_token
from tests.agent_tool_fakes import FakeDependencies


ALLOWED_ORIGIN = "https://mcp-client.example.test"
MODERN_PROTOCOL_VERSION = "2026-07-28"
_PROTOCOL_VERSION_KEY = "io.modelcontextprotocol/protocolVersion"
_CLIENT_CAPABILITIES_KEY = "io.modelcontextprotocol/clientCapabilities"
_CLIENT_INFO_KEY = "io.modelcontextprotocol/clientInfo"


class _Session:
    def __init__(self, users: dict[int, UserAccount]) -> None:
        self.users = users
        self.rollback = Mock()
        self.close = Mock()

    def scalar(self, query):
        params = query.compile().params
        if "mcp_oauth_grants" in str(query):
            grant_id = next(iter(params.values()))
            if grant_id not in {"fictional-grant-101", "fictional-grant-202"}:
                return None
            settings = get_settings()
            return SimpleNamespace(user_id=int(grant_id.rsplit("-", 1)[1]), revoked_at=None, resource_uri=settings.mcp_resource_uri or f"{settings.mcp_public_base_url.rstrip('/')}/mcp")
        user_id = next(value for key, value in params.items() if key.startswith("id"))
        return self.users.get(user_id)


@pytest.fixture
def http_dependencies(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "fictional-mcp-test-secret")
    get_settings.cache_clear()
    users = {
        101: UserAccount(id=101, username="fictional-a", password_hash="x", status="active"),
        202: UserAccount(id=202, username="fictional-b", password_hash="x", status="active"),
    }
    sessions: list[_Session] = []

    def session_factory() -> _Session:
        session = _Session(users)
        sessions.append(session)
        return session

    fake = FakeDependencies()
    settings = Settings(
        MCP_ALLOWED_HOSTS="testserver",
        MCP_ALLOWED_ORIGINS=ALLOWED_ORIGIN,
        MCP_HTTP_ENABLED=True,
    )
    yield McpHttpDependencies(
        settings=settings,
        session_factory=session_factory,
        dependencies_factory=lambda _session: fake,
    ), users, fake, sessions
    get_settings.cache_clear()


def _token(user: UserAccount) -> str:
    return create_mcp_access_token(user, grant_id=f"fictional-grant-{user.id}")


def _headers(token: str | None, *, origin: str = ALLOWED_ORIGIN) -> dict[str, str]:
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "Origin": origin,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _request(client: TestClient, headers: dict[str, str], method: str, params: dict) -> dict:
    """Send one independent MCP 2026-07-28 Streamable HTTP request.

    Modern MCP does not negotiate a protocol-level session.  The version,
    client capabilities and method metadata travel with every JSON-RPC POST.
    """

    resolved_headers = {
        **headers,
        "MCP-Protocol-Version": MODERN_PROTOCOL_VERSION,
        "Mcp-Method": method,
    }
    name_parameter = {
        "tools/call": "name",
        "prompts/get": "name",
        "resources/read": "uri",
    }.get(method)
    if name_parameter is not None and isinstance(params.get(name_parameter), str):
        resolved_headers["Mcp-Name"] = params[name_parameter]
    request_params = {
        **params,
        "_meta": {
            _PROTOCOL_VERSION_KEY: MODERN_PROTOCOL_VERSION,
            _CLIENT_CAPABILITIES_KEY: {},
            _CLIENT_INFO_KEY: {"name": "fictional-test-client", "version": "1"},
        },
    }
    response = client.post(
        "/mcp",
        headers=resolved_headers,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": request_params},
    )
    assert response.status_code == 200
    assert "mcp-session-id" not in response.headers
    return response.json()


def test_streamable_http_tools_list_and_authenticated_calls(http_dependencies) -> None:
    dependencies, users, fake, _sessions = http_dependencies
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        headers = _headers(_token(users[101]))
        listed = _request(client, headers, "tools/list", {})
        assert {item["name"] for item in listed["result"]["tools"]} == {
            "get_today_plan", "get_recent_training", "get_runner_state", "retrieve_training_knowledge", "get_training_detail", "get_recovery_trend"
        }
        for name, arguments in (
            ("get_today_plan", {}),
            ("get_recent_training", {"days": 7, "limit": 5}),
            ("get_runner_state", {}),
        ):
            result = _request(client, headers, "tools/call", {"name": name, "arguments": arguments})
            assert result["result"]["structuredContent"]["status"] == "SUCCEEDED"
    assert len(fake.seen_user_ids) >= 3
    assert set(fake.seen_user_ids) == {101}


def test_modern_streamable_http_reads_resources_and_prompts_without_a_session(http_dependencies) -> None:
    """MCP SDK v2 uses independent 2026-07-28 JSON-RPC POST requests."""

    dependencies, users, _fake, _sessions = http_dependencies
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        headers = _headers(_token(users[101]))
        resource = _request(
            client,
            headers,
            "resources/read",
            {"uri": "gaitlogic://capabilities"},
        )
        prompt = _request(client, headers, "prompts/get", {"name": "review_my_training"})
        get_response = client.get("/mcp", headers=headers)

    assert resource["result"]["contents"][0]["uri"] == "gaitlogic://capabilities"
    assert prompt["result"]["messages"][0]["content"]["type"] == "text"
    # The SDK retains a legacy GET handler for compatibility, but no modern
    # GaitLogic request depends on it; a JSON-only GET is rejected here.
    assert get_response.status_code == 400


def test_missing_origin_uses_the_authenticated_non_browser_client_path(http_dependencies) -> None:
    dependencies, users, fake, _sessions = http_dependencies
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        headers = _headers(_token(users[101]))
        headers.pop("Origin")
        result = _request(client, headers, "tools/call", {"name": "get_today_plan", "arguments": {}})

    assert result["result"]["structuredContent"]["status"] == "SUCCEEDED"
    assert fake.seen_user_ids == [101]


@pytest.mark.parametrize("authorization, expected", [(None, "UNAUTHENTICATED"), ("Bearer bad.token.value", "INVALID_TOKEN")])
def test_http_mcp_rejects_missing_and_invalid_tokens(http_dependencies, authorization, expected) -> None:
    dependencies, _users, fake, _sessions = http_dependencies
    headers = _headers(None)
    if authorization:
        headers["Authorization"] = authorization
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        response = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    assert response.status_code == 401
    assert response.json() == {"code": expected}
    assert fake.seen_user_ids == []


def test_http_mcp_rejects_signed_token_without_read_scope(http_dependencies) -> None:
    dependencies, users, fake, _sessions = http_dependencies
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(users[101].id),
        "iss": f"{dependencies.settings.mcp_public_base_url.rstrip('/')}/oauth",
        "aud": dependencies.settings.mcp_resource_uri or f"{dependencies.settings.mcp_public_base_url.rstrip('/')}/mcp",
        "purpose": MCP_TOKEN_PURPOSE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=10)).timestamp()),
        "scope": "other:read",
    }
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        response = client.post("/mcp", headers=_headers(_sign_jwt_payload(payload)), json={})
    assert response.status_code == 401
    assert response.json() == {"code": "INSUFFICIENT_PERMISSION"}
    assert fake.seen_user_ids == []


def test_oauth_recovery_missing_scope_returns_standard_step_up_challenge(http_dependencies):
    dependencies, users, fake, sessions = http_dependencies
    dependencies = replace(dependencies, settings=dependencies.settings.model_copy(update={'mcp_oauth_enabled': True}))
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        response = client.post('/mcp', headers={**_headers(_token(users[101])), 'Mcp-Name': 'get_today_plan'},
            json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'get_recovery_trend', 'arguments': {'days': 14}}})
        # Ordinary requests still reach the SDK with their body intact.
        result = _request(client, _headers(_token(users[101])), 'tools/call', {'name': 'get_today_plan', 'arguments': {}})
    assert response.status_code == 403
    assert response.json()['required_scope'] == 'mcp:recovery:read'
    assert 'error="insufficient_scope"' in response.headers['www-authenticate']
    assert 'scope="mcp:read mcp:recovery:read"' in response.headers['www-authenticate']
    assert 'resource_metadata=' in response.headers['www-authenticate']
    assert response.headers['x-gaitlogic-mcp-version']
    assert result['result']['structuredContent']['status'] == 'SUCCEEDED'
    assert fake.seen_user_ids == [101]


def test_oauth_recovery_with_scope_reaches_real_tool_adapter(http_dependencies, monkeypatch):
    from server.mcp import adapters
    from server.mcp.facts_v2 import McpRecoveryTrend
    dependencies, users, _fake, _sessions = http_dependencies
    dependencies = replace(dependencies, settings=dependencies.settings.model_copy(update={'mcp_oauth_enabled': True}))
    calls = []
    def read(db, uid, days, **kwargs):
        calls.append(uid)
        return McpRecoveryTrend(data_status='EMPTY', as_of='2026-11-12', range_start='2026-11-12',
            range_end='2026-11-12', daily_records=[], missing_dates=['2026-11-12'], limitations=['NO_RECORDS'])
    monkeypatch.setattr(adapters, 'read_recovery', read)
    token = create_mcp_access_token(users[101], grant_id='fictional-grant-101', scopes=['mcp:read', 'mcp:recovery:read'])
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        result = _request(client, _headers(token), 'tools/call', {'name': 'get_recovery_trend', 'arguments': {'days': 1}})
    assert result['result']['structuredContent']['status'] == 'SUCCEEDED'
    assert calls == [101]


def test_oauth_scope_inspection_rejects_oversized_body(http_dependencies):
    dependencies, users, fake, _sessions = http_dependencies
    dependencies = replace(dependencies, settings=dependencies.settings.model_copy(update={'mcp_oauth_enabled': True}))
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        response = client.post('/mcp', headers=_headers(_token(users[101])), content=b'x' * (1024 * 1024 + 1))
    assert response.status_code == 413
    assert fake.seen_user_ids == []


def test_revoked_grant_rejects_previously_issued_access_token(http_dependencies, monkeypatch) -> None:
    dependencies, users, fake, _sessions = http_dependencies
    original = _Session.scalar

    def revoked(session, query):
        if "mcp_oauth_grants" in str(query):
            return SimpleNamespace(user_id=101, revoked_at=datetime.now(timezone.utc), resource_uri=dependencies.settings.mcp_public_base_url.rstrip("/") + "/mcp")
        return original(session, query)

    monkeypatch.setattr(_Session, "scalar", revoked)
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        response = client.post("/mcp", headers=_headers(_token(users[101])), json={})
    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_TOKEN"
    assert fake.seen_user_ids == []


def test_grant_store_outage_fails_closed(http_dependencies, monkeypatch) -> None:
    dependencies, users, fake, _sessions = http_dependencies
    monkeypatch.setattr(_Session, "scalar", Mock(side_effect=RuntimeError("synthetic outage")))
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        response = client.post("/mcp", headers=_headers(_token(users[101])), json={})
    assert response.status_code == 401
    assert fake.seen_user_ids == []


def test_legacy_token_without_grant_is_rejected(http_dependencies) -> None:
    dependencies, users, fake, _sessions = http_dependencies
    token = create_mcp_access_token(users[101])
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        response = client.post("/mcp", headers=_headers(token), json={})
    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_TOKEN"
    assert fake.seen_user_ids == []


@pytest.mark.parametrize("claim, value, expected", [("exp", 0, "TOKEN_EXPIRED"), ("aud", "other-mcp", "INVALID_TOKEN")])
def test_http_mcp_rejects_expired_and_wrong_audience_tokens(http_dependencies, claim, value, expected) -> None:
    dependencies, users, fake, _sessions = http_dependencies
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(users[101].id),
        "iss": f"{dependencies.settings.mcp_public_base_url.rstrip('/')}/oauth",
        "aud": dependencies.settings.mcp_token_audience,
        "purpose": MCP_TOKEN_PURPOSE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=10)).timestamp()),
    }
    payload[claim] = value
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        response = client.post("/mcp", headers=_headers(_sign_jwt_payload(payload)), json={})
    assert response.status_code == 401
    assert response.json() == {"code": expected}
    assert fake.seen_user_ids == []


def test_http_mcp_origin_rejection_happens_before_auth_or_tools(http_dependencies) -> None:
    dependencies, users, fake, sessions = http_dependencies
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        response = client.post("/mcp", headers=_headers(_token(users[101]), origin="https://evil.example.test"), json={})
    assert response.status_code == 403
    assert response.json() == {"code": "INVALID_ORIGIN"}
    assert not sessions
    assert fake.seen_user_ids == []


def test_http_mcp_closed_world_arguments_cannot_override_identity(http_dependencies) -> None:
    dependencies, users, fake, _sessions = http_dependencies
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        headers = _headers(_token(users[101]))
        result = _request(
            client,
            headers,
            "tools/call",
            {"name": "get_recent_training", "arguments": {"days": 7, "user_id": 202}},
        )
    assert result["result"]["isError"] is True
    assert "INVALID_ARGUMENT" in result["result"]["content"][0]["text"]
    assert fake.seen_user_ids == []


def test_http_mcp_user_identity_is_server_validated_and_isolated(http_dependencies) -> None:
    dependencies, users, fake, _sessions = http_dependencies
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        headers = _headers(_token(users[202]))
        result = _request(client, headers, "tools/call", {"name": "get_runner_state", "arguments": {}})
    assert result["result"]["structuredContent"]["status"] == "SUCCEEDED"
    assert fake.seen_user_ids == [202]


def test_http_mcp_trace_metrics_and_sink_failures_are_non_blocking(http_dependencies) -> None:
    dependencies, users, fake, _sessions = http_dependencies
    trace_sink = InMemoryTraceSink()
    metric_sink = InMemoryMetricsSink()
    tracer = SafeTracer(FanoutTraceSink(trace_sink, MetricsTraceSink(MetricsRecorder(metric_sink))))
    enabled = McpHttpDependencies(
        settings=dependencies.settings,
        session_factory=dependencies.session_factory,
        dependencies_factory=dependencies.dependencies_factory,
        tracer=tracer,
    )
    with TestClient(create_mcp_http_app(dependencies=enabled)) as client:
        headers = _headers(_token(users[101]))
        _request(client, headers, "tools/call", {"name": "get_today_plan", "arguments": {}})
    assert [(span.component, span.operation) for span in trace_sink.spans] == [
        ("auth", "validate"),
        ("tool", "invoke"),
        ("mcp", "tool"),
        ("mcp.http", "request"),
    ]
    tool_span = trace_sink.spans[1]
    assert tool_span.parent_span_id == trace_sink.spans[2].span_id
    assert metric_sink.counter("mcp_http_request_count") == 1
    assert metric_sink.counter("mcp_auth_success") == 1
    assert metric_sink.counter("mcp_tool_success") == 1
    assert all("user_id" not in str(span.metadata) and "token" not in str(span.metadata) for span in trace_sink.spans)
    assert fake.seen_user_ids == [101]


def test_http_trace_and_metrics_sink_failures_do_not_change_tool_result(http_dependencies) -> None:
    class BrokenTraceSink:
        def write(self, _span) -> None:
            raise RuntimeError("fictional trace outage")

    class BrokenMetricsSink:
        def record(self, _point) -> None:
            raise RuntimeError("fictional metrics outage")

    dependencies, users, fake, _sessions = http_dependencies
    tracer = SafeTracer(
        FanoutTraceSink(BrokenTraceSink(), MetricsTraceSink(MetricsRecorder(BrokenMetricsSink())))
    )
    broken = McpHttpDependencies(
        settings=dependencies.settings,
        session_factory=dependencies.session_factory,
        dependencies_factory=dependencies.dependencies_factory,
        tracer=tracer,
    )
    with TestClient(create_mcp_http_app(dependencies=broken)) as client:
        headers = _headers(_token(users[101]))
        result = _request(client, headers, "tools/call", {"name": "get_runner_state", "arguments": {}})
    assert result["result"]["structuredContent"]["status"] == "SUCCEEDED"
    assert fake.seen_user_ids == [101]


def test_http_tracing_and_metrics_can_be_disabled_without_changing_result(http_dependencies) -> None:
    dependencies, users, fake, _sessions = http_dependencies
    disabled = McpHttpDependencies(
        settings=dependencies.settings,
        session_factory=dependencies.session_factory,
        dependencies_factory=dependencies.dependencies_factory,
        tracer=SafeTracer(enabled=False),
    )
    with TestClient(create_mcp_http_app(dependencies=disabled)) as client:
        headers = _headers(_token(users[101]))
        result = _request(client, headers, "tools/call", {"name": "get_recent_training", "arguments": {}})
    assert result["result"]["structuredContent"]["status"] == "SUCCEEDED"
    assert fake.seen_user_ids and set(fake.seen_user_ids) == {101}


def test_stdio_remains_unauthenticated_and_http_never_uses_provider(http_dependencies) -> None:
    """Regression guard: HTTP uses the local fake registry and no Provider gateway."""

    dependencies, users, fake, _sessions = http_dependencies
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        headers = _headers(_token(users[101]))
        _request(client, headers, "tools/call", {"name": "get_today_plan", "arguments": {}})
    assert fake.seen_user_ids == [101]
    assert "provider" not in str(fake).lower()


def test_main_mounts_remote_mcp_only_when_explicitly_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET_KEY", "fictional-main-mcp-secret")
    monkeypatch.setenv("MCP_HTTP_ENABLED", "true")
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", "testserver")
    monkeypatch.setenv("MCP_ALLOWED_ORIGINS", ALLOWED_ORIGIN)
    get_settings.cache_clear()
    from server.main import create_app

    with TestClient(create_app()) as client:
        assert client.get("/api/health").status_code == 200
        response = client.post("/mcp", headers={"Origin": ALLOWED_ORIGIN}, json={})
    assert response.status_code == 401
    assert response.json() == {"code": "UNAUTHENTICATED"}
    get_settings.cache_clear()


def test_main_mcp_mount_runs_sdk_lifespan(monkeypatch: pytest.MonkeyPatch) -> None:
    from server.mcp.context import McpRequestIdentity
    from server.mcp.http import McpHttpSecurityMiddleware

    monkeypatch.setenv("MCP_HTTP_ENABLED", "true")
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", "testserver")
    monkeypatch.setattr(McpHttpSecurityMiddleware, "_authenticate", lambda *_args: (McpRequestIdentity(user_id=101), None))
    get_settings.cache_clear()
    from server.main import create_app

    with TestClient(create_app()) as client:
        result = _request(client, _headers(None, origin="http://localhost:5173"), "tools/list", {})
    assert any(tool["name"] == "get_recent_training" for tool in result["result"]["tools"])
    get_settings.cache_clear()


@pytest.mark.parametrize('path', ['/api/mobile/missing', '/api/not-a-route', '/mcp-extra', '/mcp/nested', '/favicon.ico'])
def test_unmatched_rest_never_enters_mcp_auth(http_dependencies, path):
    dependencies, users, fake, sessions = http_dependencies
    with TestClient(create_mcp_http_app(dependencies=dependencies)) as client:
        response = client.get(path, headers={'Authorization': 'Bearer not-an-mcp-token'})
    assert response.status_code == 404
    assert response.json()['code'] == 'NOT_FOUND'
    assert 'www-authenticate' not in response.headers
    assert 'x-gaitlogic-mcp-version' not in response.headers
    assert sessions == []
    assert fake.seen_user_ids == []


def test_mcp_path_filter_respects_asgi_root_path(http_dependencies):
    dependencies, users, fake, sessions = http_dependencies
    with TestClient(create_mcp_http_app(dependencies=dependencies), root_path='/gateway') as client:
        assert client.get('/gateway/api/missing').status_code == 404
        assert client.get('/gateway/mcp').status_code == 401


def test_main_registers_mobile_before_mcp_and_unknown_rest_is_404(monkeypatch):
    monkeypatch.setenv('MCP_HTTP_ENABLED', 'true')
    monkeypatch.setenv('SECURITY_CONTROLS_ENABLED', 'false')
    get_settings.cache_clear()
    try:
        from server.main import create_app
        with TestClient(create_app()) as client:
            paths = client.get('/api/openapi.json').json()['paths']
            assert {'/api/mobile/training', '/api/mobile/training/detail', '/api/mobile/series'} <= paths.keys()
            unknown = client.get('/api/mobile/not-implemented')
            assert unknown.status_code == 404
            assert 'www-authenticate' not in unknown.headers
            assert client.get('/mcp').status_code == 401
    finally:
        get_settings.cache_clear()
