"""MCP projections for machine-readable, no-sync training facts."""
import logging
from typing import Annotated, Literal

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from server.common.exceptions import AppError
from server.domain.structured_workout import WorkoutPreview, WorkoutSpecification, preview
from server.mcp.errors import McpSafeError
from server.mcp.facts_v2 import McpSegment, read_training_detail, read_workout_log_fact
from server.mcp.segment_schema import ActivityClassification, SegmentValidation
from server.schemas.smart_sync import SyncJobSnapshot
from server.schemas.workout_intelligence import ActivityComparison, WorkoutEvaluation
from server.services.activity_query_service import ActivityQuery, StoredActivityPage, read_activity_page
from server.services.garmin_smart_sync_service import status as sync_status
from server.services.workout_intelligence_service import compare_logs, evaluate_detail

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


class SpecificationPreview(BaseModel):
    scope: Literal['FULL_WORKOUT', 'MAIN_SET_ONLY', 'UNSPECIFIED']
    summary: WorkoutPreview
    duration_assumption: Literal['TARGET_PACE_RANGE_NOT_ACTUAL_DURATION'] = 'TARGET_PACE_RANGE_NOT_ACTUAL_DURATION'


READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
ActivityRef = Annotated[str, Field(pattern=r'^external_activity:[1-9][0-9]{0,17}$')]
RecordRef = Annotated[str, Field(pattern=r'^(external_activity|workout_log):[1-9][0-9]{0,17}$')]
LogRef = Annotated[str, Field(pattern=r'^workout_log:[1-9][0-9]{0,17}$')]


def register_intelligence_tools(mcp, context):
    def require_identity():
        identity = context.identity_provider()
        if identity is None:
            raise ToolError('AUTHENTICATION_REQUIRED')
        if 'mcp:read' not in identity.scopes:
            raise ToolError('INSUFFICIENT_PERMISSION')
        return identity

    def read(action):
        identity = require_identity()
        if context.session_factory is None:
            raise ToolError('AUTHENTICATION_REQUIRED')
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

    @mcp.tool(description=(
        'Calculate deterministic workout metrics from stored records, not a generated coaching opinion. Use an owned '
        'workout_log or external_activity reference. Select an activity for multiple linked activities. Only normalized '
        'additive splits with verified coverage are eligible; no lactate threshold, readiness or recovery inference.'
    ), annotations=READ_ONLY, structured_output=True)
    def get_workout_evaluation(record_ref: RecordRef, activity_ref: ActivityRef | None = None) -> WorkoutEvaluation:
        return read(lambda db, uid: evaluate_detail(read_training_detail(db, uid, record_ref, activity_ref).model_dump(mode='json')))

    @mcp.tool(description=(
        'Compare up to 20 explicit workout_log references over prior 28 days. Matches require the same confirmed '
        'actual type and comparable distance/duration; not an estimate of fitness improvement. Find log refs with '
        'get_recent_training. Does not compare device-only external_activity refs or contact providers.'
    ), annotations=READ_ONLY, structured_output=True)
    def compare_activities(target_log_ref: LogRef, candidate_log_refs: Annotated[list[LogRef], Field(min_length=1, max_length=20)]) -> ActivityComparison:
        def operation(db, uid):
            def fact(ref):
                row = read_workout_log_fact(db, uid, ref)
                return row.model_dump(mode='json', include={'record_ref', 'date', 'distance_km', 'duration_seconds',
                    'actual_training_type', 'actual_type_confirmation', 'average_heart_rate'})

            target = fact(target_log_ref)
            return compare_logs(target, [fact(ref) for ref in dict.fromkeys(candidate_log_refs) if ref != target_log_ref])

        return read(operation)

    @mcp.tool(description=(
        'Preview the existing WorkoutSpecification without saving it, fetching data, or adding warm-up/cool-down steps. '
        'Specify MAIN_SET_ONLY for an intentionally partial workout. Distance in metres, time in seconds, pace in seconds/km. '
        'Every child runs on every repetition; place the final RUN outside the repeat when omitting final recovery. '
        'Distance and time targets can be partial sums; exact totals and pace-based estimates are separate fields.'
    ), annotations=READ_ONLY, structured_output=True)
    def preview_workout_specification(workout: WorkoutSpecification,
                                      scope: Literal['FULL_WORKOUT', 'MAIN_SET_ONLY', 'UNSPECIFIED'] = 'UNSPECIFIED') -> SpecificationPreview:
        require_identity()
        return SpecificationPreview(scope=scope, summary=preview(workout))
