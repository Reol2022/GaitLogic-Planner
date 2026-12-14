"""Gilo-specific authorization and read-only post-run projection."""
from datetime import date, timedelta
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from planner_core.config import get_settings
from planner_core.database.models import ExternalActivity, ExternalSyncJob, GiloAutomationPreference, PlannedWorkout, WorkoutLog
from server.common.exceptions import BadRequestError, NotFoundError
from server.schemas.training_plan_write import SingleWorkoutOperation, SingleWorkoutProposalInput
from server.services import training_plan_write_service as plan


class PermissionsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_grant_version: int = Field(ge=0, strict=True)
    plan_mode: Literal["DISABLED", "REQUIRE_APPROVAL", "DIRECT_WRITE"]
    cycle_id: int | None = Field(default=None, gt=0, strict=True)
    through_date: date | None = None
    allow_create: bool = Field(default=False, strict=True)
    allow_update: bool = Field(default=False, strict=True)
    max_operations: int = Field(default=1, ge=1, le=7, strict=True)
    confirm_plan_scope: bool = Field(default=False, strict=True)


class ActionInput(SingleWorkoutProposalInput):
    execution: Literal["PREVIEW", "PROPOSE", "EXECUTE"]
    preview_ref: UUID | None = None
    content_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class ReviewPreferenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = Field(strict=True)


class CommandInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=160)


_COMMAND = re.compile(
    r"(把|将|新增)\s*(明天|后天|\d{4}-\d{2}-\d{2})\s*(?:第\s*([1-9]|1\d|20)\s*堂)?\s*"
    r"(?:的?课表|的?训练|那堂)?\s*(改为|改成|：|:)\s*"
    r"(?:(\d{1,2}(?:\.\d{1,2})?)\s*(?:公里|km)\s*)?(轻松跑|恢复跑|长距离|休息(?:日)?)[。！!]?$"
)


def resolve_command(db, uid, text):
    """Resolve an explicit command to an operation, never execution."""
    match = _COMMAND.fullmatch(text)
    if not match:
        raise BadRequestError("GILO_COMMAND_NEEDS_EXACT_TARGET", error_code="GILO_COMMAND_NEEDS_EXACT_TARGET")
    verb, day, slot, separator, distance, label = match.groups()
    create = verb == "新增"
    kinds = {"轻松跑": "easy", "恢复跑": "recovery", "长距离": "long_run", "休息": "rest", "休息日": "rest"}
    kind = kinds[label]
    if create != (separator in {":", "："}) or ((kind == "rest") == bool(distance)) or (distance and float(distance) <= 0):
        raise BadRequestError("GILO_COMMAND_NEEDS_EXACT_TARGET", error_code="GILO_COMMAND_NEEDS_EXACT_TARGET")
    try:
        target_day = plan.today() + timedelta(days={"明天": 1, "后天": 2}[day]) if day in {"明天", "后天"} else date.fromisoformat(day)
    except ValueError:
        raise BadRequestError("INVALID_DATE_RANGE", error_code="INVALID_DATE_RANGE") from None
    current = targets(db, uid, target_day)
    identity = {}
    if create:
        if not slot and current:
            raise plan.conflict("GILO_SESSION_INDEX_REQUIRED")
        index = int(slot) if slot else 1
    else:
        matches = [item for item in current if not slot or int(slot) == item["session_index"]]
        if len(matches) != 1 or not matches[0]["modifiable"]:
            raise plan.conflict("GILO_SESSION_INDEX_REQUIRED_OR_PROTECTED")
        item = matches[0]
        index = item["session_index"]
        identity = {"workout_id": item["workout_id"], "expected_version": item["revision"]}
    return SingleWorkoutOperation(operation="CREATE" if create else "UPDATE", date=target_day, session_index=index,
                                  title=label, training_type=kind, distance_km=distance or 0, **identity)


def configure_reviews(db, uid, enabled):
    if not get_settings().gilo_post_run_enabled:
        raise NotFoundError("GILO_REVIEWS_DISABLED", error_code="GILO_REVIEWS_DISABLED")
    plan._lock_user(db, uid)
    row = db.get(GiloAutomationPreference, uid, populate_existing=True)
    if row is None:
        row = GiloAutomationPreference(user_id=uid)
        db.add(row)
    row.review_enabled_at = (row.review_enabled_at or plan.now()) if enabled else None
    db.flush()
    return capabilities(db, uid)


def capabilities(db, uid):
    settings = get_settings()
    reviews, writes = settings.gilo_post_run_enabled, settings.gilo_plan_actions_enabled
    row = db.get(GiloAutomationPreference, uid) if reviews or writes else None
    cycle = plan.cycle_for(db, uid) if writes else None
    effective = (writes and row and row.expires_at and row.expires_at > plan.now()
                 and row.through_date and row.through_date > plan.today()
                 and cycle and row.cycle_id == cycle.id)
    return {
        "reviews_available": reviews, "plan_actions_available": writes,
        "grant_version": row.grant_version if row else 0,
        "review_enabled": bool(reviews and row and row.review_enabled_at),
        "plan_mode": row.plan_mode if effective else "DISABLED",
        "active_cycle_id": cycle.id if cycle else None, "today": plan.today(),
        "through_date": row.through_date if effective else None,
        "expires_at": row.expires_at if effective else None,
        "allow_create": bool(effective and row.allow_create), "allow_update": bool(effective and row.allow_update),
        "max_operations": row.max_operations if effective else 1,
    }


