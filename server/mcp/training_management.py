import logging
from typing import Annotated

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field, JsonValue

from server.common.exceptions import AppError
from server.mcp.catalog import CHANGESET_SCOPE, MANAGEMENT_SCOPE, PLAN_WRITE_SCOPE
from server.schemas.plan_changes import PlanChanges
from server.schemas.training_plan_write import LocalProposalRead
from server.schemas.workout_library import TemplateChange, TemplatePage, TemplateRead
from server.services import workout_library_service as service

logger = logging.getLogger(__name__)


def register_management_tools(mcp, context, *, write_enabled, changes_enabled=False):
    def run(action, *, write=False, changes=False):
        identity = context.identity_provider()
        if identity is None or context.session_factory is None:
            raise ToolError('AUTHENTICATION_REQUIRED')
        required = {'mcp:read', PLAN_WRITE_SCOPE, MANAGEMENT_SCOPE} if write else {'mcp:read'}
        if changes:
            required.add(CHANGESET_SCOPE)
        if not required <= identity.scopes:
            raise ToolError('INSUFFICIENT_PERMISSION')
        try:
            with context.session_factory() as db:
                result = action(db, identity.user_id)
                if write:
                    db.commit()
                return result
        except AppError as exc:
            raise ToolError(str(exc.error_code or 'TRAINING_MANAGEMENT_FAILED')) from None
        except Exception:
            logger.warning('mcp_training_management_failed')
            raise ToolError('SERVICE_FAILURE') from None

    readonly = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)

    @mcp.tool(description='List private workout templates, not calendar entries or actual training. Archived entries require archived=true. Use next_before_id; at most 30.', annotations=readonly, structured_output=True)
    def list_workout_templates(limit: Annotated[int, Field(strict=True, ge=1, le=30)] = 20,
                               before_id: Annotated[int | None, Field(strict=True, gt=0)] = None,
                               archived: bool = False) -> TemplatePage:
        return run(lambda db, uid: service.list_templates(db, uid, limit, before_id, archived))

    @mcp.tool(description='Read a template revision and its structured workout. Obtain ID from list_workout_templates.', annotations=readonly, structured_output=True)
    def get_workout_template(template_id: Annotated[int, Field(strict=True, gt=0)]) -> TemplateRead:
        return run(lambda db, uid: service.read_template(db, uid, template_id))

    @mcp.tool(description='Read an owned calendar workout by workout_id from get_training_plan, including immutable scheduling provenance when created from a template.', annotations=readonly, structured_output=True)
    def get_scheduled_workout(workout_id: Annotated[int, Field(strict=True, gt=0)]) -> dict[str, JsonValue]:
        return run(lambda db, uid: service.read_scheduled_workout(db, uid, workout_id))

    if write_enabled:
        @mcp.tool(description='Stage exactly one template create, replace, archive, or schedule operation. No changes to templates or calendars before trusted Web approval and apply_training_plan. Uses independent management and plan approval scopes.',
                  annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False), structured_output=True)
        def propose_training_management(change: TemplateChange) -> LocalProposalRead:
            return LocalProposalRead.model_validate(run(lambda db, uid: service.propose(db, uid, change), write=True))

    if write_enabled and changes_enabled:
        @mcp.tool(description='Stage a versioned local changeset for cycles, phases, workouts and templates. Use returned IDs and revisions for existing resources and @keys for newly created cycles, phases or templates. Never activates a cycle or sends workouts to a device. Requires separate changeset OAuth consent, trusted Web approval, then apply_training_plan. The configured batch limits default to 110 operations and 98 calendar days.',
                  annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False), structured_output=True)
        def propose_training_plan_changes(request: PlanChanges) -> LocalProposalRead:
            from server.services import plan_changes_service
            return LocalProposalRead.model_validate(run(lambda db, uid: plan_changes_service.propose(db, uid, request),
                                                       write=True, changes=True))
