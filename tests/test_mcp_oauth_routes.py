import base64
import hashlib
import os
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
import pytest

from server.main import create_app


def _challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def test_direct_plan_scope_requires_global_flag_and_separate_consent(monkeypatch):
    from planner_core.config import Settings
    from server.api.routes import mcp_oauth
    from server.mcp.catalog import PLAN_DIRECT_SCOPE, PLAN_WRITE_SCOPE

    settings = Settings(MCP_TRAINING_PLAN_WRITE_ENABLED=True, MCP_TRAINING_PLAN_DIRECT_WRITE_ENABLED=False)
    monkeypatch.setattr(mcp_oauth, "get_settings", lambda: settings)
    params = {"scope": f"mcp:read {PLAN_WRITE_SCOPE} {PLAN_DIRECT_SCOPE}", "approve": "yes",
              "approve_training_plan_write": "yes"}
    assert mcp_oauth._requested_scopes(params) is None
    settings = settings.model_copy(update={"mcp_training_plan_direct_write_enabled": True})
    assert mcp_oauth._consented_scopes(params) is None
    assert b'approve_training_plan_direct_write' in mcp_oauth._login_page(params).body
    assert PLAN_DIRECT_SCOPE in mcp_oauth._consented_scopes({**params, "approve_training_plan_direct_write": "yes"})
    old = {**params, "scope": f"mcp:read {PLAN_WRITE_SCOPE}"}
    assert PLAN_DIRECT_SCOPE not in mcp_oauth._consented_scopes({**old, "approve_training_plan_direct_write": "yes"})


def test_mcp_oauth_metadata_is_available_when_enabled(monkeypatch):
    from planner_core.config import get_settings

    monkeypatch.setenv("MCP_HTTP_ENABLED", "true")
    monkeypatch.setenv("MCP_OAUTH_ENABLED", "true")
    monkeypatch.setenv("MCP_PUBLIC_BASE_URL", "https://mcp.example.test")
    get_settings.cache_clear()
    client = TestClient(create_app())
    metadata = client.get("/.well-known/oauth-authorization-server")
    issuer_metadata = client.get("/.well-known/oauth-authorization-server/oauth")
    resource = client.get("/.well-known/oauth-protected-resource/mcp")
    assert metadata.status_code == 200
    google_metadata = client.get("/oauth/.well-known/oauth-authorization-server")
    for response in (issuer_metadata, google_metadata):
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/json")
        assert response.json() == metadata.json()
    assert metadata.json()["token_endpoint_auth_methods_supported"] == ["none"]
    assert metadata.json()["code_challenge_methods_supported"] == ["S256"]
    assert resource.json()["resource"] == "https://mcp.example.test/mcp"
    challenge = client.post("/mcp", json={})
    assert challenge.status_code == 401
    assert challenge.headers["www-authenticate"] == 'Bearer resource_metadata="https://mcp.example.test/.well-known/oauth-protected-resource/mcp"'
    get_settings.cache_clear()


def test_authorization_and_token_reject_missing_or_wrong_resource_before_db(monkeypatch):
    from planner_core.config import get_settings

    monkeypatch.setenv("MCP_HTTP_ENABLED", "true")
    monkeypatch.setenv("MCP_OAUTH_ENABLED", "true")
    monkeypatch.setenv("MCP_PUBLIC_BASE_URL", "https://mcp.example.test")
    get_settings.cache_clear()
    with TestClient(create_app()) as client:
        for resource in (None, "https://other.example.test/mcp"):
            params = {"response_type": "code", "code_challenge_method": "S256"}
            if resource is not None:
                params["resource"] = resource
            response = client.get("/oauth/authorize", params=params)
            assert response.status_code == 400
            assert response.json()["error"] == "invalid_target"
            response = client.post("/oauth/token", data={"grant_type": "authorization_code", **({"resource": resource} if resource else {})})
            assert response.status_code == 400
            assert response.json()["error"] == "invalid_target"
    get_settings.cache_clear()


def test_authorize_requires_registered_redirect_and_pkce(monkeypatch):
    from planner_core.config import get_settings
    from sqlalchemy import create_engine, delete
    from sqlalchemy.engine import make_url
    from sqlalchemy.orm import sessionmaker
    from server.api.routes import mcp_oauth
    from planner_core.database.models import McpOAuthClient

    test_url = os.environ.get("GAITLOGIC_COACH_CHAT_TEST_DATABASE_URL")
    if not test_url:
        pytest.skip("isolated MySQL test database is not configured")
    parsed = make_url(test_url)
    if parsed.get_backend_name() != "mysql" or parsed.host not in {"127.0.0.1", "localhost"} or not (parsed.database or "").startswith("gaitlogic_test_"):
        pytest.fail("OAuth integration test requires a local gaitlogic_test_* MySQL database")
    engine = create_engine(test_url)
    monkeypatch.setattr(mcp_oauth, "SessionLocal", sessionmaker(bind=engine))

    monkeypatch.setenv("MCP_HTTP_ENABLED", "true")
    monkeypatch.setenv("MCP_OAUTH_ENABLED", "true")
    get_settings.cache_clear()
    client = TestClient(create_app())
    registration = client.post("/oauth/register", json={"client_name": "test", "redirect_uris": ["https://chatgpt.com/callback"]})
    assert registration.status_code == 201
    client_id = registration.json()["client_id"]
    try:
        response = client.get("/oauth/authorize", params={"response_type": "code", "client_id": client_id, "redirect_uri": "https://chatgpt.com/callback", "scope": "mcp:read", "resource": get_settings().mcp_public_base_url.rstrip("/") + "/mcp", "code_challenge": _challenge("v" * 43), "code_challenge_method": "S256"})
        assert response.status_code == 200
        assert "登录并授权" in response.text
    finally:
        with engine.begin() as connection:
            connection.execute(delete(McpOAuthClient).where(McpOAuthClient.client_id == client_id))
        get_settings.cache_clear()
        engine.dispose()


