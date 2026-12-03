"""MCP projections for machine-readable, no-sync training facts."""
import logging
from typing import Annotated, Literal

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from server.common.exceptions import AppError
from server.mcp.errors import McpSafeError
from server.mcp.facts_v2 import McpSegment, read_training_detail
from server.mcp.segment_schema import ActivityClassification, SegmentValidation
from server.schemas.smart_sync import SyncJobSnapshot
from server.services.activity_query_service import ActivityQuery, StoredActivityPage, read_activity_page
from server.services.garmin_smart_sync_service import status as sync_status

logger = logging.getLogger(__name__)


class SegmentRead(BaseModel):
    activity_ref: str
    normalized_segments: list[McpSegment]
    structure_complete: bool
    distance_consistent: bool | None
    validation: SegmentValidation
    classification: ActivityClassification
    limitations: list[str]


class ActivitySyncStatus(BaseModel):
    provider: Literal['garmin'] = 'garmin'
    scope: Literal['activities'] = 'activities'
    status: str
    data_freshness: Literal['FRESH', 'STALE', 'UNKNOWN']
    last_success_at: str | None
    last_job: SyncJobSnapshot | None


READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
ActivityRef = Annotated[str, Field(pattern=r'^external_activity:[1-9][0-9]{0,17}$')]
RecordRef = Annotated[str, Field(pattern=r'^(external_activity|workout_log):[1-9][0-9]{0,17}$')]


def register_intelligence_tools(mcp, context):
    def read(action):
        identity = context.identity_provider()
        if identity is None or context.session_factory is None:
            raise ToolError('AUTHENTICATION_REQUIRED')
        if 'mcp:read' not in identity.scopes:
            raise ToolError('INSUFFICIENT_PERMISSION')
        try:
            with context.session_factory() as db:
                return action(db, identity.user_id)
        except McpSafeError as exc:
            raise ToolError(exc.code.value) from None
        except AppError as exc:
            raise ToolError(str(exc.error_code or 'INVALID_ARGUMENT')) from None
        except Exception:
            logger.warning('mcp_intelligence_read_failed')
            raise ToolError('SERVICE_FAILURE') from None

    @mcp.tool(description=(
        'List stored device activity summaries without syncing. Not WorkoutLog totals or physiological classifications; '
        'use get_recent_training for completed log totals and get_activity_segments for one activity. Explicit inclusive '
        'activity dates (1–90 days), metres, seconds and seconds/km; live keyset cursor, keep the same query and limit.'
    ), annotations=READ_ONLY, structured_output=True)
    def list_activities(query: ActivityQuery, cursor: Annotated[str | None, Field(max_length=1024)] = None) -> StoredActivityPage:
        return read(lambda db, uid: read_activity_page(db, uid, query, cursor))

    @mcp.tool(description=(
        'Read normalized additive segments for one stored external_activity reference; no sync, raw FIT, GPS, '
        'or cross-activity concatenation. Use list_activities to find references. Unknown or partial evidence stays so.'
    ), annotations=READ_ONLY, structured_output=True)
    def get_activity_segments(activity_ref: ActivityRef) -> SegmentRead:
        detail = read(lambda db, uid: read_training_detail(db, uid, activity_ref))
        return SegmentRead(activity_ref=activity_ref, normalized_segments=detail.normalized_segments,
                           structure_complete=detail.normalized_structure_complete,
                           distance_consistent=detail.segment_distance_consistent, validation=detail.segment_validation,
                           classification=detail.activity_classification, limitations=detail.limitations)

    @mcp.tool(description=(
        'Read stored Garmin activity-sync status and most recent activity job without enqueueing or fetching data. '
        'No recovery job details; a successful fetch does not prove upstream completeness.'
    ), annotations=READ_ONLY, structured_output=True)
    def get_sync_status() -> ActivitySyncStatus:
        report = read(lambda db, uid: sync_status(db, uid, 'activities', include_stored_when_disabled=True))
        return ActivitySyncStatus(status='DEFERRED' if report.sync_status == 'WAITING_FOR_OTHER_SCOPE' else report.sync_status,
                                  data_freshness=report.data_freshness,
                                  last_success_at=report.model_dump(mode='json')['last_success_at'],
                                  last_job=report.last_job if report.last_job and report.last_job.scope == 'activities' else None)
