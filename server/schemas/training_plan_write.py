"""Untrusted single-workout inputs; user identity is never accepted here."""
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from server.domain.structured_workout import WorkoutSpecification
from planner_core.enums import WorkoutMainTypeNormalized


class SingleWorkoutOperation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True)

    operation: Literal["CREATE", "UPDATE"]
    date: date
    session_index: int = Field(strict=True, ge=1, le=20)
    workout_id: int | None = Field(default=None, strict=True, gt=0)
    expected_version: int | None = Field(default=None, strict=True, ge=1)
    title: str = Field(min_length=1, max_length=255)
    training_type: WorkoutMainTypeNormalized
    distance_km: Decimal | None = Field(default=None, ge=0, le=200, decimal_places=2)
    pace_text: str | None = Field(default=None, max_length=255)
    structured_workout: WorkoutSpecification | None = None

    @model_validator(mode="after")
    def check_identity_and_version(self):
        if self.operation == "UPDATE" and (self.workout_id is None or self.expected_version is None):
            raise ValueError("UPDATE_REQUIRES_ID_AND_VERSION")
        if self.operation == "CREATE" and (self.workout_id is not None or self.expected_version is not None):
            raise ValueError("CREATE_CANNOT_SPECIFY_ID_OR_VERSION")
        if self.training_type == WorkoutMainTypeNormalized.rest and (self.structured_workout is not None or self.distance_km not in (None, 0)):
            raise ValueError("REST_CANNOT_CONTAIN_RUNNING_STEPS")
        return self


class SingleWorkoutProposalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operations: list[SingleWorkoutOperation] = Field(min_length=1, max_length=1)
    client_request_id: str = Field(min_length=8, max_length=128)


class ApproveWorkoutProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class LocalPlanDay(BaseModel):
    date: date
    status: Literal["NO_ACTIVE_PLAN", "UNSCHEDULED", "REST", "SCHEDULED"]
    workouts: list[dict[str, JsonValue]]


class LocalPlanRead(BaseModel):
    cycle_id: int | None
    days: list[LocalPlanDay]


class LocalProposalRead(BaseModel):
    proposal_ref: str
    content_hash: str
    state: Literal["PENDING", "APPROVED", "APPLIED", "EXPIRED", "CONFLICT"]
    expires_at: datetime
    preview: dict[str, JsonValue]
    result: dict[str, JsonValue] | None
