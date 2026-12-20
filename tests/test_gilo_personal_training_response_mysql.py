"""Actual disposable MySQL, synthetic training and authorization only."""
import os
from datetime import date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from planner_core.config import Settings
from planner_core.database.models import (
    Base, CoachConversation, CoachMessage, DailyRecoveryCheckin, PlannedWorkout,
    TrainingBlock, TrainingCycle, UserAccount, WorkoutLog,
)
from planner_core.enums import TrainingCycleStatus, WorkoutStatusNormalized
from server.agent.gateway import MockAgentLLMGateway
from server.schemas.coach_agent import CoachQueryRequest
from server.services.coach_agent_query_service import CoachAgentQueryService
from server.services.personal_training_response import assess_personal_response, feedback_links
from server.services.runner_memory import context_memory, set_enabled, suppress_training_response, erase
from server.services.adaptive_plan_approval_service import AdaptivePlanApprovalService
from server.services.runner_ability_assessment import assess_runner_ability
from tests.test_adaptive_plan_hitl import create_target, persist_proposal

pytestmark=pytest.mark.mysql_integration
TODAY=date(2026,12,20)
DAY=timedelta(days=1)


@pytest.fixture(scope="module")
def engine():
    raw=os.getenv("GAITLOGIC_GILO_PHASE5_MYSQL_URL")
    if not raw:
        pytest.skip("Explicit disposable Phase 5 MySQL URL required")
    url=make_url(raw)
    assert url.get_backend_name()=="mysql" and url.host=="127.0.0.1" and url.port==33309
    assert url.database=="gaitlogic_test_gilo_phase5"
    db_engine=create_engine(url)
    Base.metadata.create_all(db_engine)
    try:
        yield db_engine
    finally:
        db_engine.dispose()


def synthetic_runner(db, mark, days, fatigue_after):
    user=UserAccount(username="phase5-"+mark,password_hash="synthetic")
    db.add(user);db.flush()
    cycle=TrainingCycle(user_id=user.id,name="Synthetic base",goal="Synthetic formal goal",
        start_date=TODAY-100*DAY,end_date=TODAY+30*DAY,status=TrainingCycleStatus.active,active_user_id=user.id)
    db.add(cycle);db.flush()
    block=TrainingBlock(user_id=user.id,cycle_id=cycle.id,block_name="Synthetic phase",sort_order=1,
        start_date=TODAY-90*DAY,end_date=TODAY+30*DAY,phase_name="BASE")
    db.add(block);db.flush()
    logs=[]
    for number,ago in enumerate(days,1):
        day=TODAY-ago*DAY
        row=WorkoutLog(user_id=user.id,cycle_id=cycle.id,activity_date=day,activity_fingerprint=uuid4().hex,
            status_normalized=WorkoutStatusNormalized.completed_normal,sport_type="running",workout_type="long_run",
            actual_distance_km=20,actual_duration_seconds=7200,source_type="manual",
            field_sources_json={"workout_type":"manual","rpe":"manual"},rpe=5)
        db.add(row);db.flush();logs.append(row.id)
        db.add_all([DailyRecoveryCheckin(user_id=user.id,checkin_date=day-DAY,subjective_fatigue=2),
                    DailyRecoveryCheckin(user_id=user.id,checkin_date=day+DAY,subjective_fatigue=fatigue_after)])
    db.commit()
    set_enabled(db,user.id,True)
    return user.id,cycle.id,block.id,logs


