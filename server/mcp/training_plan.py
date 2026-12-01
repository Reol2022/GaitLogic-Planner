from datetime import date
import logging
from typing import Annotated
from uuid import UUID

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from server.common.exceptions import AppError
from server.mcp.catalog import PLAN_WRITE_SCOPE
from server.schemas.training_plan_write import LocalPlanRead, LocalProposalRead, SingleWorkoutOperation
from server.services import training_plan_write_service as service

logger = logging.getLogger(__name__)


def register_plan_tools(mcp, context):
    def run(action, *, write=False, mutate=False):
        identity = context.identity_provider()
        if identity is None or context.session_factory is None:
            raise ToolError("AUTHENTICATION_REQUIRED")
        if "mcp:read" not in identity.scopes or (write and PLAN_WRITE_SCOPE not in identity.scopes):
            raise ToolError("INSUFFICIENT_PERMISSION")
        try:
            with context.session_factory() as db:
                result = action(db, identity.user_id)
                if mutate:
                    db.commit()
            return result
        except AppError as exc:
            raise ToolError(str(exc.error_code or "PLAN_REQUEST_FAILED")) from None

    @mcp.tool(description="Read up to 31 days in the active local training cycle.", structured_output=True,
              annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False))
    def get_training_plan(start_date: date, end_date: date) -> LocalPlanRead:
        return LocalPlanRead.model_validate(run(lambda db, uid: service.query_plan(db, uid, start_date, end_date)))

    @mcp.tool(description="Stage exactly one CREATE or UPDATE. This cannot approve or change the calendar.",
              structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False))
    def propose_training_plan(operations: Annotated[list[SingleWorkoutOperation], Field(min_length=1, max_length=1)],
                              client_request_id: Annotated[str, Field(min_length=8, max_length=128)]) -> LocalProposalRead:
        if len(operations) != 1:
            raise ToolError("UNSUPPORTED_OPERATION")
        return LocalProposalRead.model_validate(run(
            lambda db, uid: service.propose(db, uid, operations[0], client_request_id), write=True, mutate=True))

    @mcp.tool(description="Apply only an existing, unchanged proposal previously approved in GaitLogic by the user.",
              structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False))
    def apply_training_plan(proposal_ref: UUID, content_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]) -> LocalProposalRead:
        result = run(lambda db, uid: service.apply(db, uid, str(proposal_ref), content_hash), write=True, mutate=True)
        receipt = result.get("result") or {}
        workout = receipt.get("workout") or {}
        logger.info("mcp_local_plan_apply proposal=%s state=%s code=%s workout=%s revision=%s",
                    proposal_ref, result["state"], receipt.get("code"), workout.get("workout_id"), workout.get("revision"))
        return LocalProposalRead.model_validate(result)

    @mcp.tool(description="Read a local training-plan proposal and its persisted result.", structured_output=True,
              annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False))
    def get_training_plan_proposal_status(proposal_ref: UUID) -> LocalProposalRead:
        return LocalProposalRead.model_validate(run(lambda db, uid: service.status(db, uid, str(proposal_ref)), write=True))
