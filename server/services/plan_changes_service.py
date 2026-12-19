"""Compile a bounded, owner-scoped local changeset; never mutate during preview."""
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
import json
import re
from time import monotonic

from pydantic import ValidationError
from sqlalchemy import select

from planner_core.config import get_settings
from planner_core.database.models import PlannedWorkout, ScheduledTemplateSource, TrainingBlock, TrainingCycle, TrainingPlanWriteProposal, WorkoutTemplate
from planner_core.enums import BlockType, PlannedWorkoutLifecycleStatus, TrainingCycleStatus, WorkoutMainTypeNormalized
from server.domain.review_thresholds import HIGH_INTENSITY_TYPES
from server.domain.structured_workout import DistanceEnd, TimeEnd, WorkoutSpecification, preview, prescription_totals
from server.schemas.plan_changes import PlanChanges
from server.schemas.training_plan_write import SingleWorkoutOperation
from server.services import training_plan_write_service as plan

CONTRACT = "TRAINING_PLAN_CHANGES_V1"
VERSION = 4
MODELS = {"cycle": TrainingCycle, "phase": TrainingBlock, "workout": PlannedWorkout, "template": WorkoutTemplate}
CYCLE_FIELDS = ("name", "goal", "start_date", "end_date", "actual_start_date", "actual_end_date",
                "target_race_name", "target_race_date", "target_result", "status")
PHASE_FIELDS = ("cycle_id", "block_name", "start_date", "end_date", "target_text", "sort_order",
                "block_type", "phase_name", "week_index", "date_range_text", "focus",
                "target_distance_min_km", "target_distance_max_km", "planned_distance_km", "archived")
WORKOUT_FIELDS = ("cycle_id", "block_id", "workout_date", "session_index", "sort_order", "plan_version", "planned_content",
                  "main_type_normalized", "planned_distance_km", "target_pace_text", "structured_workout",
                  "workout_schema_version", "focus_note", "main_type_raw", "lifecycle_status",
                  "weekday", "date_text", "month_text", "phase_name", "is_locked")
TEMPLATE_FIELDS = ("name", "training_type", "scope", "purpose", "tags", "specification", "revision", "archived")
FIELDS = dict(zip(MODELS, (CYCLE_FIELDS, PHASE_FIELDS, WORKOUT_FIELDS, TEMPLATE_FIELDS)))


def _json(value):
    return json.loads(json.dumps(value, default=str, ensure_ascii=False))


def snapshot(kind, row):
    return {key: _json(value.value if hasattr(value, "value") else value)
            for key in FIELDS[kind] if (value := getattr(row, key)) is not None}


def revision(kind, row):
    return plan.digest(snapshot(kind, row))


def enabled():
    from server.services.workout_library_service import ensure_writes_enabled
    ensure_writes_enabled()
    if not get_settings().mcp_plan_changes_enabled:
        raise plan.conflict("PLAN_CHANGESET_DISABLED")


def _check_elapsed(start):
    if monotonic()-start >= get_settings().mcp_plan_changes_timeout_seconds:
        raise plan.conflict("PLAN_CHANGESET_TIMEOUT")


def _ordered(operations):
    creators = {}
    for i, op in enumerate(operations):
        if key := getattr(op, "key", None):
            if key in creators:
                raise plan.conflict("DUPLICATE_LOCAL_REFERENCE")
            creators[key] = (i, op.operation.removeprefix("CREATE_").lower())
    deps = {}
    for i, op in enumerate(operations):
        deps[i] = set()
        for kind in ("cycle", "phase", "template"):
            ref = getattr(op, kind, None)
            if isinstance(ref, str):
                if ref not in creators or creators[ref][1] != kind:
                    raise plan.conflict("INVALID_LOCAL_REFERENCE")
                deps[i].add(creators[ref][0])
    remaining, order = set(deps), []
    while remaining:
        ready = min((i for i in remaining if not deps[i] & remaining), default=None)
        if ready is None:
            raise plan.conflict("CYCLIC_DEPENDENCY")
        remaining.remove(ready)
        order.append(ready)
    return order


def _locked(db, model, uid, *where, cap=None):
    q = select(model).where(model.user_id == uid, *where).order_by(model.id).with_for_update()
    rows = list(db.scalars((q.limit(cap+1) if cap else q).execution_options(populate_existing=True)))
    if cap is not None and len(rows) > cap:
        raise plan.conflict("PLAN_CHANGESET_READ_LIMIT")
    return rows


