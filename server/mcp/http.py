"""GaitLogic-authenticated Streamable HTTP transport for the read-only MCP server.

This is intentionally *not* an MCP OAuth 2.1 authorization-server
implementation. It validates short-lived, audience-bound GaitLogic MCP tokens
and injects the resulting identity into the existing MCP adapter.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import logging
import json

from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from planner_core.config import Settings, get_settings
from planner_core.database.models import McpOAuthGrant, UserAccount
from planner_core.database.session import SessionLocal
from server.mcp.context import (
    McpExecutionContext,
    McpRequestIdentity,
    activate_mcp_identity,
    get_active_mcp_identity,
)
from server.mcp.errors import McpErrorCode
from server.mcp.adapters import KnowledgeToolFactory
from server.mcp.knowledge import McpKnowledgeResourceService
from server.mcp.server import create_mcp_server
from server.mcp.catalog import MCP_SERVER_VERSION
from server.observability.factory import get_configured_tracer
from server.observability.tracing import SafeTracer
from server.services.auth_service import McpTokenValidationError, decode_mcp_access_token


logger = logging.getLogger(__name__)
SessionFactory = Callable[[], Session]
DependenciesFactory = Callable[[Session], object]


@dataclass(frozen=True)
class McpHttpDependencies:
    """Trusted HTTP transport dependencies; no client supplies these values."""

    settings: Settings
    session_factory: SessionFactory = SessionLocal
    tracer: SafeTracer | None = None
    dependencies_factory: DependenciesFactory | None = None
    knowledge_tool_factory: KnowledgeToolFactory | None = None
    knowledge_resource_service: McpKnowledgeResourceService | None = None

    @property
    def active_tracer(self) -> SafeTracer:
        return self.tracer or get_configured_tracer()


def _safe_error(status_code: int, code: McpErrorCode, *, settings: Settings | None = None) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else {}
    if status_code == 401 and settings is not None and settings.mcp_oauth_enabled:
        resource_metadata = f"{settings.mcp_public_base_url.rstrip('/')}/.well-known/oauth-protected-resource/mcp"
        headers["WWW-Authenticate"] = f'Bearer resource_metadata="{resource_metadata}"'
    return JSONResponse(status_code=status_code, content={"code": code.value}, headers=headers)


def _scope_challenge(settings: Settings, required_scope: str = "mcp:recovery:read") -> JSONResponse:
    metadata = f"{settings.mcp_public_base_url.rstrip('/')}/.well-known/oauth-protected-resource/mcp"
    return JSONResponse(status_code=403, content={
        "code": McpErrorCode.INSUFFICIENT_PERMISSION.value,
        "required_scope": required_scope,
        "reauthorization_required": True,
    }, headers={"WWW-Authenticate": (
        f'Bearer error="insufficient_scope", scope="mcp:read {required_scope}", '
        f'resource_metadata="{metadata}"'
    ), "Cache-Control": "no-store"})


class McpHttpSecurityMiddleware:
    """Origin validation and Bearer identity injection outside the MCP protocol app."""

    def __init__(self, app: ASGIApp, dependencies: McpHttpDependencies) -> None:
        self.app = app
        self.dependencies = dependencies

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # This app is mounted last at the root so the SDK keeps /mcp intact.
        # Its auth middleware must not claim unrelated, unmatched REST paths.
        path = scope.get('path', '')
        root_path = scope.get('root_path', '')
        if root_path and path.startswith(root_path):
            relative = path[len(root_path):]
            if not relative or relative.startswith('/'):
                path = relative
        if path not in {'/mcp', '/mcp/'}:
            await JSONResponse(status_code=404, content={
                'code': 'NOT_FOUND', 'message': '接口不存在或当前服务版本尚未提供。',
            }, headers={'Cache-Control': 'no-store'})(scope, receive, send)
            return

        original_send = send
        async def versioned_send(message):
            if message['type'] == 'http.response.start':
                headers = [(k, v) for k, v in message.get('headers', []) if k.lower() != b'x-gaitlogic-mcp-version']
                message = {**message, 'headers': [*headers, (b'x-gaitlogic-mcp-version', MCP_SERVER_VERSION.encode('ascii'))]}
            await original_send(message)
        send = versioned_send

        request = Request(scope, receive=receive)
        tracer = self.dependencies.active_tracer
        handle = tracer.start_trace()
        with tracer.span(
            handle,
            component="mcp.http",
            operation="request",
            metadata={"transport": "streamable_http"},
            root=True,
        ) as root:
            origin = request.headers.get("origin")
            if origin and origin.rstrip("/") not in self.dependencies.settings.mcp_allowed_origins_list:
                root.set_status("FAILED", error_code=McpErrorCode.INVALID_ORIGIN.value)
                root.add_metadata(status="FAILED", failure_category=McpErrorCode.INVALID_ORIGIN.value)
                await _safe_error(403, McpErrorCode.INVALID_ORIGIN)(scope, receive, send)
                return

            with tracer.span(
                handle,
                component="auth",
                operation="validate",
                metadata={"transport": "streamable_http"},
            ) as auth_span:
                from starlette.concurrency import run_in_threadpool
                identity, error = await run_in_threadpool(self._authenticate, request)
                if error is not None:
                    auth_span.set_status("FAILED", error_code=error.value)
                    auth_span.add_metadata(
                        auth_status="FAILED", status="FAILED", failure_category=error.value
                    )
                    root.set_status("FAILED", error_code=error.value)
                    root.add_metadata(status="FAILED", failure_category=error.value)
                    await _safe_error(401, error, settings=self.dependencies.settings)(scope, receive, send)
                    return
                auth_span.add_metadata(auth_status="SUCCEEDED", status="SUCCEEDED")

            assert identity is not None
            if self.dependencies.settings.security_controls_enabled:
                from server.security.admission import consume
                from server.security.middleware import rejection
                from server.common.exceptions import AppError
                try:
                    await run_in_threadpool(consume, self.dependencies.session_factory,
                        [('mcp', f'user:{identity.user_id}')], settings=self.dependencies.settings)
                except AppError as exc:
                    await rejection(exc)(scope, receive, send)
                    return
            from server.mcp.catalog import CHANGESET_SCOPE, EXPLICIT_SYNC_SCOPE, MANAGEMENT_SCOPE, PLAN_DIRECT_SCOPE, PLAN_WRITE_SCOPE, PLAN_WRITE_SCOPED
            plan_scope_missing = (self.dependencies.settings.mcp_oauth_enabled
                and self.dependencies.settings.mcp_training_plan_write_enabled and PLAN_WRITE_SCOPE not in identity.scopes)
            direct_scope_missing = (self.dependencies.settings.mcp_oauth_enabled
                and self.dependencies.settings.mcp_training_plan_write_enabled
                and self.dependencies.settings.mcp_training_plan_direct_write_enabled and PLAN_DIRECT_SCOPE not in identity.scopes)
            management_missing = (self.dependencies.settings.mcp_oauth_enabled and self.dependencies.settings.mcp_training_plan_write_enabled
                and self.dependencies.settings.mcp_training_management_enabled and self.dependencies.settings.mcp_training_management_write_enabled
                and not {PLAN_WRITE_SCOPE, MANAGEMENT_SCOPE} <= identity.scopes)
            sync_missing = (self.dependencies.settings.mcp_oauth_enabled and self.dependencies.settings.garmin_smart_sync_enabled
                            and self.dependencies.settings.mcp_explicit_sync_enabled and EXPLICIT_SYNC_SCOPE not in identity.scopes)
            changes_enabled = (self.dependencies.settings.mcp_plan_changes_enabled
                and self.dependencies.settings.mcp_training_plan_write_enabled and self.dependencies.settings.mcp_training_management_enabled
                and self.dependencies.settings.mcp_training_management_write_enabled)
            if (request.method == "POST" and (changes_enabled or self.dependencies.settings.security_controls_enabled or plan_scope_missing or direct_scope_missing or management_missing or sync_missing
                or (self.dependencies.settings.mcp_oauth_enabled and "mcp:recovery:read" not in identity.scopes))):
                # Inspect only a bounded in-memory RPC envelope. Replay it for
                # the SDK unchanged; never trust Mcp-Name headers or log a body.
                chunks = []
                size = 0
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > 1024 * 1024:
                        await _safe_error(413, McpErrorCode.INVALID_ARGUMENT)(scope, receive, send)
                        return
                    chunks.append(chunk)
                body = b"".join(chunks)
                try:
                    payload = json.loads(body)
                except (ValueError, UnicodeError):
                    payload = None
                params = payload.get("params") if isinstance(payload, dict) else None
                if (self.dependencies.settings.mcp_oauth_enabled and "mcp:recovery:read" not in identity.scopes
                    and isinstance(payload, dict) and payload.get("method") == "tools/call"
                    and isinstance(params, dict) and params.get("name") == "get_recovery_trend"):
                    root.set_status("FAILED", error_code=McpErrorCode.INSUFFICIENT_PERMISSION.value)
                    await _scope_challenge(self.dependencies.settings)(scope, receive, send)
                    return
                if isinstance(payload, dict) and payload.get("method") == "tools/call" and isinstance(params, dict):
                    name = params.get("name")
                    if (changes_enabled and self.dependencies.settings.mcp_oauth_enabled and name == 'propose_training_plan_changes'
                        and not {PLAN_WRITE_SCOPE, MANAGEMENT_SCOPE, CHANGESET_SCOPE} <= identity.scopes):
                        await _scope_challenge(self.dependencies.settings, f'{PLAN_WRITE_SCOPE} {MANAGEMENT_SCOPE} {CHANGESET_SCOPE}')(scope, receive, send)
                        return
                    if sync_missing and name == 'request_training_sync':
                        await _scope_challenge(self.dependencies.settings, EXPLICIT_SYNC_SCOPE)(scope, receive, send)
                        return
                    if management_missing and name == 'propose_training_management':
                        await _scope_challenge(self.dependencies.settings, f'{PLAN_WRITE_SCOPE} {MANAGEMENT_SCOPE}')(scope, receive, send)
                        return
                    if direct_scope_missing and name == "write_training_plan":
                        await _scope_challenge(self.dependencies.settings, PLAN_DIRECT_SCOPE)(scope, receive, send)
                        return
                    if (plan_scope_missing and isinstance(name, str) and name in PLAN_WRITE_SCOPED
                        and not (name == "get_training_plan_proposal_status" and PLAN_DIRECT_SCOPE in identity.scopes)):
                        await _scope_challenge(self.dependencies.settings, PLAN_WRITE_SCOPE)(scope, receive, send)
                        return
                if (self.dependencies.settings.security_controls_enabled and isinstance(payload, dict)
                    and payload.get('method') == 'tools/call' and isinstance(params, dict)
                    and params.get('name') == 'retrieve_training_knowledge'):
                    try:
                        await run_in_threadpool(consume, self.dependencies.session_factory,
                            [('knowledge', f'user:{identity.user_id}')], settings=self.dependencies.settings)
                    except AppError as exc:
                        await rejection(exc)(scope, receive, send)
                        return
                original_receive = receive
                replayed = False

                async def replay_receive():
                    nonlocal replayed
                    if not replayed:
                        replayed = True
                        return {"type": "http.request", "body": body, "more_body": False}
                    return await original_receive()

                receive = replay_receive
            with activate_mcp_identity(identity):
                await self.app(scope, receive, send)

    def _authenticate(self, request: Request) -> tuple[McpRequestIdentity | None, McpErrorCode | None]:
        authorization = request.headers.get("authorization")
        if authorization is None:
            return None, McpErrorCode.UNAUTHENTICATED
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token or token.strip() != token:
            return None, McpErrorCode.INVALID_TOKEN
        try:
            payload = decode_mcp_access_token(token)
        except McpTokenValidationError as exc:
            return None, McpErrorCode(exc.code)

        session: Session | None = None
        try:
            session = self.dependencies.session_factory()
            grant_id = payload.get("grant_id")
            if not isinstance(grant_id, str) or not grant_id:
                return None, McpErrorCode.INVALID_TOKEN
            grant = session.scalar(select(McpOAuthGrant).where(McpOAuthGrant.grant_id == grant_id))
            if grant is None or grant.revoked_at is not None or grant.user_id != int(payload["sub"]) or grant.resource_uri != payload["aud"]:
                return None, McpErrorCode.INVALID_TOKEN
            user = session.scalar(select(UserAccount).where(UserAccount.id == int(payload["sub"])))
            if user is None or user.status != "active":
                return None, McpErrorCode.INSUFFICIENT_PERMISSION
            return McpRequestIdentity(user_id=user.id, scopes=frozenset(str(payload.get("scope", "")).split()),
                                      oauth_grant_row_id=getattr(grant, 'id', None)), None
        except Exception:
            logger.warning("mcp_http_identity_lookup_failed code=MCP_HTTP_IDENTITY_LOOKUP_FAILED")
            return None, McpErrorCode.INTERNAL_SAFE_ERROR
        finally:
            if session is not None:
                try:
                    session.rollback()
                except Exception:
                    logger.warning("mcp_http_auth_rollback_failed code=MCP_HTTP_AUTH_ROLLBACK_FAILED")
                finally:
                    session.close()


def create_mcp_http_app(
    *,
    dependencies: McpHttpDependencies | None = None,
    json_response: bool = True,
) -> ASGIApp:
    """Create SDK-owned Streamable HTTP with GaitLogic auth as an outer layer."""

    resolved = dependencies or McpHttpDependencies(settings=get_settings())
    context = McpExecutionContext(
        identity_provider=get_active_mcp_identity,
        session_factory=resolved.session_factory,
        tracer=resolved.active_tracer,
        transport="streamable_http",
    )
    server = create_mcp_server(
        context,
        dependencies_factory=resolved.dependencies_factory,
        knowledge_tool_factory=resolved.knowledge_tool_factory,
        knowledge_resource_service=resolved.knowledge_resource_service,
        enable_plan_write=resolved.settings.mcp_oauth_enabled and resolved.settings.mcp_training_plan_write_enabled,
        enable_direct_write=resolved.settings.mcp_oauth_enabled and resolved.settings.mcp_training_plan_write_enabled
            and resolved.settings.mcp_training_plan_direct_write_enabled,
        enable_training_intelligence=resolved.settings.mcp_training_intelligence_enabled,
        enable_management=resolved.settings.mcp_training_management_enabled,
        enable_management_write=resolved.settings.mcp_training_management_write_enabled,
        enable_changes=resolved.settings.mcp_plan_changes_enabled,
        enable_explicit_sync=resolved.settings.mcp_explicit_sync_enabled and resolved.settings.garmin_smart_sync_enabled,
    )
    sdk_app = server.streamable_http_app(
        streamable_http_path="/mcp",
        json_response=json_response,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=resolved.settings.mcp_allowed_hosts_list,
            allowed_origins=resolved.settings.mcp_allowed_origins_list,
        ),
        host=resolved.settings.mcp_http_host,
    )
    return McpHttpSecurityMiddleware(sdk_app, resolved)