def test_authorization_page_preserves_escaped_oauth_fields_and_errors():
    from server.api.routes.mcp_oauth import _login_page

    page = _login_page({"state": '"<script>', "untrusted": "ignored"}, '<unsafe>')
    body = page.body.decode('utf-8')
    assert 'name="state" value="&quot;&lt;script&gt;"' in body
    assert '&lt;unsafe&gt;' in body
    assert 'name="untrusted"' not in body
    assert 'name="approve" value="yes" required' in body
    assert 'name="password"' in body


@pytest.mark.parametrize("host", [
    "oauth-redirect.googleusercontent.com",
    "oauth-redirect-test.googleusercontent.com",
    "oauth-redirect-sandbox.googleusercontent.com",
])
@pytest.mark.parametrize("prefix", ["r", "a"])
def test_google_official_callback_is_allowed(monkeypatch, host, prefix):
    from planner_core.config import Settings
    from server.api.routes import mcp_oauth

    settings = Settings(MCP_OAUTH_ALLOWED_REDIRECT_HOSTS=host)
    monkeypatch.setattr(mcp_oauth, "get_settings", lambda: settings)
    assert mcp_oauth._allowed_redirect_uri(f"https://{host}/{prefix}/synthetic-app_1")


@pytest.mark.parametrize("uri", [
    "https://oauth-redirect.googleusercontent.com.evil.test/r/app",
    "https://evil.oauth-redirect.googleusercontent.com/r/app",
    "https://evil.googleusercontent.com/r/app",
    "https://oauth-redirect.googleusercontent.com@evil.test/r/app",
    "https://evil.test@oauth-redirect.googleusercontent.com/r/app",
    "http://oauth-redirect.googleusercontent.com/r/app",
    "https://oauth-redirect.googleusercontent.com:8443/r/app",
    "https://oauth-redirect.googleusercontent.com/r/",
    "https://oauth-redirect.googleusercontent.com/r/..",
    "https://oauth-redirect.googleusercontent.com/r/%2e%2e",
    "https://oauth-redirect.googleusercontent.com/r/app/../other",
    "https://oauth-redirect.googleusercontent.com/other/app",
    "https://oauth-redirect.googleusercontent.com/r/app?redirect=https://evil.test",
    "https://oauth-redirect.googleusercontent.com/r/app#fragment",
    "https://unrelated.example.test/r/app",
])
def test_google_dcr_rejects_invalid_callback(monkeypatch, uri):
    from planner_core.config import Settings
    from server.api.routes import mcp_oauth
    from fastapi import FastAPI

    settings = Settings(MCP_HTTP_ENABLED=True, MCP_OAUTH_ENABLED=True,
                        MCP_OAUTH_ALLOWED_REDIRECT_HOSTS="googleusercontent.com,oauth-redirect.googleusercontent.com")
    monkeypatch.setattr(mcp_oauth, "get_settings", lambda: settings)
    app = FastAPI()
    app.include_router(mcp_oauth.router)
    response = TestClient(app).post("/oauth/register", json={"redirect_uris": [uri]})
    assert response.status_code == 400
    assert response.json()["error"] == "invalid_redirect_uri"


def test_google_callback_requires_explicit_host_configuration(monkeypatch):
    from planner_core.config import Settings
    from server.api.routes import mcp_oauth

    monkeypatch.setattr(mcp_oauth, "get_settings", lambda: Settings(MCP_OAUTH_ALLOWED_REDIRECT_HOSTS="chatgpt.com"))
    assert not mcp_oauth._allowed_redirect_uri("https://oauth-redirect.googleusercontent.com/r/app")
    assert mcp_oauth._allowed_redirect_uri("https://chatgpt.com/callback")


@pytest.mark.parametrize("method", ["client_secret_basic", "client_secret_post"])
def test_dcr_does_not_claim_unsupported_client_authentication(monkeypatch, method):
    from planner_core.config import Settings
    from server.api.routes import mcp_oauth
    from fastapi import FastAPI

    settings = Settings(MCP_HTTP_ENABLED=True, MCP_OAUTH_ENABLED=True,
                        MCP_OAUTH_ALLOWED_REDIRECT_HOSTS="oauth-redirect.googleusercontent.com")
    monkeypatch.setattr(mcp_oauth, "get_settings", lambda: settings)
    app = FastAPI()
    app.include_router(mcp_oauth.router)
    response = TestClient(app).post("/oauth/register", json={
        "redirect_uris": ["https://oauth-redirect.googleusercontent.com/r/app"],
        "token_endpoint_auth_method": method,
    })
    assert response.status_code == 400
    assert response.json()["error"] == "invalid_client_metadata"