def _range(cycle):
    return cycle.get("actual_start_date", cycle.get("start_date")), cycle.get("actual_end_date", cycle.get("end_date"))


def _inside(start, end, lower, upper):
    return bool(start and end and lower and upper and lower <= start <= end <= upper)


def _future(start, end, *, start_required=True):
    now = plan.today()
    if start > end or (start_required and start < now) or end < now or end >= now + timedelta(days=730):
        raise plan.conflict("INVALID_FUTURE_WINDOW")


def _metric(kind, value=None):
    return {"kind": kind, "value": value}


def _structure(w):
    try:
        return WorkoutSpecification.model_validate(w["structured_workout"]) if w.get("structured_workout") else None
    except ValidationError:
        return None


def _workout_metrics(w):
    rest = w["main_type_normalized"] == "rest"
    d = w.get("planned_distance_km")
    spec = _structure(w)
    steps = spec.expanded_steps() if spec else []
    exact_distance = bool(steps) and all(isinstance(s.end, DistanceEnd) for s in steps)
    exact_time = bool(steps) and all(isinstance(s.end, TimeEnd) for s in steps)
    metrics = preview(spec) if spec else None
    distance = _metric("EXACT", 0) if rest else (
        _metric("EXACT", metrics.exact_distance_target_m / 1000) if exact_distance else
        _metric("ESTIMATED", float(d)) if d is not None else _metric("UNKNOWN"))
    duration = _metric("EXACT", 0) if rest else (
        _metric("EXACT", metrics.exact_time_target_s) if exact_time else
        _metric("ESTIMATED", spec.estimated_duration_s) if spec and spec.estimated_duration_s is not None else _metric("UNKNOWN"))
    if not rest and duration["kind"] == "UNKNOWN" and (note := w.get("focus_note")):
        value = re.findall(r"^计划时长：(\d{1,4}) 分钟$", note, re.MULTILINE)
        if len(value) == 1:
            duration = _metric("ESTIMATED", int(value[0])*60)
    if not rest and duration["kind"] == "UNKNOWN" and metrics and metrics.pace_target_time_lower_s is not None:
        duration = _metric("ESTIMATED", round((metrics.pace_target_time_lower_s + metrics.pace_target_time_upper_s)/2))
    return distance, duration


def _weekly(workouts):
    values = {"distance_km": [], "quality_run_distance_km": [], "duration_s": []}
    recovery = set()
    unknown_quality = False
    for w in workouts:
        distance, duration = _workout_metrics(w)
        kind = w["main_type_normalized"]
        values["distance_km"].append(distance)
        values["duration_s"].append(duration)
        spec = _structure(w)
        if spec and any(step.intensity_zone is not None for step in spec.expanded_steps()):
            bound = prescription_totals(spec).quality_distance_m
            if bound.kind == 'EXACT':
                values['quality_run_distance_km'].append(_metric('EXACT',bound.lower/1000))
            else:
                unknown_quality = True
        elif kind in HIGH_INTENSITY_TYPES:
            spec = _structure(w)
            main = [s for s in spec.expanded_steps() if s.kind == "RUN"] if spec else []
            if main and all(isinstance(s.end, DistanceEnd) for s in main):
                values["quality_run_distance_km"].append(_metric("EXACT", sum(s.end.meters for s in main)/1000))
            else:
                unknown_quality = True
        elif kind in {"mixed", "unknown"}:
            unknown_quality = True
        if kind == "recovery":
            recovery.add(w["workout_date"])
    if unknown_quality:
        values["quality_run_distance_km"].append(_metric("UNKNOWN"))
    return {**{key: _metric("UNKNOWN") if any(m["kind"] == "UNKNOWN" for m in metrics) else
               _metric("ESTIMATED" if any(m["kind"] == "ESTIMATED" for m in metrics) else "EXACT",
                       round(sum(m["value"] for m in metrics), 3)) for key, metrics in values.items()},
            "explicit_recovery_days": len(recovery)}


