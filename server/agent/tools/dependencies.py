from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.orm import Session
from planner_core.database.models import PaceProfile
from server.schemas.training_read import TrainingDataQualityRead

from server.services import (
    planned_workout_service,
    training_cycle_lifecycle_service,
    training_load_service,
    training_rule_loop_service,
    training_rule_service,
)
from server.services.runner_state_service import RunnerStateService
from server.services.runner_state_snapshot_service import RunnerStateSnapshotService
from server.services.weekly_review_stats_service import local_today


@dataclass(frozen=True)
class CoachAgentToolDependencies:
    """Per-request service container. It never owns or closes the injected Session."""

    db: Session
    runner_state_service: RunnerStateService
    snapshot_service: RunnerStateSnapshotService
    _quality_reads: dict[tuple[int, date, date], TrainingDataQualityRead] = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_session(cls, db: Session) -> "CoachAgentToolDependencies":
        runner_state = RunnerStateService(db)
        return cls(
            db=db,
            runner_state_service=runner_state,
            snapshot_service=RunnerStateSnapshotService(db, runner_state_service=runner_state),
        )

    def current_runner_state(self, user_id: int):
        return self.runner_state_service.get_current_for_user_id(user_id)

    def configured_pace_reference(self, user_id: int) -> dict | None:
        profile = self.db.scalar(select(PaceProfile).where(PaceProfile.user_id == user_id)
            .options(selectinload(PaceProfile.zones))
            .order_by(PaceProfile.updated_at.desc(), PaceProfile.id.desc()).limit(1))
        if profile is None:
            return None
        return {
            "source_ref": f"pace_profile:{profile.id}", "basis": "CONFIGURED_TARGETS_NOT_CURRENT_PHYSIOLOGY",
            "configured_at": profile.updated_at.isoformat(),
            "algorithm_version": profile.algorithm_version,
            "vdot": float(profile.vdot),
            "zones": [{"code": zone.zone_code.value, "lower_pace_s_per_km": zone.pace_min_seconds_per_km,
                       "upper_pace_s_per_km": zone.pace_max_seconds_per_km}
                      for zone in sorted(profile.zones, key=lambda item: item.sort_order)[:8]],
        }

    def runner_state_history(self, user_id: int, limit: int):
        return self.snapshot_service.list_snapshots(user_id=user_id, limit=limit, offset=0)

    def recent_training(
        self,
        user_id: int,
        days: int,
        limit: int,
        *,
        as_of_date: date | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ):
        return training_load_service.get_recent_training_read(
            self.db,
            user_id=user_id,
            days=days,
            limit=limit,
            as_of_date=as_of_date,
            start_date=start_date,
            end_date=end_date,
        )

    def training_data_quality(
        self,
        user_id: int,
        window_days: int,
        *,
        as_of_date: date | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ):
        end = end_date or as_of_date or local_today()
        start = start_date or end - timedelta(days=window_days - 1)
        key = (user_id, start, end)
        # Same owner, exact effective range and same request-local read Session.
        # RecentTraining and the explicit DataQuality tool often share this read.
        if key not in self._quality_reads:
            self._quality_reads[key] = training_load_service.get_training_data_quality_read(
                self.db, user_id=user_id, window_days=window_days,
                as_of_date=end, start_date=start, end_date=end,
            )
        return self._quality_reads[key].model_copy(deep=True)

    def today_workouts(self, user_id: int, *, target_date: date | None = None):
        today = target_date or local_today()
        cycle = training_cycle_lifecycle_service.get_active_cycle(self.db, user_id)
        workouts = (
            planned_workout_service.get_today_workouts(self.db, today, user_id)
            if cycle is not None
            else []
        )
        return today, cycle, workouts

    def current_cycle(self, user_id: int):
        return training_cycle_lifecycle_service.get_active_cycle_with_blocks(self.db, user_id)

    def current_cycle_lifecycle(self, user_id: int):
        return training_cycle_lifecycle_service.get_lifecycle_snapshot(self.db, user_id)

    def planned_workouts(self, user_id: int, *, start_date: date, end_date: date):
        return planned_workout_service.list_planned_workouts(
            self.db, user_id, start_date=start_date, end_date=end_date
        )

    def training_rules(self, scope: str, limit: int):
        return training_rule_service.list_rules(
            self.db,
            is_admin=False,
            scope=scope,
            enabled=True,
            limit=limit,
            offset=0,
        )

    def evaluate_today(self, user_id: int, target_date: date):
        return training_rule_loop_service.evaluate_today_readonly(
            self.db, user_id, target_date
        )