def configure(db, uid, payload):
    settings = get_settings()
    if not settings.gilo_plan_actions_enabled:
        raise NotFoundError("GILO_PLAN_ACTIONS_DISABLED", error_code="GILO_PLAN_ACTIONS_DISABLED")
    plan._lock_user(db, uid)
    row = db.get(GiloAutomationPreference, uid, with_for_update=True, populate_existing=True)
    if payload.expected_grant_version != (row.grant_version if row else 0):
        raise plan.conflict("GILO_GRANT_CHANGED")
    if row is None:
        row = GiloAutomationPreference(user_id=uid, grant_version=0)
        db.add(row)
    if payload.plan_mode != "DISABLED":
        cycle = plan.cycle_for(db, uid, lock=True)
        if not (settings.gilo_plan_actions_enabled and payload.confirm_plan_scope and cycle
                and cycle.id == payload.cycle_id and payload.through_date
                and plan.today() < payload.through_date <= plan.today() + timedelta(days=14)
                and plan.inside(cycle, payload.through_date) and (payload.allow_create or payload.allow_update)):
            raise BadRequestError("GILO_SCOPE_CONFIRMATION_REQUIRED", error_code="GILO_SCOPE_CONFIRMATION_REQUIRED")
        row.cycle_id, row.through_date = cycle.id, payload.through_date
        row.expires_at = plan.now() + timedelta(days=7)
        row.allow_create, row.allow_update = payload.allow_create, payload.allow_update
        row.max_operations = payload.max_operations
        row.grant_version += 1
    elif row.plan_mode != "DISABLED":
        row.cycle_id = row.through_date = row.expires_at = None
        row.allow_create = row.allow_update = False
        row.max_operations = 1
        row.grant_version += 1
    row.plan_mode = payload.plan_mode
    db.flush()
    return capabilities(db, uid)


def authorize(db, uid, operations, direct):
    if not get_settings().gilo_plan_actions_enabled:
        raise plan.conflict("GILO_PLAN_ACTIONS_DISABLED")
    row = db.get(GiloAutomationPreference, uid, with_for_update=True, populate_existing=True)
    cycle = plan.cycle_for(db, uid, lock=True)
    mode = "DIRECT_WRITE" if direct else "REQUIRE_APPROVAL"
    if not (row and row.plan_mode == mode and row.expires_at and row.expires_at > plan.now()
            and cycle and cycle.id == row.cycle_id and row.through_date
            and 0 < len(operations) <= row.max_operations):
        raise plan.conflict("GILO_AUTHORIZATION_REQUIRED")
    for op in operations:
        if not (plan.today() < op.date <= row.through_date and plan.inside(cycle, op.date)):
            raise plan.conflict("GILO_DATE_OUTSIDE_SCOPE")
        if (op.operation == "CREATE" and not row.allow_create) or (op.operation == "UPDATE" and not row.allow_update):
            raise plan.conflict("GILO_OPERATION_OUTSIDE_SCOPE")
        # An arbitrary structured interval cannot hide behind an "easy" label.
        simple_fields = {"operation", "date", "session_index", "workout_id", "expected_version",
                         "title", "training_type", "distance_km"}
        if direct and (op.training_type.value not in {"easy", "recovery", "rest"}
                       or set(op.model_dump(exclude_none=True)) - simple_fields
                       or (op.training_type.value != "rest" and not 0 < (op.distance_km or 0) <= 15)
                       or len(operations) != 1):
            raise plan.conflict("GILO_DIRECT_REQUIRES_SIMPLE_SINGLE_WORKOUT")
    return row.grant_version


def actions(db, uid, payload):
    if payload.execution == "EXECUTE":
        plan._lock_user(db, uid)
        grant = authorize(db, uid, payload.operations, True)
        if not payload.preview_ref or not payload.content_hash:
            raise plan.conflict("GILO_PREVIEW_REQUIRED")
        row = plan._proposal(db, uid, str(payload.preview_ref), lock=True)
        plan._check_hash(row, payload.content_hash)
        if (row.payload.get("source") != "GILO" or row.payload.get("authorization_mode") != "DIRECT_WRITE"
                or row.request_hash != plan.digest(["gilo", True, payload.client_request_id])
                or row.payload.get("gilo_grant_version") != grant
                or [entry["operation"] for entry in plan._entries(row.payload)] != [
                    op.model_dump(mode="json", exclude_unset=True) for op in payload.operations]):
            raise plan.conflict("GILO_PREVIEW_CHANGED")
        if row.state == "APPLIED":
            return plan.proposal_view(row)
        if row.state != "PENDING" or row.expires_at <= plan.now():
            raise plan.conflict("GILO_PREVIEW_INVALID")
        return plan._execute(db, uid, row, direct=True)
    direct = payload.execution == "PREVIEW"
    result = plan._stage(db, uid, payload.operations, payload.client_request_id, direct=direct,
                         gilo_authorize=lambda ops, is_direct: authorize(db, uid, ops, is_direct))
    if direct:
        if result["state"] != "PENDING":
            raise plan.conflict("GILO_PREVIEW_INVALID")
        result["state"] = "PREVIEW"
        result["preview_ref"] = result.pop("proposal_ref")
    return result