def compile_changes(db, uid, request):
    started = monotonic()
    settings = get_settings()
    raw = request.model_dump(mode="json")
    if (len(request.operations) > settings.mcp_plan_changes_max_operations or
            len(json.dumps(raw, ensure_ascii=False).encode()) > 512_000):
        raise plan.conflict("PLAN_CHANGESET_TOO_LARGE")
    operations = request.operations
    order = _ordered(operations)
    data = {kind: {} for kind in MODELS}
    original_rows = {kind: {} for kind in MODELS}
    phase_refs, workout_refs, template_refs, cycle_refs = set(), set(), set(), set()
    for op in operations:
        for attr, target in (("cycle", cycle_refs), ("phase", phase_refs), ("template", template_refs),
                             ("workout_id", workout_refs)):
            ref = getattr(op, attr, None)
            if isinstance(ref, int):
                target.add(ref)
        if op.operation == "UPDATE_WORKOUT":
            workout_refs.add(op.workout.workout_id)

    def load(kind, rows):
        for row in rows:
            data[kind][row.id] = snapshot(kind, row)
            original_rows[kind][row.id] = row

    for kind, refs in (("workout", workout_refs), ("phase", phase_refs), ("template", template_refs)):
        rows = _locked(db, MODELS[kind], uid, MODELS[kind].id.in_(refs)) if refs else []
        if len(rows) != len(refs):
            raise plan.conflict("RESOURCE_UNAVAILABLE")
        load(kind, rows)
        if kind != "template":
            cycle_refs.update(row.cycle_id for row in rows)
    if cycle_refs or any(op.operation == "CREATE_CYCLE" for op in operations):
        load("cycle", _locked(db, TrainingCycle, uid, cap=250))
    if not cycle_refs <= data["cycle"].keys():
        raise plan.conflict("RESOURCE_UNAVAILABLE")
    if cycle_refs:
        for kind in ("phase", "workout"):
            model = MODELS[kind]
            load(kind, _locked(db, model, uid, model.cycle_id.in_(cycle_refs), cap=2500))
    affected_workouts = [original_rows["workout"][ref] for ref in sorted(workout_refs)]
    logs, protected = plan._load_workout_evidence(db, affected_workouts, lock=True)
    original = deepcopy(data)
    entries, touched, changed_cycles, changed_phases, affected_cycles, weeks, dates = [], set(), set(), set(), set(), set(), set()

    def get(kind, ref):
        if ref not in data[kind]:
            raise plan.conflict("RESOURCE_UNAVAILABLE")
        return data[kind][ref]

    def writable_cycle(ref):
        cycle = get("cycle", ref)
        if cycle["status"] not in {"draft", "active"}:
            raise plan.conflict("CYCLE_READ_ONLY")
        return cycle

    def save(kind, ref, after, **extras):
        if (kind, ref) in touched:
            raise plan.conflict("REPEATED_RESOURCE_MUTATION")
        touched.add((kind, ref))
        before = data[kind].get(ref)
        entries.append(dict(index=index, operation=op.operation, kind=kind, ref=ref, before=before, after=after, **extras))
        data[kind][ref] = after
        if kind == "workout":
            for item in (before, after):
                if item and item.get("workout_date"):
                    d = date.fromisoformat(item["workout_date"])
                    dates.add(d)
                    weeks.add((item["cycle_id"], (d-timedelta(days=d.weekday())).isoformat()))
                    affected_cycles.add(item["cycle_id"])

    def target(phase, day, slot, except_id=None):
        b = get("phase", phase)
        c = writable_cycle(b["cycle_id"])
        if b.get("archived"):
            raise plan.conflict("PHASE_ARCHIVED")
        _future(day, day)
        s = day.isoformat()
        if not _inside(s, s, *_range(c)) or not _inside(s, s, b.get("start_date"), b.get("end_date")):
            raise plan.conflict("WORKOUT_OUTSIDE_PHASE")
        for ref, w in data["workout"].items():
            if ref != except_id and (w["cycle_id"], w.get("workout_date"), w["session_index"]) == (b["cycle_id"], s, slot):
                raise plan.conflict("SLOT_OCCUPIED")
        return {"cycle_id": b["cycle_id"], "block_id": phase, "workout_date": s, "session_index": slot,
                "sort_order": slot}

    def protect(ref, day, rev):
        w = get("workout", ref)
        writable_cycle(w["cycle_id"])
        if w.get("workout_date") != day.isoformat() or w["plan_version"] != rev:
            raise plan.conflict("WORKOUT_VERSION_CONFLICT")
        _future(day, day)
        if w["is_locked"] or w["lifecycle_status"] != "planned" or ref in protected:
            raise plan.conflict("WORKOUT_HAS_EXECUTION_OR_LOCK")
        return w

    for index in order:
        _check_elapsed(started)
        op = operations[index]
        action = op.operation
        if action == "CREATE_CYCLE":
            _future(op.start, op.end)
            if op.race_date and not op.start <= op.race_date <= op.end:
                raise plan.conflict("RACE_OUTSIDE_CYCLE")
            dates.update((op.start, op.end))
            save("cycle", op.key, _json(dict(name=op.name, goal=op.goal, start_date=op.start, end_date=op.end,
                 target_race_name=op.race, target_race_date=op.race_date, target_result=op.target_result, status="draft")))
            changed_cycles.add(op.key)
        elif action == "RESIZE_CYCLE":
            c = writable_cycle(op.cycle)
            if plan.digest(c) != op.revision or not c.get("start_date") or c.get("actual_end_date"):
                raise plan.conflict("CYCLE_REVISION_OR_BOUNDARY_CONFLICT")
            _future(date.fromisoformat(c.get("actual_start_date", c["start_date"])), op.end, start_required=False)
            if c.get("target_race_date") and c["target_race_date"] > op.end.isoformat():
                raise plan.conflict("RACE_OUTSIDE_CYCLE")
            dates.add(op.end)
            save("cycle", op.cycle, {**c, "end_date": op.end.isoformat()})
            changed_cycles.add(op.cycle)
        elif action in {"CREATE_PHASE", "UPDATE_PHASE"}:
            updating = action == "UPDATE_PHASE"
            old = get("phase", op.phase) if updating else None
            cycle = old["cycle_id"] if old else op.cycle
            writable_cycle(cycle)
            _future(op.start, op.end, start_required=not updating or (old.get("start_date") != op.start.isoformat()))
            if old and (old.get("archived") or plan.digest(old) != op.revision or not old.get("start_date") or not old.get("end_date") or
                        (old["start_date"] < plan.today().isoformat() and
                         (old.get("target_text") != op.goal or old["block_name"] != op.name or old["start_date"] != op.start.isoformat()))):
                raise plan.conflict("PHASE_REVISION_OR_HISTORY_CONFLICT")
            ref = op.phase if updating else op.key
            sort = old["sort_order"] if old else max((b["sort_order"] for b in data["phase"].values() if b["cycle_id"] == cycle), default=0)+1
            save("phase", ref, {**(old or {}), "cycle_id": cycle, "block_name": op.name, "target_text": op.goal,
                                "start_date": op.start.isoformat(), "end_date": op.end.isoformat(),
                                "sort_order": sort, "block_type": old["block_type"] if old else "week", "archived": False})
            dates.add(op.end)
            if op.start >= plan.today():
                dates.add(op.start)
            changed_phases.add(ref)
            affected_cycles.add(cycle)
        elif action == "ARCHIVE_PHASE":
            b = get("phase", op.phase)
            writable_cycle(b["cycle_id"])
            if b.get("archived") or plan.digest(b) != op.revision or not b.get("start_date") or not b.get("end_date"):
                raise plan.conflict("PHASE_REVISION_OR_HISTORY_CONFLICT")
            _future(date.fromisoformat(b["start_date"]), date.fromisoformat(b["end_date"]))
            if any(w["block_id"] == op.phase for w in data["workout"].values()):
                raise plan.conflict("PHASE_HAS_LINKED_WORKOUTS")
            dates.update((date.fromisoformat(b["start_date"]), date.fromisoformat(b["end_date"])))
            save("phase", op.phase, {**b, "archived": True}, cancellation_reason=op.reason)
            changed_phases.add(op.phase)
            affected_cycles.add(b["cycle_id"])
        elif action in {"CREATE_TEMPLATE", "UPDATE_TEMPLATE"}:
            ref = op.key if action == "CREATE_TEMPLATE" else op.template
            old = data["template"].get(ref)
            if action == "UPDATE_TEMPLATE" and (not old or old["archived"] or old["revision"] != op.revision):
                raise plan.conflict("TEMPLATE_VERSION_CONFLICT")
            c = op.content
            save("template", ref, dict(name=c.specification.name, scope=c.scope, purpose=c.purpose, tags=c.tags,
                 training_type=c.training_type.value, specification=c.specification.model_dump(mode="json"),
                 revision=old["revision"]+1 if old else 1, archived=False))
        elif action in {"CREATE_WORKOUT", "UPDATE_WORKOUT", "SCHEDULE_TEMPLATE"}:
            provenance = {}
            if action == "SCHEDULE_TEMPLATE":
                t = get("template", op.template)
                if t["archived"] or t["revision"] != op.revision:
                    raise plan.conflict("TEMPLATE_VERSION_CONFLICT")
                spec = SingleWorkoutOperation(operation="CREATE", date=op.day, session_index=op.session,
                       title=t["name"], training_type=t["training_type"], structured_workout=t["specification"],
                       training_purpose=t.get("purpose"))
                provenance = {"template_source": {"template": op.template, "revision": op.revision}}
            else:
                spec = op.workout
            updating = action == "UPDATE_WORKOUT"
            if spec.operation != ("UPDATE" if updating else "CREATE"):
                raise plan.conflict("OPERATION_MISMATCH")
            ref = spec.workout_id if updating else f"#workout:{index}"
            old = protect(ref, spec.date, spec.expected_version) if updating else {}
            if updating and (old["block_id"] != op.phase or old["session_index"] != spec.session_index):
                raise plan.conflict("UPDATE_CANNOT_MOVE")
            place = target(op.phase, spec.date, spec.session_index, ref)
            save("workout", ref, {**old, **place, **_json(plan._versioned_values(spec)),
                 "main_type_normalized": spec.training_type.value,
                 "plan_version": old.get("plan_version", 0)+1, "is_locked": False, "lifecycle_status": "planned"}, **provenance)
        else:
            w = protect(op.workout_id, op.from_day, op.revision)
            if action == "MOVE_WORKOUT":
                place = target(op.phase, op.day, op.session, op.workout_id)
                if op.workout_id in logs and (w["cycle_id"] != place["cycle_id"] or w["session_index"] != op.session):
                    raise plan.conflict("LINKED_PLACEHOLDER_MOVE_CONFLICT")
                save("workout", op.workout_id, {**w, **place, "plan_version": w["plan_version"]+1,
                     "weekday": None, "date_text": None, "month_text": None, "phase_name": None})
            else:
                save("workout", op.workout_id, {**w, "plan_version": w["plan_version"]+1,
                     "lifecycle_status": "superseded"}, cancellation_reason=op.reason)

    if dates and (max(dates)-min(dates)).days >= settings.mcp_plan_changes_max_days:
        raise plan.conflict("PLAN_CHANGESET_DATE_LIMIT")
    for ref in changed_cycles:
        c = data["cycle"][ref]
        start, end = _range(c)
        for other, existing in data["cycle"].items():
            lower, upper = _range(existing)
            if (ref != other and existing["status"] in {"draft", "active"} and lower and upper and start <= upper and lower <= end):
                raise plan.conflict("CYCLE_OVERLAP_KEEP_EXISTING")
    for ref, b in data["phase"].items():
        if b.get("archived"):
            continue
        if ref not in changed_phases and b["cycle_id"] not in changed_cycles:
            continue
        start, end = b.get("start_date"), b.get("end_date")
        if not _inside(start, end, *_range(get("cycle", b["cycle_id"]))):
            raise plan.conflict("PHASE_OUTSIDE_CYCLE_OR_UNDATED")
        if ref in changed_phases:
            for other, neighbor in data["phase"].items():
                if other != ref and neighbor["cycle_id"] == b["cycle_id"] and not neighbor.get("archived"):
                    if not neighbor.get("start_date") or not neighbor.get("end_date"):
                        raise plan.conflict("PHASE_OVERLAP_UNVERIFIABLE")
                    if start <= neighbor["end_date"] and neighbor["start_date"] <= end:
                        raise plan.conflict("PHASE_OVERLAP")
    for w in data["workout"].values():
        if w["block_id"] not in changed_phases and w["cycle_id"] not in changed_cycles:
            continue
        day = w.get("workout_date")
        if not _inside(day, day, *_range(get("cycle", w["cycle_id"]))):
            raise plan.conflict("CHANGES_WOULD_ORPHAN_WORKOUT")
        phase = get("phase", w["block_id"])
        if phase.get("archived") or not _inside(day, day, phase.get("start_date"), phase.get("end_date")):
            raise plan.conflict("CHANGES_WOULD_ORPHAN_WORKOUT")
    weekly = []
    for cycle, start in sorted(weeks, key=lambda x: (str(x[0]), x[1])):
        stop = (date.fromisoformat(start)+timedelta(days=6)).isoformat()
        parts = {}
        for label, state in (("before", original), ("after", data)):
            rows = [w for w in state["workout"].values() if w["cycle_id"] == cycle and w["lifecycle_status"] == "planned"
                    and start <= w.get("workout_date", "") <= stop]
            parts[label] = _weekly(rows)
        weekly.append(dict(cycle=cycle, week_start=start, **parts))
    # Include loaded context in the approval hash without exposing extra rows.
    context_hash = plan.digest({k: {str(ref): row for ref, row in rows.items()} for k, rows in original.items()})
    _check_elapsed(started)
    return dict(entries=_json(entries), impact={"scope": "COMPLETE_DATED_PLAN_WEEK_PER_CYCLE", "weekly": weekly},
                context_hash=context_hash, affected_cycles=sorted(affected_cycles | changed_cycles, key=str))