def test_shadow_owner_scope_correction_phase_change_and_real_query(engine):
    with Session(engine,expire_on_commit=False) as db:
        a,cycle,block,logs=synthetic_runner(db,uuid4().hex,[28,21,14,7],3)
        b,_,_,other_logs=synthetic_runner(db,uuid4().hex,[28,21,14,7],1)
        report=assess_personal_response(db,a,TODAY)
        other=assess_personal_response(db,b,TODAY)
        first=next(row for row in report.hypotheses if row.hypothesis_type=="long_run_recovery")
        opposite=next(row for row in other.hypotheses if row.hypothesis_type=="long_run_recovery")
        assert first.status=="SUPPORTED" and first.sample_count==4
        assert set(first.supporting_evidence_refs).isdisjoint({f"workout_log:{id}" for id in other_logs})
        assert opposite.status=="UNCERTAIN" and len(opposite.contradicting_evidence_refs)==12
        assert all(row.conditions["hrv_before"] is None for row in first.observations)
        assert report.mode=="SHADOW" and not report.decision_use_allowed
        assert assess_personal_response(db,a,TODAY,expected_cycle_id=cycle+10000).status=="INSUFFICIENT_DATA"
        # Real service entry point, no provider invocation at all.
        gateway=MockAgentLLMGateway([])
        coach=CoachAgentQueryService(db,settings=Settings(_env_file=None,RUNNER_MEMORY_ENABLED=True),
                                     gateway=gateway,clock=lambda:datetime(2026,12,20,10))
        response=coach.query(user_id=a,payload=CoachQueryRequest(message="分析我的训练响应"))
        assert response.provider_status=="NOT_CALLED" and gateway.call_count==0
        assert response.personal_response_shadow and not response.presentation.actions
        assert any(block.type=="evidence_card" for block in response.presentation.blocks)
        # Persist a synthetic explicit shadow snapshot through the existing message contract;
        # new reads independently recompute status and preserve previous comparison.
        conv=CoachConversation(user_id=a,default_owner_id=a,title="Synthetic")
        db.add(conv);db.flush()
        db.add(CoachMessage(conversation_id=conv.id,role="assistant",status="completed",content=response.answer,
            sequence_no=1,response_kind="SHADOW_OBSERVATION",
            response_metadata_json=response.model_dump(mode="json",exclude={"answer","knowledge_references"})))
        db.commit()
        # Source correction, no copied hypothesis survives as present-day fact.
        amended=db.scalar(select(DailyRecoveryCheckin).where(DailyRecoveryCheckin.user_id==a,
            DailyRecoveryCheckin.checkin_date==TODAY-6*DAY))
        amended.subjective_fatigue=1
        db.commit()
        changed=next(row for row in assess_personal_response(db,a,TODAY).hypotheses if row.hypothesis_type=="long_run_recovery")
        assert changed.previous_evaluation_id==first.evaluation_id and changed.evaluation_id!=first.evaluation_id
        assert changed.contradicting_evidence_refs
        memory=suppress_training_response(db,a,"long_run_recovery")
        assert suppress_training_response(db,a,"long_run_recovery").id==memory.id
        assert "long_run_recovery" in assess_personal_response(db,a,TODAY).suppressed_types
        assert all(row.hypothesis_type!="long_run_recovery" for row in assess_personal_response(db,a,TODAY).hypotheses)
        assert "long_run_recovery" not in assess_personal_response(db,b,TODAY).suppressed_types
        assert context_memory(db,a,TODAY,("RESPONSE_SUPPRESSION",))==[]
        erase(db,a,memory.id)
        # New explicit phase cannot combine older observations by calendar recency alone.
        old=db.get(TrainingBlock,block)
        old.end_date=TODAY-10*DAY
        db.add(TrainingBlock(user_id=a,cycle_id=cycle,block_name="Synthetic new phase",sort_order=2,
            phase_name="RACE_SPECIFIC",start_date=TODAY-9*DAY,end_date=TODAY+30*DAY))
        db.commit()
        phase=assess_personal_response(db,a,TODAY)
        assert phase.phase_name=="RACE_SPECIFIC"
        selected=next(row for row in phase.hypotheses if row.hypothesis_type=="long_run_recovery")
        assert selected.sample_count==1 and selected.status=="UNCERTAIN"
        assert db.get(TrainingCycle,cycle).goal=="Synthetic formal goal"
        assert assess_runner_ability(db,a,TODAY)["current_ability"]["verified_current_vdot"] is None
        set_enabled(db,a,False)
        assert assess_personal_response(db,a,TODAY).status=="DISABLED"


def test_existing_approval_receipt_is_required_and_version_change_blocks_association(engine):
    with Session(engine,expire_on_commit=False) as db:
        user,cycle,plan=create_target(db,uuid4().hex[:8])
        day=datetime.utcnow().date()+DAY
        plan.workout_date=day
        db.commit()
        draft=persist_proposal(db,user,cycle,plan)
        assert not feedback_links(db,user.id,day)
        assert plan.planned_distance_km==10
        AdaptivePlanApprovalService().approve(db,user_id=user.id,proposal_id=draft.id)
        db.refresh(plan)
        assert plan.planned_distance_km==8 and plan.plan_version==2
        assert draft.applied_at is not None
        waiting=feedback_links(db,user.id,day)[0]
        assert waiting.status=="AWAITING_OBSERVATION" and waiting.actual_distance_km is None
        draft.applied_at=None  # historical approved receipt before correction of missing approval timestamp
        db.commit()
        assert feedback_links(db,user.id,day)[0].status=="AWAITING_OBSERVATION"
        row=WorkoutLog(user_id=user.id,cycle_id=cycle.id,planned_workout_id=plan.id,activity_date=day,
            status_normalized=WorkoutStatusNormalized.completed_normal,actual_distance_km=7.5,
            actual_duration_seconds=2700,source_type="manual",sport_type="running",
            field_sources_json={"rpe":"manual"},rpe=4)
        recovery=DailyRecoveryCheckin(user_id=user.id,checkin_date=day+DAY,subjective_fatigue=2)
        db.add_all([row,recovery]);db.commit()
        observed=feedback_links(db,user.id,day+DAY)[0]
        assert observed.status=="OBSERVED" and observed.actual_distance_km==7.5
        assert observed.distance_difference_km==-.5 and observed.fatigue_next_day==2
        assert observed.proposal_ref==f"training_adjustment_draft:{draft.id}"
        assert observed.actual_record_ref==f"workout_log:{row.id}" and observed.original_evidence_refs
        plan.plan_version+=1
        db.commit()
        changed=feedback_links(db,user.id,day+DAY)[0]
        assert changed.status=="VERSION_CHANGED" and changed.actual_record_ref is None

