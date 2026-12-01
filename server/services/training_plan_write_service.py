"""One local workout per proposal; no device writes and no log mutations."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from planner_core.database.models import (
    PlannedWorkout, TrainingBlock, TrainingCycle, TrainingPlanWriteProposal, UserAccount, WorkoutLog,
)
from planner_core.enums import PlannedWorkoutLifecycleStatus, TrainingCycleStatus, WorkoutMainTypeNormalized
from server.common.exceptions import BadRequestError, ConflictError, NotFoundError
from server.domain.structured_workout import DistanceEnd, HeartRateTarget, PaceTarget, Repeat, TimeEnd, preview
from server.schemas.training_plan_write import SingleWorkoutOperation
from server.services.training_rule_service import mark_stale_for_context

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def today():
    return datetime.now(ZoneInfo("Asia/Shanghai")).date()


def conflict(code):
    return ConflictError(code, error_code=code)


def cycle_for(db, uid, *, lock=False):
    day = today()
    query = select(TrainingCycle).where(
        TrainingCycle.user_id == uid, TrainingCycle.status == TrainingCycleStatus.active,
        func.coalesce(TrainingCycle.actual_start_date, TrainingCycle.start_date, day) <= day,
        func.coalesce(TrainingCycle.actual_end_date, TrainingCycle.end_date, day) >= day,
    )
    return db.execute(query.with_for_update() if lock else query).scalar_one_or_none()


def inside(cycle, day):
    return bool(cycle and cycle.start_date and cycle.end_date
                and (cycle.actual_start_date or cycle.start_date) <= day <= (cycle.actual_end_date or cycle.end_date))


def has_log(db, workout_id, *, lock=False):
    # Even placeholders are protected until the existing workflow can reliably
    # distinguish them from logs concurrently acquiring device/manual facts.
    query = select(WorkoutLog.id).where(WorkoutLog.planned_workout_id == workout_id)
    return db.scalar(query.with_for_update() if lock else query) is not None


def snapshot(w):
    return {
        "workout_id": w.id, "cycle_id": w.cycle_id, "block_id": w.block_id,
        "date": w.workout_date.isoformat(), "session_index": w.session_index, "revision": w.plan_version,
        "training_type": w.main_type_normalized.value,
        "title": w.planned_content.partition("\n")[0],
        "planned_content": w.planned_content, "focus_note": w.focus_note,
        "distance_km": str(w.planned_distance_km) if w.planned_distance_km is not None else None,
        "pace_text": w.target_pace_text, "structured_workout": w.structured_workout,
        "workout_schema_version": w.workout_schema_version,
    }


def query_plan(db, uid, start, end):
    if not 0 <= (end - start).days <= 30:
        raise BadRequestError("INVALID_DATE_RANGE", error_code="INVALID_DATE_RANGE")
    cycle = cycle_for(db, uid)
    rows = [] if not cycle else list(db.scalars(select(PlannedWorkout).where(
        PlannedWorkout.user_id == uid, PlannedWorkout.cycle_id == cycle.id,
        PlannedWorkout.workout_date.between(start, end),
        PlannedWorkout.lifecycle_status == PlannedWorkoutLifecycleStatus.planned,
    ).order_by(PlannedWorkout.workout_date, PlannedWorkout.session_index, PlannedWorkout.id).limit(621)))
    if len(rows) > 620:
        raise BadRequestError("PLAN_RANGE_TOO_LARGE", error_code="PLAN_RANGE_TOO_LARGE")
    logs = dict(db.execute(select(WorkoutLog.planned_workout_id, WorkoutLog.status_normalized).where(
        WorkoutLog.user_id == uid, WorkoutLog.planned_workout_id.in_([w.id for w in rows])
    )).all()) if rows else {}
    days = {start + timedelta(days=n): [] for n in range((end-start).days + 1)}
    for w in rows:
        reason = ("LOG_ASSOCIATED" if w.id in logs else "LOCKED" if w.is_locked else
                  "PAST_DATE" if w.workout_date < today() else "NO_ACTIVE_PLAN" if not inside(cycle, w.workout_date) else None)
        days[w.workout_date].append({**snapshot(w), "modifiable": reason is None, "conflict": reason,
                                    "completion_status": logs[w.id].value if w.id in logs else None})
    return {"cycle_id": cycle.id if cycle else None, "days": [
        {"date": d.isoformat(), "status": "NO_ACTIVE_PLAN" if not inside(cycle, d) else
         "UNSCHEDULED" if not items else "REST" if all(w["training_type"] == "rest" for w in items) else "SCHEDULED",
         "workouts": items} for d, items in days.items()
    ]}


def _target(db, uid, op):
    if op.date < today():
        raise conflict("PAST_DATE")
    cycle = cycle_for(db, uid, lock=True)
    if not inside(cycle, op.date):
        raise conflict("NO_ACTIVE_PLAN")
    w = db.scalar(select(PlannedWorkout).where(
        PlannedWorkout.user_id == uid, PlannedWorkout.cycle_id == cycle.id,
        PlannedWorkout.workout_date == op.date, PlannedWorkout.session_index == op.session_index,
    ).with_for_update())
    if op.operation == "UPDATE":
        if w is None or w.id != op.workout_id:
            raise NotFoundError("WORKOUT_NOT_FOUND", error_code="WORKOUT_NOT_FOUND")
        if w.is_locked or w.lifecycle_status != PlannedWorkoutLifecycleStatus.planned:
            raise conflict("WORKOUT_LOCKED")
        if has_log(db, w.id, lock=True):
            raise conflict("LOG_ASSOCIATED")
        if w.plan_version != op.expected_version:
            raise conflict("VERSION_CONFLICT")
        block = db.scalar(select(TrainingBlock).where(TrainingBlock.id == w.block_id,
            TrainingBlock.user_id == uid, TrainingBlock.cycle_id == cycle.id).with_for_update())
        if block is None:
            raise conflict("NO_WRITABLE_BLOCK")
    else:
        if w is not None:
            raise conflict("SLOT_OCCUPIED")
        blocks = list(db.scalars(select(TrainingBlock).where(
            TrainingBlock.user_id == uid, TrainingBlock.cycle_id == cycle.id,
            TrainingBlock.start_date <= op.date, TrainingBlock.end_date >= op.date,
        ).limit(2).with_for_update()))
        if len(blocks) != 1:
            raise conflict("NO_UNIQUE_WRITABLE_BLOCK")
        block = blocks[0]
    return cycle, block, w


def _pace(sec):
    return f"{sec // 60}:{sec % 60:02d}"


def _step(s):
    kinds = {"WARMUP": "热身", "RUN": "跑步", "RECOVERY": "恢复慢跑", "REST": "休息", "COOLDOWN": "放松"}
    end = (f"{s.end.meters} 米" if isinstance(s.end, DistanceEnd) else
           f"{s.end.seconds} 秒" if isinstance(s.end, TimeEnd) else "手动结束")
    target = s.target
    zone = (f"{_pace(target.fastest_seconds_per_km)}–{_pace(target.slowest_seconds_per_km)}/km" if isinstance(target, PaceTarget)
            else f"{target.min_bpm}–{target.max_bpm} bpm" if isinstance(target, HeartRateTarget) else "")
    return " ".join(filter(None, (kinds[s.kind], end, zone)))


def values(op, before=None):
    if op.structured_workout:
        structure = op.structured_workout.model_copy(update={"name": op.title[:100]})
    elif (op.training_type != WorkoutMainTypeNormalized.rest and "structured_workout" not in op.model_fields_set
          and before and before["structured_workout"]):
        from server.domain.structured_workout import WorkoutSpecification
        structure = WorkoutSpecification.model_validate(before["structured_workout"]).model_copy(update={"name": op.title[:100]})
    else:
        structure = None
    lines = []
    if structure:
        lines = [f"{s.iterations} 组 ×（{'；'.join(map(_step, s.steps))}）" if isinstance(s, Repeat) else _step(s)
                 for s in structure.steps]
        if structure.description:
            lines.append(structure.description)
    distance = op.distance_km
    if distance is None and structure and all(isinstance(s.end, DistanceEnd) for s in structure.expanded_steps()):
        distance = (Decimal(preview(structure).distance_target_m) / 1000).quantize(Decimal(".01"))
        if distance > 200:
            raise BadRequestError("DISTANCE_TOO_LARGE", error_code="DISTANCE_TOO_LARGE")
    pace = op.pace_text
    if pace is None and structure:
        pace = "；".join(dict.fromkeys(
            f"{_pace(s.target.fastest_seconds_per_km)}–{_pace(s.target.slowest_seconds_per_km)}/km"
            for s in structure.expanded_steps() if s.kind == "RUN" and isinstance(s.target, PaceTarget)
        ))[:255] or None
    return {"planned_content": "\n".join([op.title, *lines]), "main_type_normalized": op.training_type,
            "planned_distance_km": distance, "target_pace_text": pace,
            "structured_workout": structure.model_dump(mode="json") if structure else None,
            "workout_schema_version": 1 if structure else None}


def _lock_user(db, uid):
    if db.scalar(select(UserAccount.id).where(UserAccount.id == uid, UserAccount.status == "active").with_for_update()) is None:
        raise NotFoundError("USER_NOT_FOUND", error_code="USER_NOT_FOUND")


def proposal_view(p):
    return {"proposal_ref": p.id, "content_hash": p.content_hash,
            "state": "EXPIRED" if p.state in {"PENDING", "APPROVED"} and p.expires_at <= now() else p.state,
            "expires_at": p.expires_at.isoformat() + "Z", "preview": p.payload, "result": p.result}


def _proposal(db, uid, ref, *, lock=False):
    stmt = select(TrainingPlanWriteProposal).where(TrainingPlanWriteProposal.id == ref, TrainingPlanWriteProposal.user_id == uid)
    p = db.scalar(stmt.with_for_update() if lock else stmt)
    if p is None:
        raise NotFoundError("PROPOSAL_NOT_FOUND", error_code="PROPOSAL_NOT_FOUND")
    return p


def status(db, uid, ref):
    return proposal_view(_proposal(db, uid, ref))


def recent_proposals(db, uid):
    return [proposal_view(p) for p in db.scalars(select(TrainingPlanWriteProposal).where(
        TrainingPlanWriteProposal.user_id == uid,
    ).order_by(TrainingPlanWriteProposal.created_at.desc(), TrainingPlanWriteProposal.id.desc()).limit(20))]


def propose(db, uid, op, request_id):
    _lock_user(db, uid)
    key = digest(request_id)
    request = op.model_dump(mode="json", exclude_unset=True)
    prior = db.scalar(select(TrainingPlanWriteProposal).where(
        TrainingPlanWriteProposal.user_id == uid, TrainingPlanWriteProposal.request_hash == key).with_for_update())
    if prior:
        if prior.payload["operation"] != request:
            raise conflict("REQUEST_ID_REUSED")
        return proposal_view(prior)
    cycle, block, w = _target(db, uid, op)
    before = snapshot(w) if w else None
    after = values(op, before)
    payload = {"operation": request, "cycle_id": cycle.id, "block_id": block.id, "before": before,
               "after": {**after, "planned_distance_km": str(after["planned_distance_km"]) if after["planned_distance_km"] is not None else None}}
    p = TrainingPlanWriteProposal(user_id=uid, request_hash=key, content_hash=digest(payload),
                                  payload=payload, expires_at=now()+timedelta(hours=24))
    db.add(p)
    db.flush()
    return proposal_view(p)


def _check_hash(p, content_hash):
    if p.content_hash != content_hash or digest(p.payload) != content_hash:
        raise conflict("PROPOSAL_CHANGED")


def approve(db, uid, ref, content_hash):
    p = _proposal(db, uid, ref, lock=True)
    _check_hash(p, content_hash)
    if p.expires_at <= now():
        raise conflict("PROPOSAL_EXPIRED")
    if p.state not in {"PENDING", "APPROVED"}:
        raise conflict("PROPOSAL_NOT_APPROVABLE")
    p.state, p.approved_hash, p.approved_at = "APPROVED", content_hash, now()
    return proposal_view(p)


def apply(db, uid, ref, content_hash):
    _lock_user(db, uid)
    p = _proposal(db, uid, ref, lock=True)
    _check_hash(p, content_hash)
    if p.state == "APPLIED":
        return proposal_view(p)
    if p.expires_at <= now():
        raise conflict("PROPOSAL_EXPIRED")
    if p.state != "APPROVED" or p.approved_hash != content_hash:
        raise conflict("USER_APPROVAL_REQUIRED")
    try:
        with db.begin_nested():
            op = SingleWorkoutOperation.model_validate(p.payload["operation"])
            cycle, block, w = _target(db, uid, op)
            if (cycle.id, block.id, snapshot(w) if w else None) != (
                p.payload["cycle_id"], p.payload["block_id"], p.payload["before"]
            ):
                raise conflict("PLAN_CHANGED")
            expected = values(op, p.payload["before"])
            presented = {**expected, "planned_distance_km": str(expected["planned_distance_km"]) if expected["planned_distance_km"] is not None else None}
            if presented != p.payload["after"]:
                raise conflict("PREVIEW_CHANGED")
            if w is None:
                w = PlannedWorkout(user_id=uid, cycle_id=cycle.id, block_id=block.id, workout_date=op.date,
                                   session_index=op.session_index, sort_order=op.session_index, plan_version=1, **expected)
                db.add(w)
            else:
                for key, value in expected.items():
                    setattr(w, key, value)
                w.plan_version += 1
            revision = w.plan_version
            db.flush()
            db.refresh(w)
            if any(getattr(w, key) != val for key, val in expected.items()) or (
                w.user_id, w.cycle_id, w.workout_date, w.session_index, w.plan_version
            ) != (uid, cycle.id, op.date, op.session_index, revision):
                raise conflict("READBACK_MISMATCH")
            mark_stale_for_context(db, user_id=uid, context_type="plan_validation", context_id=f"cycle:{cycle.id}",
                                   stale_reason="mcp_plan_workout_written")
            result = {"verified": True, "workout": snapshot(w)}
    except (ConflictError, NotFoundError, IntegrityError) as exc:
        code = exc.error_code if isinstance(exc, (ConflictError, NotFoundError)) else "WRITE_CONFLICT"
        p.state, p.result = "CONFLICT", {"verified": False, "code": code}
    else:
        p.state, p.result, p.applied_at = "APPLIED", result, now()
    return proposal_view(p)
