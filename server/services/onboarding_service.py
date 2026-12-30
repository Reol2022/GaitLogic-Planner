from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from planner_core.database.models import (
    AIPlanCoachPreference,
    AIPlanDraft,
    AIPlanJob,
    DailyRecoveryCheckin,
    ExcelImportJob,
    ExternalAccountConnection,
    ExternalActivity,
    PaceProfile,
    TrainingCycle,
    UsageEvent,
    WorkoutLog,
)
from planner_core.enums import (
    AIPlanDraftStatus,
    AIPlanJobStatus,
    ExcelImportStatus,
    UsageEventName,
    WorkoutStatusNormalized,
)
from server.schemas.onboarding import (
    LifecycleStage,
    OnboardingStatusRead,
    RecommendedNextAction,
)
from server.services import training_cycle_lifecycle_service
from server.services.weekly_review_stats_service import COMPLETED_STATUSES, local_today

ACTIVE_JOB_WINDOW_MINUTES = 15
RECENT_WINDOW_DAYS = 28


def _recent_training_summary(db: Session, user_id: int, as_of_date) -> tuple[bool, int, float | None]:
    window_start = as_of_date - timedelta(days=RECENT_WINDOW_DAYS - 1)
    has_completed_log = (
        db.scalar(
            select(WorkoutLog.id)
            .where(
                WorkoutLog.user_id == user_id,
                WorkoutLog.status_normalized.in_(COMPLETED_STATUSES),
            )
            .limit(1)
        )
        is not None
    )
    has_external_activity = False
    if not has_completed_log:
        has_external_activity = (
            db.scalar(
                select(ExternalActivity.id)
                .where(ExternalActivity.user_id == user_id)
                .limit(1)
            )
            is not None
        )
    has_training_records = has_completed_log or has_external_activity

    recent_logs = list(
        db.execute(
            select(WorkoutLog.actual_distance_km)
            .where(
                WorkoutLog.user_id == user_id,
                WorkoutLog.status_normalized.in_(COMPLETED_STATUSES),
                WorkoutLog.activity_date.is_not(None),
                WorkoutLog.activity_date >= window_start,
                WorkoutLog.activity_date <= as_of_date,
            )
        ).all()
    )
    recent_count = len(recent_logs)
    if recent_count == 0:
        return has_training_records, 0, None

    distances = [row[0] for row in recent_logs if row[0] is not None]
    if not distances:
        return has_training_records, recent_count, None
    total_km = round(float(sum(distances)), 2)
    return has_training_records, recent_count, total_km


def _is_onboarding_skipped(db: Session, user_id: int) -> bool:
    latest_event = db.scalar(
        select(UsageEvent.event_name)
        .where(
            UsageEvent.user_id == user_id,
            UsageEvent.event_name.in_(
                [
                    UsageEventName.onboarding_skipped,
                    UsageEventName.onboarding_reopened,
                    UsageEventName.onboarding_completed,
                ]
            ),
        )
        .order_by(UsageEvent.occurred_at.desc(), UsageEvent.id.desc())
        .limit(1)
    )
    return latest_event == UsageEventName.onboarding_skipped


def _has_initialization_marker(db: Session, user_id: int, *, has_connected_device: bool) -> bool:
    if has_connected_device:
        return True
    checks = (
        select(PaceProfile.id).where(PaceProfile.user_id == user_id).limit(1),
        select(AIPlanCoachPreference.id).where(AIPlanCoachPreference.user_id == user_id).limit(1),
        select(DailyRecoveryCheckin.id).where(DailyRecoveryCheckin.user_id == user_id).limit(1),
        select(UsageEvent.id)
        .where(
            UsageEvent.user_id == user_id,
            UsageEvent.event_name.in_(
                [
                    UsageEventName.onboarding_viewed,
                    UsageEventName.onboarding_reopened,
                    UsageEventName.onboarding_completed,
                ]
            ),
        )
        .limit(1),
    )
    return any(db.scalar(stmt) is not None for stmt in checks)


