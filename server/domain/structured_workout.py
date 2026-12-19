"""A device-neutral, explicitly structured running workout."""

from hashlib import sha256
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator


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
    intensity_zone: Literal["REC", "E", "M", "T1", "T2", "I", "R"] | None = None

    @model_serializer(mode="wrap")
    def serialize_step(self, handler):
        # Keep hashes and device payloads of legacy specifications identical.
        value = handler(self)
        if self.intensity_zone is None:
            value.pop("intensity_zone", None)
        return value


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


class QuantityBounds(WorkoutModel):
    kind: Literal["EXACT", "ESTIMATED", "UNKNOWN"]
    known_target: float
    lower: float | None = None
    upper: float | None = None


class ZonePrescription(WorkoutModel):
    zone: Literal["REC", "E", "M", "T1", "T2", "I", "R", "REST", "UNKNOWN"]
    distance_m: QuantityBounds
    duration_s: QuantityBounds
    step_count: int


class PrescriptionTotals(WorkoutModel):
    distance_m: QuantityBounds
    duration_s: QuantityBounds
    zones: tuple[ZonePrescription, ...]
    quality_distance_m: QuantityBounds
    run_steps: int
    recovery_steps: int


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
    prescription_totals: PrescriptionTotals | None = None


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
        prescription_totals=prescription_totals(workout),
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


def _step_zone(step: Step) -> str:
    if step.kind == "REST":
        return "REST"
    if step.intensity_zone is not None:
        return step.intensity_zone
    if step.kind == "RECOVERY":
        return "REC"  # a planned recovery role, not measured physiology
    return "UNKNOWN"


def _step_bounds(step: Step, measure: str) -> tuple[float, float | None, float | None, bool]:
    if measure == "distance":
        if isinstance(step.end, DistanceEnd):
            return step.end.meters,step.end.meters,step.end.meters,True
        if isinstance(step.end, TimeEnd):
            if step.kind == "REST":
                return 0,0,0,True
            if isinstance(step.target, PaceTarget):
                return 0,1000*step.end.seconds/step.target.slowest_seconds_per_km,1000*step.end.seconds/step.target.fastest_seconds_per_km,False
    elif isinstance(step.end, TimeEnd):
        return step.end.seconds,step.end.seconds,step.end.seconds,True
    elif isinstance(step.end, DistanceEnd) and isinstance(step.target, PaceTarget):
        return 0,step.end.meters*step.target.fastest_seconds_per_km/1000,step.end.meters*step.target.slowest_seconds_per_km/1000,False
    return 0,None,None,False


def _sum_bounds(parts) -> QuantityBounds:
    parts = list(parts)
    known = round(sum(part[0] for part in parts),3)
    if any(part[1] is None or part[2] is None for part in parts):
        return QuantityBounds(kind="UNKNOWN",known_target=known)
    lower = round(sum(part[1] for part in parts),3)
    upper = round(sum(part[2] for part in parts),3)
    return QuantityBounds(kind="EXACT" if all(part[3] for part in parts) else "ESTIMATED",
                          known_target=known,lower=lower,upper=upper)


def prescription_totals(workout: WorkoutSpecification) -> PrescriptionTotals:
    """Declared prescription zones. Distance, elapsed time and step count remain independent."""
    steps = workout.expanded_steps()
    groups = {}
    quality = []
    for step in steps:
        zone = _step_zone(step)
        groups.setdefault(zone,[]).append(step)
        if zone in {"T1","T2","I","R"}:
            quality.append(_step_bounds(step,"distance"))
        elif zone == "UNKNOWN":
            quality.append((0,None,None,False))
    return PrescriptionTotals(
        distance_m=_sum_bounds(_step_bounds(step,"distance") for step in steps),
        duration_s=_sum_bounds(_step_bounds(step,"time") for step in steps),
        zones=tuple(ZonePrescription(zone=zone,distance_m=_sum_bounds(_step_bounds(step,"distance") for step in rows),
            duration_s=_sum_bounds(_step_bounds(step,"time") for step in rows),step_count=len(rows))
            for zone,rows in groups.items()),
        quality_distance_m=_sum_bounds(quality),
        run_steps=sum(step.kind=="RUN" for step in steps),
        recovery_steps=sum(step.kind in {"RECOVERY","REST"} for step in steps),
    )