def propose(db, uid, request):
    enabled()
    plan._lock_user(db, uid)
    plan._read_write_mode(db, uid)
    body = request.model_dump(mode="json")
    key = plan.digest([CONTRACT, request.client_request_id])
    prior = db.scalar(select(TrainingPlanWriteProposal).where(TrainingPlanWriteProposal.user_id == uid,
        TrainingPlanWriteProposal.request_hash == key).with_for_update())
    if prior:
        if prior.payload.get("changes") != body:
            raise plan.conflict("REQUEST_ID_REUSED")
        return plan.proposal_view(prior)
    output = compile_changes(db, uid, request)
    payload = dict(version=VERSION, authorization_mode="USER_APPROVAL", changes=body, **output)
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    if len(encoded) > 1_000_000:
        raise plan.conflict("PLAN_CHANGESET_PREVIEW_TOO_LARGE")
    p = TrainingPlanWriteProposal(user_id=uid, request_hash=key, content_hash=plan.digest(payload),
                                  payload=payload, expires_at=plan.now().replace(microsecond=0)+timedelta(hours=24))
    db.add(p)
    db.flush()
    return plan.proposal_view(p)


def revalidate(db, uid, payload):
    enabled()
    compiled = compile_changes(db, uid, PlanChanges.model_validate(payload["changes"]))
    if any(payload[k] != value for k, value in compiled.items()):
        raise plan.conflict("PLAN_CHANGED")
    return compiled