def get_onboarding_status(db: Session, user_id: int) -> OnboardingStatusRead:
    as_of = local_today()
    has_training_cycle = (
        db.scalar(select(TrainingCycle.id).where(TrainingCycle.user_id == user_id).limit(1))
        is not None
    )
    has_accepted_ai_plan = (
        db.scalar(
            select(AIPlanDraft.id)
            .where(
                AIPlanDraft.user_id == user_id,
                AIPlanDraft.status == AIPlanDraftStatus.accepted,
            )
            .limit(1)
        )
        is not None
    )
    has_excel_import = (
        db.scalar(
            select(ExcelImportJob.id)
            .where(
                ExcelImportJob.user_id == user_id,
                ExcelImportJob.status.in_(
                    [ExcelImportStatus.success, ExcelImportStatus.partial_success]
                ),
            )
            .limit(1)
        )
        is not None
    )

    lifecycle = training_cycle_lifecycle_service.get_lifecycle_snapshot(
        db, user_id, as_of_date=as_of
    )
    active_cycle = lifecycle.active_cycle
    completed_cycle = lifecycle.latest_completed_cycle

    pending_draft = db.scalar(
        select(AIPlanDraft)
        .where(
            AIPlanDraft.user_id == user_id,
            AIPlanDraft.status == AIPlanDraftStatus.draft,
        )
        .order_by(AIPlanDraft.created_at.desc(), AIPlanDraft.id.desc())
        .limit(1)
    )

    active_job_cutoff = func.timestampadd(text("MINUTE"), -ACTIVE_JOB_WINDOW_MINUTES, func.now())
    active_job_id = db.scalar(
        select(AIPlanJob.id)
        .where(
            AIPlanJob.user_id == user_id,
            AIPlanJob.status.in_([AIPlanJobStatus.pending, AIPlanJobStatus.running]),
            AIPlanJob.input_json["usage_type"].as_string().is_(None),
            AIPlanJob.created_at >= active_job_cutoff,
        )
        .order_by(AIPlanJob.created_at.desc(), AIPlanJob.id.desc())
        .limit(1)
    )

    has_connected_device = (
        db.scalar(
            select(ExternalAccountConnection.id)
            .where(
                ExternalAccountConnection.user_id == user_id,
                ExternalAccountConnection.status == "connected",
            )
            .limit(1)
        )
        is not None
    )

    has_training_records, recent_count_28d, recent_distance_28d = _recent_training_summary(
        db, user_id, as_of
    )
    onboarding_skipped = _is_onboarding_skipped(db, user_id)
    has_legacy_plan = has_training_cycle or has_accepted_ai_plan or has_excel_import

    lifecycle_stage: LifecycleStage
    recommended_next_action: RecommendedNextAction
    should_show_welcome: bool

    if active_cycle is not None:
        lifecycle_stage = "active_cycle"
        recommended_next_action = "view_today_plan"
        should_show_welcome = False
    elif pending_draft is not None:
        lifecycle_stage = "pending_draft"
        recommended_next_action = "review_draft"
        should_show_welcome = False
    elif completed_cycle is not None:
        lifecycle_stage = "completed_cycle"
        recommended_next_action = "start_next_cycle"
        should_show_welcome = False
    elif has_legacy_plan:
        lifecycle_stage = "has_records_no_plan" if has_training_records else "no_records_no_plan"
        recommended_next_action = "create_plan_from_records" if has_training_records else "explore_today"
        should_show_welcome = False
    elif onboarding_skipped:
        lifecycle_stage = "skipped"
        recommended_next_action = "create_plan_from_records" if has_training_records else "explore_today"
        should_show_welcome = False
    elif has_training_records:
        lifecycle_stage = "has_records_no_plan"
        recommended_next_action = "create_plan_from_records"
        should_show_welcome = False
    else:
        initialized = _has_initialization_marker(
            db, user_id, has_connected_device=has_connected_device
        )
        lifecycle_stage = "no_records_no_plan" if initialized else "not_initialized"
        recommended_next_action = "start_onboarding"
        should_show_welcome = True

    return OnboardingStatusRead(
        should_show_welcome=should_show_welcome,
        has_training_cycle=has_training_cycle,
        has_accepted_ai_plan=has_accepted_ai_plan,
        has_excel_import=has_excel_import,
        lifecycle_stage=lifecycle_stage,
        has_training_records=has_training_records,
        recent_record_count_28d=recent_count_28d,
        recent_distance_km_28d=recent_distance_28d,
        has_pending_draft=pending_draft is not None,
        pending_draft_id=pending_draft.id if pending_draft else None,
        pending_draft_title=pending_draft.title if pending_draft else None,
        has_active_cycle=active_cycle is not None,
        active_cycle_id=active_cycle.id if active_cycle else None,
        active_cycle_name=active_cycle.name if active_cycle else None,
        has_completed_cycle=completed_cycle is not None,
        latest_completed_cycle_id=completed_cycle.id if completed_cycle else None,
        latest_completed_cycle_name=completed_cycle.name if completed_cycle else None,
        has_connected_device=has_connected_device,
        onboarding_skipped=onboarding_skipped,
        has_active_plan_job=active_job_id is not None,
        active_plan_job_id=active_job_id,
        recommended_next_action=recommended_next_action,
    )


def _record_onboarding_event(db: Session, user_id: int, event_name: UsageEventName) -> None:
    db.add(
        UsageEvent(
            user_id=user_id,
            event_name=event_name,
            page_path="/onboarding",
            occurred_at=datetime.utcnow(),
        )
    )
    db.commit()


def skip_onboarding(db: Session, user_id: int) -> OnboardingStatusRead:
    _record_onboarding_event(db, user_id, UsageEventName.onboarding_skipped)
    return get_onboarding_status(db, user_id)


def reopen_onboarding(db: Session, user_id: int) -> OnboardingStatusRead:
    _record_onboarding_event(db, user_id, UsageEventName.onboarding_reopened)
    return get_onboarding_status(db, user_id)
