from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from planner_core.config import get_settings
from planner_core.database.models import UserAccount
from server.api.deps import get_current_user, get_db
from server.domain.runner_memory import MemoryInput, MemorySetting, extract_candidate
from server.services import runner_memory as memory
from server.services.weekly_review_stats_service import local_today

router = APIRouter(prefix="/runner-memory", tags=["runner memory"])
DB = Annotated[Session, Depends(get_db)]
User = Annotated[UserAccount, Depends(get_current_user)]


class MemoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    value: str | None
    status: str
    source_type: str
    source_ref: str | None = None
    valid_until: date | None
    version: int
    updated_at: datetime


class ExtractInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=200)


def _available() -> None:
    if not get_settings().runner_memory_enabled:
        raise HTTPException(404, "Runner memory is unavailable")


@router.get("")
def status(db: DB, user: User, response: Response):
    response.headers["Cache-Control"] = "no-store"
    if not get_settings().runner_memory_enabled:
        return {"available": False, "enabled": False, "items": [], "profile": None}
    today = local_today()
    return {"available": True, "enabled": memory.enabled(db, user.id),
            "items": [MemoryRead.model_validate(row) for row in memory.memories(db, user.id, today)],
            "profile": memory.profile(db, user.id, today)}


@router.put("/setting")
def setting(payload: MemorySetting, db: DB, user: User):
    _available()
    memory.set_enabled(db, user.id, payload.enabled)
    return {"enabled": payload.enabled}


def _write(db: Session, callback):
    try:
        return callback()
    except (PermissionError, LookupError, memory.MemoryConflict, ValueError) as exc:
        db.rollback()
        if isinstance(exc, PermissionError):
            raise HTTPException(409, "Runner memory is not enabled") from None
        if isinstance(exc, LookupError):
            raise HTTPException(404, "Memory not found") from None
        if isinstance(exc, memory.MemoryConflict):
            raise HTTPException(409, "Memory changed, expired or is no longer pending") from None
        raise HTTPException(422, "Invalid memory constraint") from None


@router.post("/extract", response_model=MemoryInput | None)
def extract(payload: ExtractInput, db: DB, user: User):
    _available()
    if not memory.enabled(db, user.id):
        raise HTTPException(409, "Runner memory is not enabled")
    return extract_candidate(payload.message, local_today())


@router.get("/insights")
def insights(db: DB, user: User, response: Response):
    from server.services.runner_memory_insights import project
    _available()
    response.headers["Cache-Control"] = "no-store"
    if not memory.enabled(db, user.id):
        raise HTTPException(409, "Runner memory is not enabled")
    return project(db, user.id, local_today())


@router.get("/responses")
def personal_responses(db: DB, user: User, response: Response, as_of: date | None = None):
    from server.services.personal_training_response import assess_personal_response
    _available()
    response.headers["Cache-Control"] = "no-store"
    return assess_personal_response(db, user.id, min(as_of or local_today(), local_today()))


@router.post("/responses/{kind}/suppress", response_model=MemoryRead)
def suppress_response(kind: str, db: DB, user: User):
    _available()
    return _write(db, lambda: memory.suppress_training_response(db, user.id, kind))


@router.post("", response_model=MemoryRead)
def propose(payload: MemoryInput, db: DB, user: User):
    _available()
    return _write(db, lambda: memory.propose(db, user.id, payload, local_today(), source="user_structured"))


@router.get("/{memory_id}/source")
def source(memory_id:int,db:DB,user:User,response:Response):
    _available()
    response.headers["Cache-Control"]="no-store"
    try:
        return memory.read_source(db,user.id,memory_id)
    except LookupError:
        raise HTTPException(404,"Memory not found") from None


@router.post("/{memory_id}/confirm", response_model=MemoryRead)
def confirm(memory_id: int, db: DB, user: User):
    _available()
    return _write(db, lambda: memory.decide(db, user.id, memory_id, True, local_today()))


@router.post("/{memory_id}/reject", response_model=MemoryRead)
def reject(memory_id: int, db: DB, user: User):
    _available()
    return _write(db, lambda: memory.decide(db, user.id, memory_id, False, local_today()))


@router.delete("/{memory_id}", status_code=204)
def remove(memory_id: int, db: DB, user: User):
    _available()
    _write(db, lambda: memory.erase(db, user.id, memory_id))
    return Response(status_code=204)


@router.delete("", status_code=204)
def clear(db: DB, user: User):
    _available()
    _write(db, lambda: memory.erase(db, user.id))
    return Response(status_code=204)