def write(db, uid, payload):
    started = monotonic()
    compiled = revalidate(db, uid, payload)
    ids, receipt = {}, []
    for entry in compiled["entries"]:
        _check_elapsed(started)
        kind, ref, values = entry["kind"], entry["ref"], dict(entry["after"])
        model = MODELS[kind]
        for key, val in values.items():
            if key in {"cycle_id", "block_id"} and isinstance(val, str):
                values[key] = ids[val]
            if isinstance(val, str):
                if key in {"start_date", "end_date", "actual_start_date", "actual_end_date", "target_race_date", "workout_date"}:
                    values[key] = date.fromisoformat(val)
                elif key in {"planned_distance_km", "target_distance_min_km", "target_distance_max_km"}:
                    values[key] = Decimal(val)
                elif key in {"status", "block_type", "main_type_normalized", "lifecycle_status"}:
                    enum = {"status": TrainingCycleStatus, "block_type": BlockType, "main_type_normalized": WorkoutMainTypeNormalized,
                            "lifecycle_status": PlannedWorkoutLifecycleStatus}[key]
                    values[key] = enum(val)
        if entry["before"] is None:
            row = model(user_id=uid, **values)
            db.add(row)
        else:
            row = db.scalar(select(model).where(model.id == ref, model.user_id == uid).with_for_update())
            if row is None:
                raise plan.conflict("RESOURCE_UNAVAILABLE")
            for key, value in values.items():
                setattr(row, key, value)
        db.flush()
        db.refresh(row)
        if row.user_id != uid or any(getattr(row, key) != value for key, value in values.items()):
            raise plan.conflict("READBACK_MISMATCH")
        ids[ref] = row.id
        out = {"operation": entry["operation"], "index": entry["index"], "ref": ref, "id": row.id, "after": snapshot(kind, row)}
        if source := entry.get("template_source"):
            template = ids[source["template"]] if isinstance(source["template"], str) else source["template"]
            link = ScheduledTemplateSource(workout_id=row.id, template_id=template, template_revision=source["revision"])
            db.add(link)
            db.flush()
            db.refresh(link)
            if link.template_id != template or link.template_revision != source["revision"]:
                raise plan.conflict("READBACK_MISMATCH")
            out["template_source"] = {"id": template, "revision": link.template_revision}
        receipt.append(out)
    for ref in compiled["affected_cycles"]:
        plan.mark_stale_for_context(db, user_id=uid, context_type="plan_validation",
            context_id=f"cycle:{ids.get(ref, ref)}", stale_reason="mcp_plan_changes_applied")
    _check_elapsed(started)
    return {"verified": True, "authorization_mode": "USER_APPROVAL", "operations": receipt}
