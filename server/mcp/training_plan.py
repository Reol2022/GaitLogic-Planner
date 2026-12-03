from datetime import date
import logging
from typing import Annotated
from uuid import UUID

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field, JsonValue
from sqlalchemy.exc import SQLAlchemyError

from server.common.exceptions import AppError
from server.mcp.catalog import CHANGESET_SCOPE, MANAGEMENT_SCOPE, PLAN_DIRECT_SCOPE, PLAN_WRITE_SCOPE
from server.schemas.training_plan_write import MAX_OPERATIONS, LocalPlanRead, LocalProposalRead, SingleWorkoutOperation
from server.services import training_plan_write_service as service

logger = logging.getLogger(__name__)


def register_plan_tools(mcp, context, *, enable_direct_write=False):
    def run(action, *, scope=None, mutate=False):
        identity = context.identity_provider()
        if identity is None or context.session_factory is None:
            raise ToolError("AUTHENTICATION_REQUIRED")
        if "mcp:read" not in identity.scopes or (scope and scope not in identity.scopes):
            raise ToolError("INSUFFICIENT_PERMISSION")
        try:
            with context.session_factory() as db:
                result = action(db, identity.user_id)
                if mutate:
                    db.commit()
            return result
        except AppError as exc:
            raise ToolError(str(exc.error_code or "PLAN_REQUEST_FAILED")) from None
        except SQLAlchemyError:
            logger.warning("mcp_local_plan_database_failed")
            raise ToolError("PLAN_DATABASE_UNAVAILABLE") from None

    @mcp.tool(description="Read up to 31 inclusive days in the active or specified owned cycle. Find cycle_id via list_training_cycles; historical cycles are read-only.", structured_output=True,
              annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False))
    def get_training_plan(start_date: date, end_date: date,
                          cycle_id: Annotated[int | None, Field(strict=True, gt=0)] = None) -> LocalPlanRead:
        return LocalPlanRead.model_validate(run(lambda db, uid: service.query_plan(db, uid, start_date, end_date, cycle_id)))

    @mcp.tool(description="Stage one or up to 14 CREATE/UPDATE operations across at most 7 calendar days. Does not approve or change the calendar. Repeats include each child in the final repetition; for no final recovery, put the last RUN after the repeat.",
              structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False))
    def propose_training_plan(operations: Annotated[list[SingleWorkoutOperation], Field(min_length=1, max_length=MAX_OPERATIONS)],
                              client_request_id: Annotated[str, Field(min_length=8, max_length=128)]) -> LocalProposalRead:
        return LocalProposalRead.model_validate(run(
            lambda db, uid: service.propose(db, uid, operations, client_request_id), scope=PLAN_WRITE_SCOPE, mutate=True))

    @mcp.tool(description="Apply only an existing, unchanged proposal previously approved in GaitLogic by the user.",
              structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False))
    def apply_training_plan(proposal_ref: UUID, content_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]) -> LocalProposalRead:
        scopes = getattr(context.identity_provider(), 'scopes', ())
        allowed = MANAGEMENT_SCOPE in scopes
        result = run(lambda db, uid: service.apply(db, uid, str(proposal_ref), content_hash, management_allowed=allowed,
                                                  changes_allowed=allowed and CHANGESET_SCOPE in scopes), scope=PLAN_WRITE_SCOPE, mutate=True)
        receipt = result.get("result") or {}
        workout = receipt.get("workout") or {}
        logger.info("mcp_local_plan_apply proposal=%s state=%s code=%s workout=%s revision=%s",
                    proposal_ref, result["state"], receipt.get("code"), workout.get("workout_id"), workout.get("revision"))
        return LocalProposalRead.model_validate(result)

    @mcp.tool(description="Read a local training-plan proposal and its persisted result.", structured_output=True,
              annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False))
    def get_training_plan_proposal_status(proposal_ref: UUID) -> LocalProposalRead:
        scopes = getattr(context.identity_provider(), "scopes", ())
        scope = PLAN_WRITE_SCOPE if PLAN_WRITE_SCOPE in scopes else PLAN_DIRECT_SCOPE
        return LocalProposalRead.model_validate(run(lambda db, uid: service.status(db, uid, str(proposal_ref)), scope=scope))

    @mcp.tool(description="Read effective local plan write policy and capabilities; never changes authorization.", structured_output=True,
              annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False))
    def get_training_plan_write_capabilities() -> dict[str, JsonValue]:
        scopes = set(getattr(context.identity_provider(), "scopes", ())) & {"mcp:read", PLAN_WRITE_SCOPE, PLAN_DIRECT_SCOPE}

        def capabilities(db, uid):
            mode = service.policy(db, uid)
            cycle = service.cycle_for(db, uid)
            day = service.today()
            direct = enable_direct_write and mode == "DIRECT_WRITE" and PLAN_DIRECT_SCOPE in scopes and service.inside(cycle, day)
            return {"mode": mode, "token_scopes": sorted(scopes),
                    "direct_write_allowed": direct,
                    "approval_available": mode != "DISABLED" and PLAN_WRITE_SCOPE in scopes,
                    "approval_required_for_proposals": True, "max_operations": MAX_OPERATIONS, "max_batch_days": 7,
                    "supports_batch": True, "supports_multiple_sessions": True, "supports_structured_workout": True,
                    "writable_from": day.isoformat() if service.inside(cycle, day) else None,
                    "writable_through": (cycle.actual_end_date or cycle.end_date).isoformat() if service.inside(cycle, day) else None}

        return run(capabilities)

    if enable_direct_write:
        @mcp.tool(description="Write an atomic local CREATE/UPDATE batch only with prior owner opt-in and direct-write OAuth consent. Use dry_run to preview without writing. No final recovery unless included in the structured steps; repeats execute all children on all iterations.",
                  structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False))
        def write_training_plan(operations: Annotated[list[SingleWorkoutOperation], Field(min_length=1, max_length=MAX_OPERATIONS)],
                                client_request_id: Annotated[str, Field(min_length=8, max_length=128)],
                                dry_run: bool = False) -> dict[str, JsonValue]:
            result = run(lambda db, uid: service.direct_write(db, uid, operations, client_request_id, dry_run=dry_run),
                         scope=PLAN_DIRECT_SCOPE, mutate=not dry_run)
            logger.info("mcp_local_plan_direct state=%s batch=%s", result["state"], result.get("proposal_ref"))
            return result
