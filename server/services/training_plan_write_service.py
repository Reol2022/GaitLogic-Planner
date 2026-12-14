"""User-owned local plan writes; no device writes and no log mutations."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from planner_core.database.models import (
    ExternalActivity, ExternalActivityResolution, PlannedWorkout, TrainingBlock, TrainingCycle,
    TrainingPlanWritePolicy, TrainingPlanWriteProposal, UserAccount, WorkoutLog, WorkoutLogExternalActivity,
)
from planner_core.enums import BlockType, PainScaleVersion, PlannedWorkoutLifecycleStatus, TrainingCycleStatus, WorkoutMainTypeNormalized, WorkoutStatusNormalized
from server.common.exceptions import BadRequestError, ConflictError, NotFoundError
from server.domain.review_thresholds import HIGH_INTENSITY_TYPES
from server.domain.structured_workout import DistanceEnd, HeartRateTarget, PaceTarget, Repeat, TimeEnd, WorkoutSpecification, preview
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


# These fields describe the placeholder itself, not execution. Any populated
# column outside this explicit metadata set (including a future schema field)
# is treated as evidence; zero and empty user-entered strings are not SQL NULL.
_LOG_METADATA = frozenset({
    "id", "created_at", "updated_at", "user_id", "planned_workout_id", "cycle_id",
    "status_normalized", "session_index", "sport_type", "is_unplanned", "source_type",
    "subjective_status", "cycle_assignment_status", "pain_scale_version", "field_sources_json",
})


def _blank_placeholder(log, workout):
    return (
        log.user_id == workout.user_id
        and log.cycle_id in (None, workout.cycle_id)
        and log.status_normalized == WorkoutStatusNormalized.not_started
        and log.session_index in (1, workout.session_index)
        and log.sport_type == "running"
        and not log.is_unplanned
        and log.source_type == "manual"
        and log.subjective_status == "pending"
        and log.cycle_assignment_status == "assigned"
        and log.pain_scale_version in (PainScaleVersion.native_0_10, PainScaleVersion.normalized_0_10)
        and log.field_sources_json in (None, {})
        and all(getattr(log, col.key) is None for col in WorkoutLog.__table__.columns if col.key not in _LOG_METADATA)
    )


def _load_workout_evidence(db, workouts, *, lock=False):
    """Return logs and protected workout IDs with bounded batched reads.

    The write caller already holds the PlannedWorkout row lock. Locking the
    log row serializes edits to it and FK inserts referencing it; locking
    reads of related rows see facts committed by a concurrent sync.
    """
    if not workouts:
        return {}, set()
    ids = {workout.id for workout in workouts}

    def rows(stmt):
        return db.execute(stmt.with_for_update().execution_options(populate_existing=True) if lock else stmt)

    logs = {log.planned_workout_id: log for log in rows(select(WorkoutLog).where(
        WorkoutLog.planned_workout_id.in_(ids))).scalars()}
    log_to_workout = {log.id: workout_id for workout_id, log in logs.items()}
    blocked = {w.id for w in workouts if w.id in logs and not _blank_placeholder(logs[w.id], w)}
    # A pending device association may point directly at the plan before the
    # log is filled, and older imports may point directly at the log.
    blocked.update(rows(select(ExternalActivity.planned_workout_id).where(
        ExternalActivity.planned_workout_id.in_(ids)
    )).scalars())
    if log_to_workout:
        for model in (ExternalActivity, WorkoutLogExternalActivity, ExternalActivityResolution):
            blocked.update(log_to_workout[log_id] for log_id in rows(
                select(model.workout_log_id).where(model.workout_log_id.in_(log_to_workout))
            ).scalars())
    return logs, blocked


def _update_conflict(workout, *, cycle, protected, block_ids, as_of):
    if workout.workout_date < as_of:
        return "PAST_DATE"
    if not inside(cycle, workout.workout_date):
        return "NO_ACTIVE_PLAN"
    if workout.is_locked or workout.lifecycle_status != PlannedWorkoutLifecycleStatus.planned:
        return "WORKOUT_LOCKED"
    if workout.id in protected:
        return "LOG_ASSOCIATED"
    if workout.block_id not in block_ids:
        return "NO_WRITABLE_BLOCK"
    return None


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


def display_snapshot(w):
    data = snapshot(w)
    if w.structured_workout:
        from pydantic import ValidationError
        try:
            workout = WorkoutSpecification.model_validate(w.structured_workout)
        except ValidationError:
            return data  # a legacy malformed structure must not break the rest of the calendar
        totals = preview(workout).model_dump()
        exact = all(isinstance(step.end, DistanceEnd) for step in workout.expanded_steps())
        totals["total_distance_kind"] = "EXACT" if exact else "ESTIMATED" if w.planned_distance_km is not None else "UNKNOWN"
        data["structured_totals"] = totals
    return data


def query_plan(db, uid, start, end, cycle_id=None):
    if not 0 <= (end - start).days <= 30:
        raise BadRequestError("INVALID_DATE_RANGE", error_code="INVALID_DATE_RANGE")
    active_cycle = cycle_for(db, uid)
    cycle = active_cycle if cycle_id is None else db.scalar(select(TrainingCycle).where(
        TrainingCycle.id == cycle_id, TrainingCycle.user_id == uid))
    if cycle_id is not None and cycle is None:
        raise NotFoundError("Cycle not found.", error_code="CYCLE_NOT_FOUND")
    rows = [] if not cycle else list(db.scalars(select(PlannedWorkout).where(
        PlannedWorkout.user_id == uid, PlannedWorkout.cycle_id == cycle.id,
        PlannedWorkout.workout_date.between(start, end),
        PlannedWorkout.lifecycle_status == PlannedWorkoutLifecycleStatus.planned,
    ).order_by(PlannedWorkout.workout_date, PlannedWorkout.session_index, PlannedWorkout.id).limit(621)))
    if len(rows) > 620:
        raise BadRequestError("PLAN_RANGE_TOO_LARGE", error_code="PLAN_RANGE_TOO_LARGE")
    logs, protected = _load_workout_evidence(db, rows)
    block_ids = set(db.scalars(select(TrainingBlock.id).where(
        TrainingBlock.user_id == uid, TrainingBlock.cycle_id == cycle.id, TrainingBlock.archived.is_(False),
        TrainingBlock.id.in_({w.block_id for w in rows}),
    ))) if rows else set()
    as_of = today()
    days = {start + timedelta(days=n): [] for n in range((end-start).days + 1)}
    for w in rows:
        reason = ("CYCLE_NOT_ACTIVE" if active_cycle is None or active_cycle.id != cycle.id else
                  _update_conflict(w, cycle=cycle, protected=protected, block_ids=block_ids, as_of=as_of))
        log = logs.get(w.id)
        days[w.workout_date].append({**display_snapshot(w), "modifiable": reason is None, "conflict": reason,
                                    "completion_status": log.status_normalized.value if log and log.user_id == uid else None})
    return {"cycle_id": cycle.id if cycle else None, "days": [
        {"date": d.isoformat(), "status": "NO_ACTIVE_PLAN" if not inside(cycle, d) else
         "UNSCHEDULED" if not items else "REST" if all(w["training_type"] == "rest" for w in items) else "SCHEDULED",
         "workouts": items} for d, items in days.items()
    ]}


def _dated_ai_week_covers(db, block, cycle, day):
    # Old AI draft applications wrote daily rows but no block bounds. Use only
    # a complete, contiguous week of persisted AI-draft dates; never infer an
    # empty day's ownership, an ISO week, or override even one explicit bound.
    if (block.block_type != BlockType.week or block.start_date is not None or block.end_date is not None
            or block.date_range_text is not None):
        return False
    rows = db.execute(select(PlannedWorkout.workout_date, PlannedWorkout.source_sheet,
                             PlannedWorkout.user_id, PlannedWorkout.cycle_id).where(
        PlannedWorkout.block_id == block.id,
        PlannedWorkout.lifecycle_status == PlannedWorkoutLifecycleStatus.planned,
    ).order_by(PlannedWorkout.id).limit(141).with_for_update()).all()
    if len(rows) > 140 or any(d is None or uid != block.user_id or cid != cycle.id for d, _, uid, cid in rows):
        return False
    days = {d for d, source, _, _ in rows if source == "AI_PLAN_DRAFT"}
    return (len(days) == 7 and day in days and (max(days) - min(days)).days == 6
            and inside(cycle, min(days)) and inside(cycle, max(days)) and all(d in days for d, _, _, _ in rows))


def _target(db, uid, op, *, cycle=None):
    if op.date < today():
        raise conflict("PAST_DATE")
    cycle = cycle or cycle_for(db, uid, lock=True)
    if not inside(cycle, op.date):
        raise conflict("NO_ACTIVE_PLAN")
    w = db.scalar(select(PlannedWorkout).where(
        PlannedWorkout.user_id == uid, PlannedWorkout.cycle_id == cycle.id,
        PlannedWorkout.workout_date == op.date, PlannedWorkout.session_index == op.session_index,
    ).with_for_update())
    if op.operation == "UPDATE":
        if w is None or w.id != op.workout_id:
            raise NotFoundError("WORKOUT_NOT_FOUND", error_code="WORKOUT_NOT_FOUND")
        _, protected = _load_workout_evidence(db, [w], lock=True)
        block = db.scalar(select(TrainingBlock).where(TrainingBlock.id == w.block_id,
            TrainingBlock.user_id == uid, TrainingBlock.cycle_id == cycle.id, TrainingBlock.archived.is_(False)).with_for_update())
        reason = _update_conflict(w, cycle=cycle, protected=protected,
                                  block_ids={block.id} if block else set(), as_of=today())
        if reason:
            raise conflict(reason)
        if w.plan_version != op.expected_version:
            raise conflict("VERSION_CONFLICT")
    else:
        if w is not None:
            raise conflict("SLOT_OCCUPIED")
        same_day = set(db.scalars(select(PlannedWorkout.block_id).where(
            PlannedWorkout.user_id == uid, PlannedWorkout.cycle_id == cycle.id,
            PlannedWorkout.workout_date == op.date,
            PlannedWorkout.lifecycle_status == PlannedWorkoutLifecycleStatus.planned,
        ).with_for_update()))
        if len(same_day) > 1:
            raise conflict("SAME_DAY_BLOCK_CONFLICT")
        owned = select(TrainingBlock).where(TrainingBlock.user_id == uid, TrainingBlock.cycle_id == cycle.id, TrainingBlock.archived.is_(False))
        if same_day:
            block = db.scalar(owned.where(TrainingBlock.id.in_(same_day)).with_for_update())
            if block is None or not (
                block.start_date is not None and block.end_date is not None and block.start_date <= op.date <= block.end_date
                or _dated_ai_week_covers(db, block, cycle, op.date)
            ):
                raise conflict("SAME_DAY_BLOCK_INVALID")
        else:
            eligible = owned.where(TrainingBlock.start_date <= op.date, TrainingBlock.end_date >= op.date)
            blocks = list(db.scalars(eligible.limit(2).with_for_update()))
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


def _versioned_values(op):
    result = values(op)
    structure = op.structured_workout
    if structure:
        totals = preview(structure)
        distance = result["planned_distance_km"]
        measured_steps = Decimal(totals.distance_target_m) / 1000
        exact_distance = all(isinstance(step.end, DistanceEnd) for step in structure.expanded_steps())
        if distance is not None and (distance + Decimal(".005") < measured_steps or
                                     exact_distance and abs(distance - measured_steps) > Decimal(".005")):
            raise BadRequestError("STRUCTURED_DISTANCE_MISMATCH", error_code="STRUCTURED_DISTANCE_MISMATCH")
        if (op.planned_duration_minutes and op.planned_duration_minutes * 60 < totals.time_target_s or
                structure.estimated_duration_s is not None and structure.estimated_duration_s < totals.time_target_s):
            raise BadRequestError("STRUCTURED_DURATION_MISMATCH", error_code="STRUCTURED_DURATION_MISMATCH")
        if structure.estimated_distance_m is not None:
            estimate = Decimal(structure.estimated_distance_m) / 1000
            if estimate < measured_steps or distance is not None and abs(estimate - distance) > Decimal(".005"):
                raise BadRequestError("STRUCTURED_DISTANCE_MISMATCH", error_code="STRUCTURED_DISTANCE_MISMATCH")
            if distance is None:
                result["planned_distance_km"] = estimate.quantize(Decimal(".01"))
        if op.pace_text is not None:
            canonical = values(op.model_copy(update={"pace_text": None}))["target_pace_text"]
            if canonical and op.pace_text.replace(" ", "").replace("-", "–") != canonical:
                raise BadRequestError("STRUCTURED_PACE_MISMATCH", error_code="STRUCTURED_PACE_MISMATCH")
            if canonical:
                result["target_pace_text"] = canonical
    guidance = [("训练目的", op.training_purpose), ("执行注意", op.execution_notes), ("降级方案", op.fallback_plan)]
    if op.planned_duration_minutes is not None:
        guidance.append(("计划时长", f"{op.planned_duration_minutes} 分钟"))
    result.update(focus_note="\n".join(f"{label}：{value}" for label, value in guidance if value) or None,
                  main_type_raw=None)
    return result


def _lock_user(db, uid):
    if db.scalar(select(UserAccount.id).where(UserAccount.id == uid, UserAccount.status == "active").with_for_update()) is None:
        raise NotFoundError("USER_NOT_FOUND", error_code="USER_NOT_FOUND")


def policy(db, uid, *, lock=False):
    stmt = select(TrainingPlanWritePolicy).where(TrainingPlanWritePolicy.user_id == uid)
    row = db.scalar(stmt.with_for_update().execution_options(populate_existing=True) if lock else stmt)
    mode = row.mode if row else "REQUIRE_APPROVAL"
    return mode if mode in {"DISABLED", "REQUIRE_APPROVAL", "DIRECT_WRITE"} else "DISABLED"


def set_policy(db, uid, mode):
    _lock_user(db, uid)
    row = db.get(TrainingPlanWritePolicy, uid)
    if row is None:
        db.add(TrainingPlanWritePolicy(user_id=uid, mode=mode))
    else:
        row.mode = mode
    db.flush()
    return {"mode": mode}


def _read_write_mode(db, uid, *, direct=False):
    mode = policy(db, uid, lock=True)
    if mode == "DISABLED" or (direct and mode != "DIRECT_WRITE"):
        raise conflict("PLAN_WRITE_POLICY_DENIED")
    return mode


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
        func.coalesce(TrainingPlanWriteProposal.payload["source"].as_string(), "") != "GILO",
    ).order_by(TrainingPlanWriteProposal.created_at.desc(), TrainingPlanWriteProposal.id.desc()).limit(20))]


def propose(db, uid, op, request_id):
    return _stage(db, uid, op if isinstance(op, list) else [op], request_id)


def _serialized(values):
    distance = values["planned_distance_km"]
    return {**values, "planned_distance_km": str(distance) if distance is not None else None}


def _plan_batch(db, uid, operations):
    dates = [op.date for op in operations]
    if len({(op.date, op.session_index) for op in operations}) != len(operations):
        raise conflict("DUPLICATE_BATCH_SLOT")
    if (max(dates) - min(dates)).days > 6:
        raise BadRequestError("BATCH_DATE_RANGE_EXCEEDED", error_code="BATCH_DATE_RANGE_EXCEEDED")
    cycle = cycle_for(db, uid, lock=True)
    targets = {}
    for op in sorted(operations, key=lambda op: (op.date, op.session_index)):
        _, block, w = _target(db, uid, op, cycle=cycle)
        targets[op.date, op.session_index] = (block, w)
    entries = []
    for op in operations:
        block, w = targets[op.date, op.session_index]
        entries.append({"operation": op.model_dump(mode="json", exclude_unset=True), "cycle_id": cycle.id,
                        "block_id": block.id, "before": snapshot(w) if w else None,
                        "after": _serialized(_versioned_values(op))})
    return entries


def _preview_impact(entries):
    """Difference across proposed slots only, never fabricated total weekly volume."""
    from datetime import date

    grouped = {}
    type_changes = []
    for entry in entries:
        before, after = entry['before'], entry['after']
        day = date.fromisoformat(entry['operation']['date'])
        start = (day - timedelta(days=day.weekday())).isoformat()
        bucket = grouped.setdefault(start, {'week_start': start, 'changed_count': 0,
                                            'unknown_distance_count': 0, 'known_delta': Decimal(0),
                                            'planned_quality_session_delta': 0})
        bucket['changed_count'] += 1
        old_type = before['training_type'] if before else None
        new_type = after['main_type_normalized']
        bucket['planned_quality_session_delta'] += int(new_type in HIGH_INTENSITY_TYPES) - int(old_type in HIGH_INTENSITY_TYPES)
        old = '0' if not before or old_type == 'rest' else before['distance_km']
        new = '0' if new_type == 'rest' else after['planned_distance_km']
        if old is None or new is None:
            bucket['unknown_distance_count'] += 1
        else:
            bucket['known_delta'] += Decimal(new) - Decimal(old)
        if old_type != new_type:
            type_changes.append({'date': day.isoformat(), 'session_index': entry['operation']['session_index'],
                                 'before': old_type, 'after': new_type})
    weekly = []
    for _, item in sorted(grouped.items()):
        known_delta = item.pop('known_delta')
        weekly.append({**item, 'planned_distance_delta_km': str(known_delta) if not item['unknown_distance_count'] else None})
    return {'scope': 'CHANGED_SLOTS_ONLY', 'weekly': weekly, 'planned_type_changes': type_changes,
            'limitations': ['QUALITY_SESSION_COUNT_IS_BASED_ON_PLANNED_TEMPO_AND_INTERVAL_TYPE_ONLY',
                            'PLANNED_TYPE_IS_NOT_PHYSIOLOGICAL_INTENSITY', 'NOT_A_WHOLE_WEEK_TARGET']}


def _stage(db, uid, operations, request_id, *, direct=False, dry_run=False, gilo_authorize=None):
    _lock_user(db, uid)
    if gilo_authorize is None:
        _read_write_mode(db, uid, direct=direct)
    grant = gilo_authorize(operations, direct) if gilo_authorize is not None else None
    key = digest(["gilo", direct, request_id] if grant is not None else ["direct", request_id] if direct else request_id)
    request = [op.model_dump(mode="json", exclude_unset=True) for op in operations]
    if not dry_run:
        prior = db.scalar(select(TrainingPlanWriteProposal).where(
            TrainingPlanWriteProposal.user_id == uid, TrainingPlanWriteProposal.request_hash == key).with_for_update())
        if prior:
            if [entry["operation"] for entry in _entries(prior.payload)] != request:
                raise conflict("REQUEST_ID_REUSED")
            return proposal_view(prior)
    entries = _plan_batch(db, uid, operations)
    payload = {"version": 2, "authorization_mode": "DIRECT_WRITE" if direct else "USER_APPROVAL", "entries": entries,
               "impact": _preview_impact(entries)}
    if grant is not None:
        payload.update(source="GILO", gilo_grant_version=grant)
    if len(entries) == 1:
        payload.update(entries[0])  # compatibility for existing single-workout UIs
    if dry_run:
        return {"state": "PREVIEW", "preview": payload}
    preview_only = direct and grant is not None
    ttl = timedelta(minutes=15) if preview_only else timedelta(hours=24)
    p = TrainingPlanWriteProposal(user_id=uid, request_hash=key, content_hash=digest(payload),
                                  payload=payload, expires_at=now().replace(microsecond=0)+ttl)
    db.add(p)
    db.flush()
    if direct and not preview_only:
        return _execute(db, uid, p, direct=True)
    return proposal_view(p)


def direct_write(db, uid, operations, request_id, *, dry_run=False):
    return _stage(db, uid, operations, request_id, direct=True, dry_run=dry_run)


def _entries(payload):
    return payload["entries"] if payload.get("version") == 2 else [payload]


def _require_current_update_preview(payload):
    if payload.get("version") != 2 and payload["operation"]["operation"] == "UPDATE":
        # Changing stale metadata was not covered by the historical approval hash.
        raise conflict("UPDATE_REQUIRES_NEW_PREVIEW")


def _check_hash(p, content_hash):
    if p.content_hash != content_hash or digest(p.payload) != content_hash:
        raise conflict("PROPOSAL_CHANGED")


def _recheck_target(db, uid, payload):
    op = SingleWorkoutOperation.model_validate(payload["operation"])
    cycle, block, workout = _target(db, uid, op)
    if (cycle.id, block.id, snapshot(workout) if workout else None) != (
        payload["cycle_id"], payload["block_id"], payload["before"]
    ):
        raise conflict("PLAN_CHANGED")
    return op, cycle, block, workout


def _authorize_proposal(db, uid, p, gilo_authorize):
    if p.payload.get("source") == "GILO":
        if gilo_authorize is None:
            raise conflict("GILO_APPROVAL_REQUIRED")
        operations = [SingleWorkoutOperation.model_validate(entry["operation"]) for entry in _entries(p.payload)]
        if gilo_authorize(operations, False) != p.payload.get("gilo_grant_version"):
            raise conflict("GILO_GRANT_CHANGED")
    elif gilo_authorize is not None:
        raise conflict("GILO_PROPOSAL_REQUIRED")
    else:
        _read_write_mode(db, uid)


def approve(db, uid, ref, content_hash, *, preview_contract=None, gilo_authorize=None):
    _lock_user(db, uid)
    p = _proposal(db, uid, ref, lock=True)
    _authorize_proposal(db, uid, p, gilo_authorize)
    _check_hash(p, content_hash)
    if p.expires_at <= now():
        raise conflict("PROPOSAL_EXPIRED")
    if p.state not in {"PENDING", "APPROVED"}:
        raise conflict("PROPOSAL_NOT_APPROVABLE")
    if p.payload.get("authorization_mode") == "DIRECT_WRITE":
        raise conflict("PROPOSAL_NOT_APPROVABLE")
    if 'library_change' in p.payload:
        if preview_contract != 'TRAINING_MANAGEMENT_V1':
            raise conflict('TRAINING_MANAGEMENT_PREVIEW_REQUIRED')
        from server.services.workout_library_service import validate_proposal
        validate_proposal(db, uid, p.payload)
    if p.payload.get("version") == 4:
        from server.services.plan_changes_service import CONTRACT, revalidate
        if preview_contract != CONTRACT:
            raise conflict("PLAN_CHANGESET_PREVIEW_REQUIRED")
        revalidate(db, uid, p.payload)
    elif p.payload.get('version') != 3:
        _require_current_update_preview(p.payload)
        for entry in _entries(p.payload):
            _recheck_target(db, uid, entry)
    p.state, p.approved_hash, p.approved_at = "APPROVED", content_hash, now()
    return proposal_view(p)


def reject(db, uid, ref, content_hash):
    _lock_user(db, uid)
    p = _proposal(db, uid, ref, lock=True)
    _check_hash(p, content_hash)
    if p.state == "REJECTED":
        return proposal_view(p)
    if p.expires_at <= now() or p.state not in {"PENDING", "APPROVED"}:
        raise conflict("PROPOSAL_NOT_REJECTABLE")
    p.state, p.approved_hash, p.approved_at = "REJECTED", None, None
    return proposal_view(p)


def apply(db, uid, ref, content_hash, *, management_allowed=False, changes_allowed=False, gilo_authorize=None):
    _lock_user(db, uid)
    p = _proposal(db, uid, ref, lock=True)
    _authorize_proposal(db, uid, p, gilo_authorize)
    _check_hash(p, content_hash)
    if 'library_change' in p.payload:
        if not management_allowed:
            raise conflict('TRAINING_MANAGEMENT_SCOPE_REQUIRED')
        from server.services.workout_library_service import ensure_writes_enabled
        ensure_writes_enabled()
    if p.payload.get("version") == 4:
        if not changes_allowed:
            raise conflict("PLAN_CHANGESET_SCOPE_REQUIRED")
        from server.services.plan_changes_service import enabled
        enabled()
    if p.payload.get("authorization_mode") == "DIRECT_WRITE":
        raise conflict("USER_APPROVAL_REQUIRED")
    if p.state == "APPLIED":
        return proposal_view(p)
    if p.expires_at <= now():
        raise conflict("PROPOSAL_EXPIRED")
    if p.state != "APPROVED" or p.approved_hash != content_hash:
        raise conflict("USER_APPROVAL_REQUIRED")
    if p.payload.get("version") == 4:
        from server.services.plan_changes_service import write
        try:
            with db.begin_nested():
                result = write(db, uid, p.payload)
        except (BadRequestError, ConflictError, NotFoundError, IntegrityError) as exc:
            p.state, p.result = "CONFLICT", {"verified": False,
                "code": "WRITE_CONFLICT" if isinstance(exc, IntegrityError) else exc.error_code}
        else:
            p.state, p.result, p.applied_at = "APPLIED", result, now()
        return proposal_view(p)
    if p.payload.get('version') != 3:
        _require_current_update_preview(p.payload)
    return _execute(db, uid, p)


def _execute(db, uid, p, *, direct=False):
    mode = "DIRECT_WRITE" if direct else "USER_APPROVAL"
    index = None
    try:
        with db.begin_nested():
            if 'library_change' in p.payload:
                from server.services.workout_library_service import validate_proposal, apply_library_change
                if direct:
                    raise conflict('USER_APPROVAL_REQUIRED')
                change, template = validate_proposal(db, uid, p.payload)
                if p.payload.get('version') == 3:
                    result = apply_library_change(db, uid, change, template)
                    p.state, p.result, p.applied_at = 'APPLIED', result, now()
                    return proposal_view(p)
            pending = []
            for index, entry in enumerate(_entries(p.payload)):
                op, cycle, block, w = _recheck_target(db, uid, entry)
                expected = _versioned_values(op) if p.payload.get("version") == 2 else values(op, entry["before"])
                if _serialized(expected) != entry["after"]:
                    raise conflict("PREVIEW_CHANGED")
                pending.append((op, cycle, block, w, expected))
            written = []
            for index, (op, cycle, block, w, expected) in enumerate(pending):
                before_revision = w.plan_version if w is not None else None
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
                written.append({"before_revision": before_revision, **display_snapshot(w)})
            if 'library_change' in p.payload:
                from planner_core.database.models import ScheduledTemplateSource
                assert change.operation == 'SCHEDULE_TEMPLATE' and len(written) == 1
                link = ScheduledTemplateSource(workout_id=w.id, template_id=template.id, template_revision=template.revision)
                db.add(link)
                db.flush()
                db.refresh(link)
                if (link.workout_id, link.template_id, link.template_revision) != (w.id, template.id, template.revision):
                    raise conflict('READBACK_MISMATCH')
                written[0]['template_source'] = {'template_id': link.template_id, 'revision': link.template_revision}
            mark_stale_for_context(db, user_id=uid, context_type="plan_validation", context_id=f"cycle:{cycle.id}",
                                   stale_reason="gilo_plan_workout_written" if p.payload.get("source") == "GILO"
                                   else "mcp_plan_workout_written")
            result = {"verified": True, "authorization_mode": mode, "batch_id": p.id, "request_id": p.request_hash,
                      "workouts": written}
            if len(written) == 1:
                result["workout"] = snapshot(w)
    except (BadRequestError, ConflictError, NotFoundError, IntegrityError) as exc:
        code = exc.error_code if not isinstance(exc, IntegrityError) else "WRITE_CONFLICT"
        p.state, p.result = "CONFLICT", {"verified": False, "code": code, "operation_index": index,
                                       "authorization_mode": mode, "batch_id": p.id, "request_id": p.request_hash}
    else:
        p.state, p.result, p.applied_at = "APPLIED", result, now()
    return proposal_view(p)
