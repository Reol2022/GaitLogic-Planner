"""User-owned candidate lifecycle and bounded read-only Coach context."""

import json
from hashlib import sha256
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from planner_core.database.models import CoachConversation, CoachMessage, RunnerMemory, RunnerMemoryPreference, UserAccount
from server.domain.runner_memory import MemoryInput, VALUES
from server.services.training_cycle_lifecycle_service import get_active_cycle


class MemoryConflict(Exception):
    pass


def enabled(db: Session, user_id: int, *, for_update: bool = False) -> bool:
    setting = db.get(RunnerMemoryPreference, user_id, populate_existing=True, with_for_update=for_update)
    return setting is not None and setting.enabled


def _lock_owner(db: Session, user_id: int) -> None:
    # One lock order for all writes, including opt-out and erasure.
    if db.scalar(select(UserAccount.id).where(UserAccount.id == user_id).with_for_update()) is None:
        raise LookupError


def set_enabled(db: Session, user_id: int, value: bool) -> None:
    _lock_owner(db, user_id)
    row = db.get(RunnerMemoryPreference, user_id, populate_existing=True, with_for_update=True)
    if row is None:
        db.add(RunnerMemoryPreference(user_id=user_id, enabled=value))
    else:
        row.enabled = value
        row.revision = (row.revision or 0) + 1
    db.commit()


