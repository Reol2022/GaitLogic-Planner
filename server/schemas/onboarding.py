from typing import Literal

from pydantic import BaseModel

LifecycleStage = Literal[
    "not_initialized",
    "no_records_no_plan",
    "has_records_no_plan",
    "pending_draft",
    "active_cycle",
    "completed_cycle",
    "skipped",
]

RecommendedNextAction = Literal[
    "start_onboarding",
    "review_draft",
    "create_plan_from_records",
    "view_today_plan",
    "start_next_cycle",
    "explore_today",
]


class OnboardingStatusRead(BaseModel):
    # Backward-compatible legacy fields (retained for existing Web clients).
    should_show_welcome: bool
    has_training_cycle: bool
    has_accepted_ai_plan: bool
    has_excel_import: bool

    # Unified server-derived onboarding & training lifecycle state.
    lifecycle_stage: LifecycleStage = "not_initialized"
    has_training_records: bool = False
    recent_record_count_28d: int = 0
    recent_distance_km_28d: float | None = None
    has_pending_draft: bool = False
    pending_draft_id: int | None = None
    pending_draft_title: str | None = None
    has_active_cycle: bool = False
    active_cycle_id: int | None = None
    active_cycle_name: str | None = None
    has_completed_cycle: bool = False
    latest_completed_cycle_id: int | None = None
    latest_completed_cycle_name: str | None = None
    has_connected_device: bool = False
    onboarding_skipped: bool = False
    has_active_plan_job: bool = False
    active_plan_job_id: int | None = None
    recommended_next_action: RecommendedNextAction = "start_onboarding"
