"""Opt-in disposable MySQL integration; no external data or provider."""
import json
import os
from datetime import date,datetime,timedelta,time,timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, func
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from planner_core.database.models import Base,UserAccount,ExternalAccountConnection,ExternalActivity,PlannedWorkout
from server.services.runner_ability_assessment import assess_runner_ability
from server.services.weekly_review_stats_service import local_today
from server.services import ai_plan_service
from server.services.adaptive_plan_approval_service import AdaptivePlanApprovalService
from server.common.exceptions import BadRequestError,NotFoundError
from server.domain.structured_workout import WorkoutSpecification,prescription_totals
from tests.test_gilo_coaching_intelligence_phase4 import versioned_plan,request
from tests.test_adaptive_plan_hitl import create_target,persist_proposal

pytestmark=pytest.mark.mysql_integration


@pytest.fixture(scope="module")
def factory():
    raw=os.getenv("GAITLOGIC_GILO_PHASE4_MYSQL_URL")
    if not raw:
        pytest.skip("Explicit disposable Phase 4 MySQL URL required")
    url=make_url(raw)
    assert url.host=="127.0.0.1" and url.get_backend_name()=="mysql"
    assert (url.database or "").startswith("gaitlogic_test_gilo_phase4")
    engine=create_engine(url)
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


def test_owner_scoped_race_candidates_and_confirmed_structured_apply(factory,monkeypatch):
    with Session(factory,expire_on_commit=False) as db:
        users=[UserAccount(username="phase4-"+uuid4().hex,password_hash="synthetic",status="active") for _ in range(2)]
        db.add_all(users);db.flush()
        day=local_today()
        for user,seconds in zip(users,(2200,1900),strict=True):
            connection=ExternalAccountConnection(user_id=user.id,provider="garmin")
            db.add(connection);db.flush()
            db.add(ExternalActivity(user_id=user.id,connection_id=connection.id,external_activity_id=uuid4().hex,
                connector_version="synthetic",activity_type="running",activity_date=day-timedelta(days=10),
                start_time_local=datetime.combine(day-timedelta(days=10),time(8)),distance_m=10000,
                elapsed_time_seconds=seconds,data_quality="valid",
                field_sources_json={"event_type_evidence":{"event_type":"race","source":"GARMIN_EVENT_TYPE"}}))
        db.commit()
        one=assess_runner_ability(db,users[0].id,day)
        two=assess_runner_ability(db,users[1].id,day)
        assert one["current_ability"]["recent_observed_candidates"][0]["recorded_elapsed_seconds"]==2200
        assert two["current_ability"]["recent_observed_candidates"][0]["recorded_elapsed_seconds"]==1900
        assert one["peak_ability"]["verified_pb"] is None and two["current_ability"]["verified_current_vdot"] is None
        runtime=SimpleNamespace(ai_model="synthetic",ai_base_url="https://example.invalid",
            ai_plan_daily_limit=8,ai_plan_cooldown_seconds=0,temperature=.2,top_p=.9)
        monkeypatch.setattr(ai_plan_service,"get_effective_ai_settings",lambda db:runtime)
        monkeypatch.setattr(ai_plan_service,"call_deepseek",lambda *args:ai_plan_service.DeepSeekResult(
            content=json.dumps(versioned_plan(),ensure_ascii=False),input_tokens=100,output_tokens=200,total_tokens=300))
        draft=ai_plan_service.generate_ai_plan(db,users[0].id,request(require_structured_prescription=True))
        rows,summary=ai_plan_service.draft_prescriptions(draft)
        assert summary["status"]=="STRUCTURED_CHECKED" and rows[0].prescription_totals.quality_distance_m.lower==5000
        assert db.scalar(select(func.count(PlannedWorkout.id)).where(PlannedWorkout.user_id==users[0].id))==0
        with pytest.raises(NotFoundError):
            ai_plan_service.apply_draft_to_training_plan(db,draft.id,users[1].id,activate=False,confirm_high=True)
        cycle=ai_plan_service.apply_draft_to_training_plan(db,draft.id,users[0].id,activate=False,confirm_high=True)
        actual=list(db.scalars(select(PlannedWorkout).where(PlannedWorkout.cycle_id==cycle.id).order_by(PlannedWorkout.sort_order)))
        assert len(actual)==2 and actual[0].workout_schema_version==1
        spec=WorkoutSpecification.model_validate(actual[0].structured_workout)
        assert prescription_totals(spec).quality_distance_m.lower==5000
        assert actual[0].planned_distance_km==rows[0].planned_distance_km
        with pytest.raises(BadRequestError):
            ai_plan_service.apply_draft_to_training_plan(db,draft.id,users[0].id,activate=False,confirm_high=True)


def test_expired_adaptive_proposal_cannot_modify_formal_plan(factory):
    with Session(factory,expire_on_commit=False) as db:
        user,cycle,workout=create_target(db,uuid4().hex[:8])
        record=persist_proposal(db,user,cycle,workout)
        now=datetime.now(timezone.utc)
        record.adjustment_json={**record.adjustment_json,"created_at":(now-timedelta(days=8)).isoformat(),
                                "expires_at":(now-timedelta(days=1)).isoformat()}
        db.commit()
        assert workout.planned_distance_km==10
        with pytest.raises(BadRequestError):
            AdaptivePlanApprovalService().approve(db,user_id=user.id,proposal_id=record.id)
        db.refresh(workout);db.refresh(record)
        assert workout.planned_distance_km==10 and workout.plan_version==1
        assert record.status=="invalidated"