def validate_prescription_totals(workout: WorkoutSpecification, *, claimed_distance_km=None,
                                 claimed_duration_minutes=None, require_bounded_estimate=False) -> PrescriptionTotals:
    """Check independent numeric bounds. A timed estimate is never an exact distance."""
    totals = prescription_totals(workout)

    def check(value, bounds, tolerance, label):
        if value is None:
            return
        if value < bounds.known_target-tolerance:
            raise ValueError(label)
        if bounds.lower is not None and bounds.upper is not None:
            if not bounds.lower-tolerance <= value <= bounds.upper+tolerance:
                raise ValueError(label)
        elif require_bounded_estimate:
            raise ValueError(label)

    if require_bounded_estimate:
        for step in workout.expanded_steps():
            if step.kind == "REST" and (step.intensity_zone is not None or isinstance(step.end,DistanceEnd)):
                raise ValueError("REST_STEP_INVALID")
            if step.kind in {"WARMUP","RECOVERY","COOLDOWN"} and step.intensity_zone not in {None,"REC","E"}:
                raise ValueError("RECOVERY_ZONE_INVALID")
    check(None if claimed_distance_km is None else float(claimed_distance_km)*1000,totals.distance_m,5,"STRUCTURED_DISTANCE_MISMATCH")
    check(workout.estimated_distance_m,totals.distance_m,5,"STRUCTURED_DISTANCE_MISMATCH")
    check(None if claimed_duration_minutes is None else float(claimed_duration_minutes)*60,totals.duration_s,60,"STRUCTURED_DURATION_MISMATCH")
    check(workout.estimated_duration_s,totals.duration_s,1,"STRUCTURED_DURATION_MISMATCH")
    if claimed_distance_km is not None and workout.estimated_distance_m is not None:
        if abs(float(claimed_distance_km)*1000-workout.estimated_distance_m)>5:
            raise ValueError("STRUCTURED_DISTANCE_MISMATCH")
    return totals


def render_workout_steps(workout: WorkoutSpecification) -> list[str]:
    def step_text(step):
        kinds = {"WARMUP":"热身","RUN":"跑步","RECOVERY":"恢复慢跑","REST":"休息","COOLDOWN":"放松"}
        end = (f"{step.end.meters} 米" if isinstance(step.end,DistanceEnd) else
               f"{step.end.seconds} 秒" if isinstance(step.end,TimeEnd) else "手动结束")
        def pace(seconds):
            return f"{seconds//60}:{seconds%60:02d}"
        target = step.target
        target_text = (f"{pace(target.fastest_seconds_per_km)}–{pace(target.slowest_seconds_per_km)}/km"
            if isinstance(target,PaceTarget) else f"{target.min_bpm}–{target.max_bpm} bpm"
            if isinstance(target,HeartRateTarget) else "")
        return " ".join(filter(None,(kinds[step.kind],end,step.intensity_zone,target_text)))
    lines = [f"{item.iterations} 组 ×（{'；'.join(map(step_text,item.steps))}）" if isinstance(item,Repeat) else step_text(item)
             for item in workout.steps]
    if workout.description:
        lines.append(workout.description)
    return lines


def render_run_paces(workout: WorkoutSpecification) -> str:
    def pace(seconds):
        return f"{seconds//60}:{seconds%60:02d}"
    return "；".join(dict.fromkeys(
        f"{pace(step.target.fastest_seconds_per_km)}–{pace(step.target.slowest_seconds_per_km)}/km"
        for step in workout.expanded_steps() if step.kind == "RUN" and isinstance(step.target,PaceTarget)))[:255]