def confirm(db, uid, proposal_ref, content_hash):
    check = lambda ops, direct: authorize(db, uid, ops, direct)
    plan._lock_user(db, uid)
    row = plan._proposal(db, uid, proposal_ref, lock=True)
    if row.state != "APPLIED":
        plan.approve(db, uid, proposal_ref, content_hash, gilo_authorize=check)
    return plan.apply(db, uid, proposal_ref, content_hash, gilo_authorize=check)


def targets(db, uid, day):
    if not get_settings().gilo_plan_actions_enabled:
        raise NotFoundError("GILO_PLAN_ACTIONS_DISABLED", error_code="GILO_PLAN_ACTIONS_DISABLED")
    result = plan.query_plan(db, uid, day, day)
    return result["days"][0]["workouts"]


def post_run_cards(db, uid):
    """One projection per owned workout, based only on committed sync results."""
    from server.services.garmin_sync_service import SUPPORTED_ACTIVITY_TYPES
    if not get_settings().gilo_post_run_enabled:
        return []
    row = db.get(GiloAutomationPreference, uid)
    if not row or not row.review_enabled_at:
        return []
    as_of = plan.now()
    cutoff = max(row.review_enabled_at, as_of - timedelta(days=7))
    synced = select(ExternalActivity.id).join(ExternalSyncJob, ExternalActivity.sync_job_id == ExternalSyncJob.id).where(
        ExternalActivity.user_id == uid, ExternalSyncJob.user_id == uid,
        ExternalActivity.connection_id == ExternalSyncJob.connection_id,
        ExternalActivity.workout_log_id == WorkoutLog.id, ExternalActivity.source_deleted.is_(False),
        ExternalActivity.ignored_at.is_(None), ExternalActivity.activity_type.in_(SUPPORTED_ACTIVITY_TYPES | {"running"}),
        ExternalActivity.apply_status.in_(("log_created", "log_merged", "linked_existing")),
        ExternalActivity.start_time_utc.between(cutoff, as_of),
        ExternalSyncJob.data_scope.in_(("all", "activities")), ExternalSyncJob.is_committed.is_(True),
        ExternalSyncJob.status.in_(("succeeded", "partially_succeeded")),
    ).exists()
    workouts = db.execute(select(WorkoutLog, PlannedWorkout).outerjoin(PlannedWorkout,
        (WorkoutLog.planned_workout_id == PlannedWorkout.id) & (PlannedWorkout.user_id == uid)).where(
        WorkoutLog.user_id == uid, WorkoutLog.activity_date.is_not(None), WorkoutLog.actual_distance_km > 0,
        WorkoutLog.status_normalized.in_(("completed_high", "completed_normal", "completed_adjusted")),
        synced,
    ).order_by(WorkoutLog.activity_date.desc(), WorkoutLog.id.desc()).limit(10))
    return [{
        "record_ref": f"workout_log:{item.id}", "date": item.activity_date,
        "distance_km": float(item.actual_distance_km), "duration_seconds": item.actual_duration_seconds,
        "average_heart_rate": item.avg_heart_rate, "average_pace_seconds_per_km": item.avg_pace_seconds_per_km,
        "assessment": _post_run_assessment(item, scheduled),
    } for item, scheduled in workouts]


def _post_run_assessment(log, scheduled):
    if scheduled is not None and scheduled.workout_date == log.activity_date and scheduled.planned_distance_km:
        planned, actual = float(scheduled.planned_distance_km), float(log.actual_distance_km)
        delta = actual - planned
        if abs(delta) >= 0.05:
            word = "多跑" if delta > 0 else "少跑"
            return f"对照同日课表，实际比计划{word} {abs(delta):.2f} 公里；这只比较距离，不代表强度或训练目标已达成。"
        return "实际跑量与同日课表接近；分段与强度可以再单独复盘。"
    if log.avg_pace_seconds_per_km and log.avg_pace_seconds_per_km > 0:
        minutes, seconds = divmod(log.avg_pace_seconds_per_km, 60)
        return f"已记录整堂均配 {minutes}:{seconds:02d}/km；平均配速不能说明每组节奏。"
    return "训练距离已同步；缺少可用的整堂均配，暂不评价配速。"
