from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from server.schemas.training_plan_write import SingleWorkoutOperation
from server.schemas.workout_library import LibraryInput, TemplateContent

Key = Annotated[str, StringConstraints(pattern=r"^@[a-z][a-z0-9_]{0,30}$")]
Id = Annotated[int, Field(strict=True, ge=1, le=2**63-1)]
Ref = Id | Key
Revision = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
Slot = Annotated[int, Field(strict=True, ge=1, le=20)]
Name = Annotated[str, Field(min_length=1, max_length=128)]


class CycleCreate(LibraryInput):
    operation: Literal["CREATE_CYCLE"]
    key: Key
    name: Name
    start: date
    end: date
    goal: str | None = Field(None, max_length=255)
    race: str | None = Field(None, max_length=128)
    race_date: date | None = None
    target_result: str | None = Field(None, max_length=64)


class CycleResize(LibraryInput):
    operation: Literal["RESIZE_CYCLE"]
    cycle: Id
    revision: Revision
    end: date


class PhaseCreate(LibraryInput):
    operation: Literal["CREATE_PHASE"]
    key: Key
    cycle: Ref
    name: Name
    start: date
    end: date
    goal: str | None = Field(None, max_length=1000)


class PhaseUpdate(LibraryInput):
    operation: Literal["UPDATE_PHASE"]
    phase: Id
    revision: Revision
    name: Name
    start: date
    end: date
    goal: str | None = Field(None, max_length=1000)


class PhaseArchive(LibraryInput):
    operation: Literal["ARCHIVE_PHASE"]
    phase: Id
    revision: Revision
    reason: str = Field(min_length=1, max_length=255)


class TemplateCreate(LibraryInput):
    operation: Literal["CREATE_TEMPLATE"]
    key: Key
    content: TemplateContent


class TemplateUpdate(LibraryInput):
    operation: Literal["UPDATE_TEMPLATE"]
    template: Id
    revision: Id
    content: TemplateContent


class WorkoutPut(LibraryInput):
    operation: Literal["CREATE_WORKOUT", "UPDATE_WORKOUT"]
    phase: Ref
    workout: SingleWorkoutOperation


class WorkoutSchedule(LibraryInput):
    operation: Literal["SCHEDULE_TEMPLATE"]
    phase: Ref
    template: Ref
    revision: Id
    day: date
    session: Slot


class WorkoutMove(LibraryInput):
    operation: Literal["MOVE_WORKOUT"]
    workout_id: Id
    revision: Id
    from_day: date
    phase: Ref
    day: date
    session: Slot


class WorkoutCancel(LibraryInput):
    operation: Literal["CANCEL_WORKOUT"]
    workout_id: Id
    revision: Id
    from_day: date
    reason: str = Field(min_length=1, max_length=255)


Operation = Annotated[CycleCreate | CycleResize | PhaseCreate | PhaseUpdate | PhaseArchive | TemplateCreate | TemplateUpdate |
                      WorkoutPut | WorkoutSchedule | WorkoutMove | WorkoutCancel, Field(discriminator="operation")]


class PlanChanges(LibraryInput):
    client_request_id: str = Field(min_length=8, max_length=128)
    operations: list[Operation] = Field(min_length=1, max_length=180)