def test_real_main_conversation_persists_shadow_without_feeding_it_to_followup(engine):
    from server.schemas.coach_conversation import CoachConversationMessageCreate
    from server.services.coach_conversation_service import CoachConversationService
    from server.services.coach_agent_usage_service import CoachAgentRateLimiter
    from server.services.conversation_context_builder import ConversationContextBuilder
    from server.schemas.coach_agent import CoachQueryResponse
    from server.agent.enums import AgentIntent, AgentRiskLevel

    with Session(engine,expire_on_commit=False) as db:
        owner,_,_,_=synthetic_runner(db,uuid4().hex,[21,14,7],3)
        settings=Settings(_env_file=None,RUNNER_MEMORY_ENABLED=True)
        gateway=MockAgentLLMGateway([])
        seen=[]
        class RecordingCoach:
            def __init__(self, session, *, tracer):
                self.service=CoachAgentQueryService(session,settings=settings,gateway=gateway,tracer=tracer,
                    clock=lambda:datetime(2026,12,20,10),
                    rate_limiter=CoachAgentRateLimiter(daily_limit=10,cooldown_seconds=0))
            def query(self, *,user_id,payload,progress_callback=None):
                if payload.message=="分析我的训练响应":
                    return self.service.query(user_id=user_id,payload=payload,progress_callback=progress_callback)
                seen.extend(item.content for item in payload.conversation_context)
                return CoachQueryResponse(request_id=uuid4(),trace_id=uuid4(),status="SUCCEEDED",
                    intent=AgentIntent.CASUAL_CONVERSATION,risk_level=AgentRiskLevel.UNKNOWN,
                    answer="Synthetic ordinary response",provider_status="NOT_CALLED",generated_at=datetime.now())
        service=CoachConversationService(db,coach_service_factory=RecordingCoach,
            context_builder=ConversationContextBuilder(raw_first=True))
        main=service.get_or_create_default(user_id=owner)
        request=CoachConversationMessageCreate(client_turn_id=uuid4().hex,message="分析我的训练响应")
        result=service.send_message(user_id=owner,conversation_id=main.id,payload=request)
        assert result.status=="completed" and result.response.shadow_observation
        stored=db.scalar(select(CoachMessage).where(CoachMessage.public_id==result.message_id))
        assert stored.response_kind=="SHADOW_OBSERVATION" and stored.response_metadata_json["personal_response_shadow"]
        replay=service.send_message(user_id=owner,conversation_id=main.id,payload=request)
        assert replay.message_id==result.message_id and replay.response.presentation.blocks
        service.send_message(user_id=owner,conversation_id=main.id,
            payload=CoachConversationMessageCreate(client_turn_id=uuid4().hex,message="你好"))
        assert result.content not in seen and gateway.call_count==0

def test_actual_response_api_uses_authenticated_owner_and_explicit_suppression(engine, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from types import SimpleNamespace
    from server.api.deps import get_current_user, get_db
    from server.api.routes import runner_memory as route
    with Session(engine,expire_on_commit=False) as db:
        one,_,_,_ = synthetic_runner(db,uuid4().hex,[21,14,7],3)
        other,_,_,_ = synthetic_runner(db,uuid4().hex,[21,14,7],1)
    def db_dependency():
        with Session(engine) as db:
            yield db
    owner=one
    app=FastAPI()
    app.include_router(route.router)
    app.dependency_overrides[get_db]=db_dependency
    app.dependency_overrides[get_current_user]=lambda: SimpleNamespace(id=owner)
    monkeypatch.setattr(route,"get_settings",lambda:SimpleNamespace(runner_memory_enabled=True))
    monkeypatch.setattr(route,"local_today",lambda:TODAY)
    with TestClient(app) as client:
        url="/runner-memory/responses"
        result=client.get(url,params={"user_id":other})
        assert result.status_code==200 and result.headers["cache-control"]=="no-store"
        hypothesis=next(row for row in result.json()["hypotheses"] if row["hypothesis_type"]=="long_run_recovery")
        assert hypothesis["supporting_evidence_refs"] and not hypothesis["contradicting_evidence_refs"]
        assert client.post(url+"/invalid/suppress").status_code==422
        assert client.post(url+"/long_run_recovery/suppress").status_code==200
        assert "long_run_recovery" in client.get(url).json()["suppressed_types"]
        owner=other
        assert client.get(url).json()["suppressed_types"]==[]
        with Session(engine) as db:
            set_enabled(db,other,False)
        assert client.get(url).json()["status"]=="DISABLED"
        assert client.post(url+"/long_run_recovery/suppress").status_code==409
