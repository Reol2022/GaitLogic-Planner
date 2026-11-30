"""User-owned candidate lifecycle and bounded read-only Coach context."""

import json
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from planner_core.database.models import RunnerMemory, RunnerMemoryPreference, UserAccount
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


def propose(db: Session, user_id: int, data: MemoryInput, today: date, *, source: str) -> RunnerMemory:
    _lock_owner(db, user_id)
    if not enabled(db, user_id, for_update=True):
        raise PermissionError
    if data.valid_until is not None and (
        not 0 <= (data.valid_until - today).days <= 7
        or VALUES["TEMP_REST_DAY"][data.valid_until.weekday()] != data.value
    ):
        raise ValueError("invalid temporary date")
    active = _active(db, user_id, data.kind)
    baseline = active.id if active else None
    existing = db.scalar(select(RunnerMemory).where(
        RunnerMemory.user_id == user_id, RunnerMemory.subject == data.kind,
        RunnerMemory.value == data.value, RunnerMemory.valid_until == data.valid_until,
        (RunnerMemory.status == "active") | (
            (RunnerMemory.status == "pending_confirmation") & (RunnerMemory.supersedes_id == baseline)
        ),
    ).order_by(RunnerMemory.version.desc()).limit(1).with_for_update().execution_options(populate_existing=True))
    if existing is not None:
        db.commit()
        return existing
    previous = db.scalar(select(RunnerMemory.version).where(
        RunnerMemory.user_id == user_id, RunnerMemory.subject == data.kind
    ).order_by(RunnerMemory.version.desc()).limit(1).with_for_update()) or 0
    row = RunnerMemory(user_id=user_id, subject=data.kind, kind=data.kind, value=data.value,
                       valid_until=data.valid_until, status="pending_confirmation", source_type=source,
                       version=previous + 1, supersedes_id=baseline)
    db.add(row)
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
        active = _active(db, user_id, row.subject)
        if (active.id if active else None) != row.supersedes_id:
            raise MemoryConflict
        if active:
            active.status = "superseded"
        row.status = "active"
    else:
        row.status = "rejected"
        row.value = None
    db.commit()
    return row


def erase(db: Session, user_id: int, memory_id: int | None = None) -> None:
    _lock_owner(db, user_id)
    query = delete(RunnerMemory).where(RunnerMemory.user_id == user_id)
    if memory_id is not None:
        query = query.where(RunnerMemory.subject == _owned(db, user_id, memory_id).subject)
    db.execute(query)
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
    ).order_by(RunnerMemory.kind, RunnerMemory.version.desc()).limit(8))
    values = {}
    for row in rows:
        if row.kind in values or row.value not in VALUES.get(row.kind, ()):
            continue
        # A future temporary constraint is only an exception for its explicit date.
        values[row.kind] = {"kind": row.kind, "value": row.value, "status": "confirmed_preference",
                            "source": "user_confirmed", "date": row.valid_until.isoformat() if row.valid_until else None}
    result = list(values.values())
    return result if len(json.dumps(result, ensure_ascii=False)) <= 640 else []
