"""The local, stdio-only GaitLogic MCP server for v0.15-A."""

from __future__ import annotations

from typing import Annotated, Literal
from datetime import date
from mcp.types import ToolAnnotations

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field, ValidationError

from server.knowledge_retrieval.enums import KnowledgeCategory
from server.agent.tools.knowledge_tools import RetrieveTrainingKnowledgeInput
from server.mcp.adapters import DependenciesFactory, KnowledgeToolFactory, McpToolAdapter
from server.mcp.context import McpExecutionContext
from server.mcp.catalog import EXPLICIT_SYNC_ARGUMENTS, EXPLICIT_SYNC_SCOPE, INTELLIGENCE_ARGUMENTS, MANAGEMENT_READ_ARGUMENTS, MANAGEMENT_WRITE_ARGUMENTS, MCP_SERVER_VERSION, PLAN_WRITE_ARGUMENTS, TOOL_ARGUMENTS
from server.common.exceptions import AppError
from server.services.explicit_sync_service import ExplicitSyncReceipt, request_activity_sync
from server.mcp.training_management import register_management_tools
from server.mcp.catalog import CHANGESET_ARGUMENTS
from server.mcp.intelligence import register_intelligence_tools
from server.mcp.training_plan import register_plan_tools
from server.mcp.knowledge import McpKnowledgeResourceService, register_knowledge_primitives
from server.mcp.schemas import (
    McpKnowledgeRetrievalResult,
    McpRecentTrainingResult,
    McpRunnerStateResult,
    McpTodayPlanResult,
)
from server.mcp.facts_v2 import McpRecoveryTrendResult, McpTrainingDetailResult
from server.schemas.training_plan_write import MAX_OPERATIONS, SingleWorkoutProposalInput


class GaitLogicMcpServer(MCPServer):
    """MCPServer with explicit closed-world argument validation.

    MCP SDK v2 derives function argument models with Pydantic's permissive
    default for unknown keys.  The public MCP boundary must be stricter: client
    arguments are a closed schema and may never smuggle identity fields through
    a tool call.
    """

    _ARGUMENT_NAMES = {**TOOL_ARGUMENTS, **PLAN_WRITE_ARGUMENTS, **INTELLIGENCE_ARGUMENTS,
                       **MANAGEMENT_READ_ARGUMENTS, **MANAGEMENT_WRITE_ARGUMENTS, **EXPLICIT_SYNC_ARGUMENTS, **CHANGESET_ARGUMENTS}

    async def list_tools(self):
        tools = await super().list_tools()
        return [tool.model_copy(update={"input_schema": _inline_schema(tool.input_schema)})
                if tool.name in {"propose_training_plan", "write_training_plan", "list_activities", "preview_workout_specification", "propose_training_management", "propose_training_plan_changes"} else tool for tool in tools]

    async def call_tool(self, name, arguments, context=None):
        allowed = self._ARGUMENT_NAMES.get(name)
        if allowed is not None:
            if set(arguments) - allowed:
                raise ToolError("INVALID_ARGUMENT")
            if name in {"propose_training_plan", "write_training_plan"}:
                ops = arguments.get("operations")
                if isinstance(ops, list) and (not 1 <= len(ops) <= MAX_OPERATIONS or any(
                    isinstance(op, dict) and op.get("operation") not in ("CREATE", "UPDATE") for op in ops
                )):
                    raise ToolError("UNSUPPORTED_OPERATION")
                try:
                    if "dry_run" in arguments and type(arguments["dry_run"]) is not bool:
                        raise ValueError("Boolean required")
                    SingleWorkoutProposalInput.model_validate({k: v for k, v in arguments.items() if k != "dry_run"})
                except (ValidationError, ValueError):
                    raise ToolError("INVALID_ARGUMENT") from None
            if name == "get_recent_training":
                for key, lower, upper in (("days", 1, 90), ("limit", 1, 20)):
                    value = arguments.get(key)
                    if value is not None and (
                        isinstance(value, bool)
                        or not isinstance(value, int)
                        or not lower <= value <= upper
                    ):
                        raise ToolError("INVALID_ARGUMENT")
            if name == 'get_recovery_trend':
                value = arguments.get('days', 7)
                if type(value) is not int or not 1 <= value <= 28:
                    raise ToolError('INVALID_ARGUMENT')
            if name == "retrieve_training_knowledge":
                try:
                    RetrieveTrainingKnowledgeInput.model_validate(
                        {
                            "query": arguments.get("query"),
                            "top_k": arguments.get("top_k", 4),
                            "categories": arguments.get("categories", []),
                            "tags": arguments.get("tags", []),
                            "language": arguments.get("language", "zh-CN"),
                        }
                    )
                except Exception:
                    raise ToolError("INVALID_ARGUMENT") from None
        return await super().call_tool(name, arguments, context)