def _owned(db: Session, user_id: int, memory_id: int) -> RunnerMemory:
    row = db.scalar(select(RunnerMemory).where(RunnerMemory.id == memory_id, RunnerMemory.user_id == user_id)
                    .with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise LookupError
    return row


def _active(db: Session, user_id: int, subject: str) -> RunnerMemory | None:
    return db.scalar(select(RunnerMemory).where(
        RunnerMemory.user_id == user_id, RunnerMemory.subject == subject, RunnerMemory.status == "active",
    ).order_by(RunnerMemory.version.desc()).limit(1).with_for_update().execution_options(populate_existing=True))


def _available(row: RunnerMemory, today: date) -> bool:
    return row.valid_until is None or row.valid_until >= today


def _goal_subject(kind: str, cycle) -> str:
    # A change to the underlying race invalidates even a candidate for the same cycle id.
    if cycle is None:
        return f"{kind}:none"
    payload = [cycle.id, cycle.target_race_name, str(cycle.target_race_date), cycle.target_result]
    return f"{kind}:" + sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()[:24]


def generation(db: Session, user_id: int) -> int | None:
    row = db.get(RunnerMemoryPreference,user_id,populate_existing=True)
    return int(row.revision or 0) if row is not None and row.enabled else None


def _bump(db: Session, user_id: int) -> None:
    row=db.get(RunnerMemoryPreference,user_id,populate_existing=True,with_for_update=True)
    if row is not None:
        row.revision=(row.revision or 0)+1


def propose(db: Session, user_id: int, data: MemoryInput, today: date, *, source: str,
            source_message_id: str | None = None, expected_generation: int | None = None) -> RunnerMemory:
    _lock_owner(db, user_id)
    if not enabled(db, user_id, for_update=True):
        raise PermissionError
    if expected_generation is not None and generation(db,user_id)!=expected_generation:
        raise MemoryConflict
    source_ref=None
    if source_message_id:
        message=db.scalar(select(CoachMessage).join(CoachConversation).where(
            CoachMessage.public_id==source_message_id,CoachConversation.user_id==user_id,CoachConversation.default_owner_id==user_id,
            CoachMessage.role=="user",CoachMessage.status=="completed").with_for_update())
        if message is None or message.response_kind=="DELETED" or not message.content:
            raise LookupError
        newer=db.scalar(select(CoachMessage.id).where(CoachMessage.conversation_id==message.conversation_id,
            CoachMessage.role=="user",CoachMessage.sequence_no>message.sequence_no).limit(1).with_for_update())
        if newer is not None:
            raise MemoryConflict
        source_ref=f"coach_message:{message.public_id}"
    if data.valid_until is not None and (
        not 0 <= (data.valid_until - today).days <= 7
        or VALUES[data.kind][data.valid_until.weekday()] != data.value
    ):
        raise ValueError("invalid temporary date")
    subject = data.kind
    if data.kind in {"TEMP_REST_DAY","TEMP_QUALITY_DAY"}:
        legacy=db.scalar(select(RunnerMemory).where(RunnerMemory.user_id==user_id,
            RunnerMemory.subject==data.kind,RunnerMemory.valid_until==data.valid_until,
            RunnerMemory.status.in_(("active","pending_confirmation"))).limit(1))
        subject=data.kind if legacy else f"{data.kind}:{data.valid_until.isoformat()}"
    if data.kind == "GOAL_DISCUSSION":
        subject = "GOAL_DISCUSSION:" + sha256(data.value.encode()).hexdigest()[:24]
    elif data.kind in {"GOAL_CANCEL", "GOAL_RESULT"}:
        cycle = get_active_cycle(db, user_id, as_of_date=today)
        if cycle is None and data.kind == "GOAL_CANCEL":
            raise ValueError("no active goal to cancel")
        subject = _goal_subject(data.kind, cycle)
    active = _active(db, user_id, subject)
    baseline = active.id if active else None
    existing = db.scalar(select(RunnerMemory).where(
        RunnerMemory.user_id == user_id, RunnerMemory.subject == subject,
        RunnerMemory.value == data.value, RunnerMemory.valid_until == data.valid_until,
        (RunnerMemory.status == "active") | (
            (RunnerMemory.status == "pending_confirmation") & (RunnerMemory.supersedes_id == baseline)
        ),
    ).order_by(RunnerMemory.version.desc()).limit(1).with_for_update().execution_options(populate_existing=True))
    if existing is not None:
        db.commit()
        return existing
    previous = db.scalar(select(RunnerMemory.version).where(
        RunnerMemory.user_id == user_id, RunnerMemory.subject == subject
    ).order_by(RunnerMemory.version.desc()).limit(1).with_for_update()) or 0
    row = RunnerMemory(user_id=user_id, subject=subject, kind=data.kind, value=data.value,
                       valid_until=data.valid_until, status="pending_confirmation", source_type=source, source_ref=source_ref,
                       version=previous + 1, supersedes_id=baseline)
    db.add(row)
    _bump(db,user_id)
    db.commit()
    return row


def decide(db: Session, user_id: int, memory_id: int, accept: bool, today: date) -> RunnerMemory:
    _lock_owner(db, user_id)
    row = _owned(db, user_id, memory_id)
    if not enabled(db, user_id, for_update=True):
        raise PermissionError
    if row.status != "pending_confirmation" or not _available(row, today):
        raise MemoryConflict
    if accept:
        if row.kind in {"GOAL_CANCEL", "GOAL_RESULT"}:
            cycle = get_active_cycle(db, user_id, as_of_date=today)
            if row.subject != _goal_subject(row.kind, cycle):
                raise MemoryConflict
        active = _active(db, user_id, row.subject)
        if (active.id if active else None) != row.supersedes_id:
            raise MemoryConflict
        if active:
            active.status = "superseded"
        row.status = "active"
    else:
        row.status = "rejected"
        row.value = None
    _bump(db,user_id)
    db.commit()
    return row


def erase(db: Session, user_id: int, memory_id: int | None = None) -> None:
    _lock_owner(db, user_id)
    query = delete(RunnerMemory).where(RunnerMemory.user_id == user_id)
    if memory_id is not None:
        query = query.where(RunnerMemory.subject == _owned(db, user_id, memory_id).subject)
    db.execute(query)
    _bump(db,user_id)
    db.commit()


def memories(db: Session, user_id: int, today: date) -> list[RunnerMemory]:
    return list(db.scalars(select(RunnerMemory).where(
        RunnerMemory.user_id == user_id,
        RunnerMemory.status.in_(("active", "pending_confirmation")),
        (RunnerMemory.valid_until.is_(None)) | (RunnerMemory.valid_until >= today),
    ).order_by(RunnerMemory.id.desc()).limit(100)))


def profile(db: Session, user_id: int, today: date) -> dict:
    cycle = get_active_cycle(db, user_id, as_of_date=today)
    return {"current_cycle": None if cycle is None else {
        "source_ref": f"training_cycle:{cycle.id}", "name": cycle.name,
        "race_name": cycle.target_race_name, "race_date": cycle.target_race_date,
        "target_result": cycle.target_result,
        "updated_at": cycle.updated_at,
    }}


def context_memory(db: Session, user_id: int, today: date, kinds: tuple[str, ...]) -> list[dict]:
    if not kinds or not enabled(db, user_id):
        return []
    rows = db.scalars(select(RunnerMemory).where(
        RunnerMemory.user_id == user_id, RunnerMemory.status == "active", RunnerMemory.kind.in_(kinds),
        (RunnerMemory.valid_until.is_(None)) | (RunnerMemory.valid_until >= today),
    ).order_by(RunnerMemory.kind, RunnerMemory.valid_until.asc(), RunnerMemory.id.desc()).limit(40))
    values = {}
    goals = {"GOAL_RESULT", "GOAL_CANCEL"}
    cycle = get_active_cycle(db, user_id, as_of_date=today) if goals.intersection(kinds) else None
    for row in rows:
        key = (row.kind, row.valid_until) if row.kind in {"TEMP_REST_DAY","TEMP_QUALITY_DAY"} else row.kind
        if key in values:
            continue
        if row.kind in goals:
            if (row.subject != _goal_subject(row.kind, cycle) or row.value is None
                    or (today - row.updated_at.date()).days > 30):
                continue
            values[row.kind] = {"kind": row.kind, "value": row.value, "status": "goal_candidate",
                                "source": "user_confirmed_for_discussion", "date": None}
            continue
        if row.kind == "RESPONSE_SUPPRESSION" or row.value not in VALUES.get(row.kind, ()):
            continue
        # A future temporary constraint is only an exception for its explicit date.
        values[key] = {"kind": row.kind, "value": row.value, "status": "confirmed_preference",
                            "source": "user_confirmed", "date": row.valid_until.isoformat() if row.valid_until else None}
    result = []
    order=("TEMP_REST_DAY","TEMP_QUALITY_DAY","GOAL_CANCEL","GOAL_RESULT","QUALITY_DAY","REST_DAY","SESSION_FORMAT","RUN_TIME","HOT_DAY_FORMAT","ANSWER_DETAIL")
    sorted_values=sorted(values.values(), key=lambda row: (order.index(row["kind"]),row.get("date") or ""))
    for value in sorted_values:
        if len(result)>=4:
            break
        prospective=[*result,value]
        if len(json.dumps(prospective,ensure_ascii=False))<=640:
            result=prospective
    return result


def read_source(db:Session,user_id:int,memory_id:int) -> dict:
    row=db.scalar(select(RunnerMemory).where(RunnerMemory.user_id==user_id,RunnerMemory.id==memory_id))
    if row is None:
        raise LookupError
    result={"source_type":row.source_type,"source_ref":row.source_ref,"message":None,"occurred_at":None}
    if row.source_ref and row.source_ref.startswith("coach_message:"):
        message=db.scalar(select(CoachMessage).join(CoachConversation).where(
            CoachMessage.public_id==row.source_ref.split(":",1)[1],CoachConversation.user_id==user_id,
            CoachMessage.role=="user",CoachMessage.status=="completed"))
        if message is not None and message.response_kind!="DELETED":
            result.update(message=message.content,occurred_at=message.completed_at)
    return result

def suppress_training_response(db: Session, user_id: int, kind: str) -> RunnerMemory:
    """An explicit owner correction suppresses a response type until erased."""
    from server.domain.personal_training_response import LABELS
    if kind not in LABELS:
        raise ValueError("unsupported response type")
    _lock_owner(db, user_id)
    if not enabled(db, user_id, for_update=True):
        raise PermissionError
    subject = f"RESPONSE_SUPPRESSION:{kind}"
    active = _active(db, user_id, subject)
    if active is not None:
        db.commit()
        return active
    previous = db.scalar(select(RunnerMemory.version).where(
        RunnerMemory.user_id == user_id, RunnerMemory.subject == subject
    ).order_by(RunnerMemory.version.desc()).limit(1).with_for_update()) or 0
    row = RunnerMemory(user_id=user_id, subject=subject, kind="RESPONSE_SUPPRESSION",
                       value=kind, status="active", source_type="user_structured", version=previous+1)
    db.add(row)
    _bump(db, user_id)
    db.commit()
    return row
