"""A device-neutral, explicitly structured running workout."""

from hashlib import sha256
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class WorkoutModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class DistanceEnd(WorkoutModel):
    kind: Literal["DISTANCE"]
    meters: int = Field(strict=True, gt=0, le=200_000)


class TimeEnd(WorkoutModel):
    kind: Literal["TIME"]
    seconds: int = Field(strict=True, gt=0, le=86_400)


class LapButtonEnd(WorkoutModel):
    kind: Literal["LAP_BUTTON"]


class OpenTarget(WorkoutModel):
    kind: Literal["OPEN"] = "OPEN"


class PaceTarget(WorkoutModel):
    kind: Literal["PACE_RANGE"]
    fastest_seconds_per_km: int = Field(strict=True, ge=60, le=3_600)
    slowest_seconds_per_km: int = Field(strict=True, ge=60, le=3_600)

    @model_validator(mode="after")
    def validate_order(self):
        if self.fastest_seconds_per_km > self.slowest_seconds_per_km:
            raise ValueError("fastest pace must be no slower than slowest pace")
        return self


class HeartRateTarget(WorkoutModel):
    kind: Literal["HEART_RATE_RANGE"]
    min_bpm: int = Field(strict=True, ge=30, le=250)
    max_bpm: int = Field(strict=True, ge=30, le=250)

    @model_validator(mode="after")
    def validate_order(self):
        if self.min_bpm > self.max_bpm:
            raise ValueError("minimum heart rate exceeds maximum")
        return self


End = Annotated[DistanceEnd | TimeEnd | LapButtonEnd, Field(discriminator="kind")]
Target = Annotated[OpenTarget | PaceTarget | HeartRateTarget, Field(discriminator="kind")]


class Step(WorkoutModel):
    kind: Literal["WARMUP", "RUN", "RECOVERY", "REST", "COOLDOWN"]
    end: End
    target: Target = Field(default_factory=OpenTarget)


class Repeat(WorkoutModel):
    """All child steps execute on every iteration, including the final one."""

    kind: Literal["REPEAT"]
    iterations: int = Field(strict=True, ge=2, le=50)
    steps: tuple[Step, ...] = Field(min_length=1, max_length=32)


Instruction = Annotated[Step | Repeat, Field(discriminator="kind")]


class WorkoutSpecification(WorkoutModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1_000)
    sport_type: Literal["RUNNING"] = "RUNNING"
    workout_version: int = Field(default=1, strict=True, ge=1)
    estimated_distance_m: int | None = Field(default=None, strict=True, gt=0, le=200_000)
    estimated_duration_s: int | None = Field(default=None, strict=True, gt=0, le=86_400)
    steps: tuple[Instruction, ...] = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def validate_size(self):
        count = sum(item.iterations * len(item.steps) if isinstance(item, Repeat) else 1 for item in self.steps)
        if count > 500:
            raise ValueError("workout exceeds 500 executable steps")
        return self

    def expanded_steps(self) -> tuple[Step, ...]:
        return tuple(step for item in self.steps for step in (
            item.steps * item.iterations if isinstance(item, Repeat) else (item,)
        ))

    def content_hash(self) -> str:
        # Frozen field order; include a namespace to permit future canonical-format migrations.
        return sha256(b"gaitlogic-workout-v1\0" + self.model_dump_json().encode("utf-8")).hexdigest()


class WorkoutPreview(WorkoutModel):
    executable_steps: int
    distance_target_m: int
    main_run_distance_target_m: int
    time_target_s: int
    manual_lap_steps: int
    estimated_distance_m: int | None
    estimated_duration_s: int | None
    recovery_distance_target_m: int
    recovery_time_target_s: int
    exact_distance_target_m: int | None
    exact_time_target_s: int | None
    pace_target_time_lower_s: float | None
    pace_target_time_upper_s: float | None


def preview(workout: WorkoutSpecification) -> WorkoutPreview:
    steps = workout.expanded_steps()
    recoveries = [step for step in steps if step.kind in {'RECOVERY', 'REST'}]
    meters = sum(step.end.meters for step in steps if isinstance(step.end, DistanceEnd))
    seconds = sum(step.end.seconds for step in steps if isinstance(step.end, TimeEnd))
    distances = [step for step in steps if isinstance(step.end, DistanceEnd)]
    target_bound = bool(distances) and all(
        isinstance(step.end, TimeEnd) or isinstance(step.end, DistanceEnd) and isinstance(step.target, PaceTarget)
        for step in steps
    )
    return WorkoutPreview(
        executable_steps=len(steps),
        distance_target_m=meters,
        main_run_distance_target_m=sum(
            step.end.meters for step in steps if step.kind == "RUN" and isinstance(step.end, DistanceEnd)
        ),
        time_target_s=seconds,
        manual_lap_steps=sum(isinstance(step.end, LapButtonEnd) for step in steps),
        estimated_distance_m=workout.estimated_distance_m,
        estimated_duration_s=workout.estimated_duration_s,
        recovery_distance_target_m=sum(step.end.meters for step in recoveries if isinstance(step.end, DistanceEnd)),
        recovery_time_target_s=sum(step.end.seconds for step in recoveries if isinstance(step.end, TimeEnd)),
        exact_distance_target_m=meters if len(distances) == len(steps) else None,
        exact_time_target_s=seconds if all(isinstance(step.end, TimeEnd) for step in steps) else None,
        pace_target_time_lower_s=round(seconds + sum(step.end.meters * step.target.fastest_seconds_per_km / 1000 for step in distances), 3) if target_bound else None,
        pace_target_time_upper_s=round(seconds + sum(step.end.meters * step.target.slowest_seconds_per_km / 1000 for step in distances), 3) if target_bound else None,
    )