def _inline_schema(schema):
    definitions = schema.get("$defs", {})

    def expand(value):
        if isinstance(value, list):
            return [expand(item) for item in value]
        if not isinstance(value, dict):
            return value
        if "$ref" in value:
            name = value["$ref"].removeprefix("#/$defs/")
            return {**expand(definitions[name]), **expand({k: v for k, v in value.items() if k != "$ref"})}
        # Discriminator mappings also contain refs; the literal `kind` on
        # each expanded oneOf member already expresses the same constraint.
        return {k: expand(v) for k, v in value.items() if k not in {"$defs", "discriminator"}}

    return expand(schema)


def create_mcp_server(
    execution_context: McpExecutionContext | None = None,
    *,
    dependencies_factory: DependenciesFactory | None = None,
    knowledge_tool_factory: KnowledgeToolFactory | None = None,
    knowledge_resource_service: McpKnowledgeResourceService | None = None,
    enable_plan_write: bool = False,
    enable_direct_write: bool = False,
    enable_training_intelligence: bool = False,
    enable_management: bool = False,
    enable_management_write: bool = False,
    enable_changes: bool = False,
    enable_explicit_sync: bool = False,
) -> MCPServer:
    """Create MCP with authenticated facts and independently gated operations.

    A production remote host must supply authenticated context in v0.15-B.  The
    command-line default purposely runs without identity, allowing protocol
    discovery while safely refusing all user-scoped reads.
    """

    context = execution_context or McpExecutionContext.unauthenticated_stdio()
    adapter = (
        McpToolAdapter(
            context,
            dependencies_factory=dependencies_factory,
            knowledge_tool_factory=knowledge_tool_factory,
        )
        if dependencies_factory is not None
        else McpToolAdapter(context, knowledge_tool_factory=knowledge_tool_factory)
    )
    mcp = GaitLogicMcpServer(
        name="gaitlogic-readonly",
        title="GaitLogic Planner",
        description=("Training facts, user-approved local plan proposals and separately authorized direct plan writes."
                     if enable_plan_write and enable_direct_write else
                     "Training facts and user-approved local plan proposals." if enable_plan_write else
                     "GaitLogic training facts. Some reads may enqueue a background device sync; no plan changes."),
        version=MCP_SERVER_VERSION,
    )

    @mcp.tool(
        name="get_today_plan",
        description="Read today's plan for the trusted execution identity without changing it.",
        structured_output=True,
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False),
    )
    def get_today_plan() -> McpTodayPlanResult:
        return adapter.get_today_plan()

    @mcp.tool(
        name="get_recent_training",
        description="Read existing training facts; may enqueue background Garmin cache sync if enabled. No plan/manual-input edits. Returns independent sync status and data freshness without waiting for Garmin. For stable pagination use cursor='first' then next_cursor with identical ranges. Summaries cover the full window; zero key sessions is not absence of hard training when classification coverage is incomplete.",
        structured_output=True,
        annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=True),
    )
    def get_recent_training(
        days: Annotated[int, Field(ge=1, le=90)] = 7,
        limit: Annotated[int, Field(ge=1, le=20)] = 20,
        cursor: Annotated[str | None, Field(max_length=2048)] = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> McpRecentTrainingResult:
        return adapter.get_recent_training(days=days, limit=limit, cursor=cursor, start_date=start_date, end_date=end_date)

    @mcp.tool(
        name="get_runner_state",
        description="Read current deterministic Runner State. Optional Garmin scores are per-activity, not sRPE, acute/chronic load or recovery clearance. May enqueue background Garmin activity cache sync if enabled; returns existing facts without waiting. Does not change plans or manual input.",
        structured_output=True,
        annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=True),
    )
    def get_runner_state() -> McpRunnerStateResult:
        return adapter.get_runner_state()

    @mcp.tool(
        name="retrieve_training_knowledge",
        description="Retrieve canonical training-knowledge references without reading runner data or changing a plan.",
        structured_output=True,
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False),
    )
    def retrieve_training_knowledge(
        query: Annotated[str, Field(min_length=1, max_length=4000)],
        top_k: Annotated[int, Field(ge=1, le=6)] = 4,
        categories: list[KnowledgeCategory] | None = None,
        tags: list[str] | None = None,
        language: Literal["zh-CN", "en-US"] = "zh-CN",
    ) -> McpKnowledgeRetrievalResult:
        return adapter.retrieve_training_knowledge(
            query=query,
            top_k=top_k,
            categories=[item.value for item in categories or []],
            tags=tags,
            language=language,
        )

    @mcp.tool(name='get_training_detail', description='Read a workout_log or external_activity reference. May enqueue background Garmin activity cache sync if enabled; no plan or manual-input changes. Select activity_ref for multi-activity logs. Legacy segments may be rollups; use normalized_segments with segment_validation.detail_status. Race labels require explicit source, not distance or pace. Activity RPE is not session RPE. No GPS or raw payload.', structured_output=True,
              annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=True))
    def get_training_detail(record_ref: Annotated[str, Field(pattern=r'^(workout_log|external_activity):[1-9][0-9]{0,17}$')],
        activity_ref: Annotated[str | None, Field(pattern=r'^external_activity:[1-9][0-9]{0,17}$')] = None) -> McpTrainingDetailResult:
        return adapter.get_training_detail(record_ref=record_ref, activity_ref=activity_ref)

    @mcp.tool(name='get_recovery_trend', description='Read up to 28 calendar days of stored recovery facts. Requires mcp:recovery:read consent. May enqueue background recovery cache sync only if user also enabled automatic recovery sync. Returns existing facts plus freshness; does not wait or change manual input. No health text notes.', structured_output=True,
              annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=True))
    def get_recovery_trend(days: Annotated[int, Field(ge=1, le=28)] = 7, start_date: date | None = None, end_date: date | None = None) -> McpRecoveryTrendResult:
        return adapter.get_recovery_trend(days=days,start_date=start_date,end_date=end_date)

    if enable_plan_write:
        register_plan_tools(mcp, context, enable_direct_write=enable_direct_write)
    if enable_training_intelligence:
        register_intelligence_tools(mcp, context)
    if enable_management:
        register_management_tools(mcp, context, write_enabled=enable_plan_write and enable_management_write,
                                  changes_enabled=enable_changes)
    if enable_explicit_sync:
        @mcp.tool(description='Explicitly queue a Garmin activity sync for 1–7 inclusive Asia/Shanghai dates within the latest 28 days. Requires separate consent. Does not fetch inline, change a plan, or sync recovery. Reuse the request ID to inspect the same receipt.',
                  annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=True),
                  structured_output=True)
        def request_training_sync(provider: Literal['garmin'], scope: Literal['activities'],
                                  start_date: date, end_date: date,
                                  client_request_id: Annotated[str, Field(min_length=8, max_length=128)]) -> ExplicitSyncReceipt:
            identity = context.identity_provider()
            if identity is None or context.session_factory is None:
                raise ToolError('AUTHENTICATION_REQUIRED')
            if not {'mcp:read', EXPLICIT_SYNC_SCOPE} <= identity.scopes:
                raise ToolError('INSUFFICIENT_PERMISSION')
            try:
                with context.session_factory() as db:
                    result = request_activity_sync(db, identity.user_id, start_date, end_date, client_request_id,
                                                   grant_row_id=identity.oauth_grant_row_id)
                    db.commit()
                return result
            except AppError as exc:
                raise ToolError(str(exc.error_code or 'SYNC_UNAVAILABLE')) from None
            except Exception:
                raise ToolError('SYNC_UNAVAILABLE') from None
    register_knowledge_primitives(mcp, knowledge_resource_service or McpKnowledgeResourceService(),
                                  plan_write=enable_plan_write, direct_write=enable_direct_write,
                                  intelligence=enable_training_intelligence, management=enable_management,
                                  management_write=enable_management and enable_plan_write and enable_management_write,
                                  changes=enable_management and enable_plan_write and enable_management_write and enable_changes,
                                  explicit_sync=enable_explicit_sync)

    return mcp


mcp = create_mcp_server()


def main() -> None:
    """Run only the stdio transport; stdout remains reserved for MCP messages."""

    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
