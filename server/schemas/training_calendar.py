from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from planner_core.enums import WorkoutMainTypeNormalized, WorkoutStatusNormalized

TrainingCalendarDayState = Literal[
    "planned_completed",
    "planned_partial",
    "planned_missed",
    "planned_upcoming",
    "unplanned_activity",
    "confirmed_rest",
    "no_plan_no_record",
]


class TrainingCalendarSessionRead(BaseModel):
    planned_workout_id: int
    session_index: int
    planned_content: str
    planned_distance_km: Decimal | None = None
    target_pace_text: str | None = None


class TrainingCalendarDayRead(BaseModel):
    date: date
    weekday: str
    planned_workout_id: int | None = None
    planned_content: str | None = None
    planned_distance_km: Decimal | None = None
    main_type: WorkoutMainTypeNormalized | None = None
    status_normalized: WorkoutStatusNormalized
    actual_distance_km: Decimal | None = None
    avg_pace_seconds_per_km: int | None = None
    avg_heart_rate: int | None = None
    rpe: int | None = None
    review_note: str | None = None
    completion_rate: Decimal | None = None
    source_type: str | None = None
    subjective_status: str | None = None
    has_garmin_activity: bool = False
    day_state: TrainingCalendarDayState = "no_plan_no_record"
    has_plan: bool = False
    has_confirmed_rest: bool = False
    actual_activity_count: int = 0
    sessions: list[TrainingCalendarSessionRead] = Field(default_factory=list)


class TrainingCalendarSummaryRead(BaseModel):
    planned_distance_km: Decimal
    actual_distance_km: Decimal
    completion_rate: Decimal
    completed_days: int
    missed_days: int


class TrainingCalendarRead(BaseModel):
    month: str
    days: list[TrainingCalendarDayRead]
    summary: TrainingCalendarSummaryRead
