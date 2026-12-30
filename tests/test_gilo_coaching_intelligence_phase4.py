"""Phase 4 synthetic athlete, prescription, and authorization regressions."""
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from planner_core.adaptive_plan.schemas import PlanAdjustmentProposal, proposal_expired, PlanValue, ProposalCandidateChange, TargetPlanFact
from planner_core.config import Settings
from planner_core.enums import PlanAdjustmentAction
from server.agent.coach_task_classifier import CoachTaskClassifier
from server.agent.enums import AgentIntent, AgentRiskLevel
from server.agent.gateway import MockAgentLLMGateway
from server.agent.schemas import AgentContext
from server.domain.structured_workout import WorkoutSpecification, preview, prescription_totals, validate_prescription_totals
from server.domain.training_science_policy import training_principles
from server.schemas.coach_agent import CoachQueryRequest
from server.services.ai_plan_context_service import assess_feasibility
from server.services.ai_plan_constraints import validate_plan_constraints
from server.services.ai_plan_service import validate_generated_plan, AIPlanOutputError, prescription_validation
from server.services.coach_agent_query_service import CoachAgentQueryService
from server.services.coaching_decision import build_coaching_decision
from server.services.runner_ability_assessment import project_ability
from server.services.adaptive_plan_proposal_service import AdaptivePlanProposalService
from server.services.training_facts.plan_facts import build_plan_facts_from_items
from server.common.exceptions import BadRequestError
from tests.test_ai_plan_personalization import request, output

DAY=date(2026,12,19)


def step(kind,meters,zone,pace=(300,320)):
    return {"kind":kind,"end":{"kind":"DISTANCE","meters":meters},"intensity_zone":zone,
            "target":{"kind":"PACE_RANGE","fastest_seconds_per_km":pace[0],"slowest_seconds_per_km":pace[1]}}


def quality_spec():
    return {"name":"Synthetic threshold", "steps":[
        step("WARMUP",2000,"E"),
        {"kind":"REPEAT","iterations":2,"steps":[step("RUN",2000,"T2",(240,250)),step("RECOVERY",400,"REC",(340,360))]},
        step("RUN",1000,"T2",(240,250)),step("COOLDOWN",1000,"E"),
    ]}


def versioned_plan():
    data=output()
    data["prescription_version"]="1.0"
    week=data["weeks"][0]
    first,second=week["workouts"]
    first.update(main_type="T2",planned_distance_km=8.8,planned_duration_minutes=40,
                 structured_workout=quality_spec(),quality_distance_km=5)
    second.update(structured_workout={"name":"Synthetic easy","steps":[step("RUN",12000,"E",(295,305))]})
    week["planned_distance_km"]=20.8
    week["intensity_distance_km"]={"E":15,"REC":.8,"T2":5}
    return data


def race(identifier,days_ago,meters,seconds,kind="race",quality="valid"):
    return SimpleNamespace(id=identifier,provider="garmin",
        field_sources_json={"event_type_evidence":{"event_type":kind,"source":"GARMIN_EVENT_TYPE"}},
        activity_date=DAY-timedelta(days=days_ago),activity_type="running",source_deleted=False,
        ignored_at=None,data_quality=quality,distance_m=meters,elapsed_time_seconds=seconds)


def observed_plan_context():
    return {"runner_facts": {"runner_ability": project_ability([
        race(90, 14, 10000, 2200), race(91, 8, 10000, 2230),
    ], DAY)}}


def test_historic_peak_does_not_become_current_or_overwrite_pb():
    assessment=project_ability([race(1,300,10000,1800),race(2,20,10000,2200),
        race(3,40,5000,1100),race(4,1,10000,1600,"training"),race(5,2,10000,1400,quality="invalid")],DAY,
        configured={"source_ref":"pace_profile:10","vdot":61,"basis":"USER_CONFIGURED"})
    peak=assessment["peak_ability"]["best_stored_race_candidate"]
    assert peak["source_ref"]=="external_activity:1" and assessment["peak_ability"]["verified_pb"] is None
    assert assessment["current_ability"]["verified_current_vdot"] is None
    assert all(item["source_ref"] not in {"external_activity:1","external_activity:4","external_activity:5"}
               for item in assessment["current_ability"]["recent_observed_candidates"])
    low,high=assessment["estimated_ability"]["observed_candidate_range"]
    assert low<=high<peak["approx_vdot"]
    assert assessment["training_ability"]["configured_pace"]["vdot"]==61
    assert len(assessment["distance_specific_ability"])==2


def test_missing_or_single_observation_has_uncertainty_not_fake_range():
    assert project_ability([],DAY)["estimated_ability"]["observed_candidate_range"] is None
    single=project_ability([race(9,1,21097,5400)],DAY)
    assert single["estimated_ability"]["observed_candidate_range"] is None
    assert single["current_ability"]["recent_observed_candidates"][0]["nominal_distance_candidate"]=="half_marathon"
    assert CoachTaskClassifier.classify("我的当前VDOT是多少？")==AgentIntent.PERSONAL_TRAINING_ANALYSIS
    assert CoachTaskClassifier.classify("什么是VDOT？")==AgentIntent.GENERAL_TRAINING_QUESTION


def test_quality_five_km_and_recovery_count_are_calculated():
    spec=WorkoutSpecification.model_validate(quality_spec())
    summary=prescription_totals(spec)
    assert summary.distance_m.lower==8800
    assert summary.quality_distance_m.lower==5000
    assert summary.recovery_steps==2 and summary.run_steps==3
    assert {zone.zone:zone.distance_m.lower for zone in summary.zones}=={"E":3000,"T2":5000,"REC":800}
    valid=validate_generated_plan(versioned_plan(),request(),plan_context=observed_plan_context())
    metrics=valid["prescription_validation"]["weeks"][0]
    assert metrics["planned_quality_distance_km"]==5
    assert metrics["training_days"]==metrics["training_sessions"]==2
    assert metrics["zone_totals"]["REC"]["distance_km"]["lower"]==.8
    invalid=versioned_plan()
    invalid["weeks"][0]["workouts"][0]["quality_distance_km"]=8
    with pytest.raises(BadRequestError):
        validate_plan_constraints(invalid,request())


def test_claimed_weekly_90_actual_92_3_is_rejected_or_legacy_derived():
    data=output()
    data["weeks"][0]["workouts"][0]["planned_distance_km"]=40
    data["weeks"][0]["workouts"][1]["planned_distance_km"]=52.3
    data["weeks"][0]["planned_distance_km"]=90
    legacy=validate_generated_plan(deepcopy(data),request())
    assert legacy["weeks"][0]["planned_distance_km"]==92.3
    data["prescription_version"]="1.0"
    with pytest.raises(AIPlanOutputError,match="周跑量"):
        validate_generated_plan(data,request())


def test_timed_distance_is_range_and_no_pace_means_unknown():
    timed=WorkoutSpecification.model_validate({"name":"Synthetic time","steps":[
        {"kind":"RUN","end":{"kind":"TIME","seconds":1800},"intensity_zone":"E",
         "target":{"kind":"PACE_RANGE","fastest_seconds_per_km":300,"slowest_seconds_per_km":360}}]})
    bounds=prescription_totals(timed).distance_m
    assert (bounds.kind,bounds.lower,bounds.upper)==("ESTIMATED",5000,6000)
    assert preview(timed).exact_distance_target_m is None
    validate_prescription_totals(timed,claimed_distance_km=5.5,require_bounded_estimate=True)
    with pytest.raises(ValueError):
        validate_prescription_totals(timed,claimed_distance_km=8,require_bounded_estimate=True)
    unknown=WorkoutSpecification.model_validate({"name":"Synthetic hours","steps":[
        {"kind":"RUN","end":{"kind":"TIME","seconds":3600}}]})
    assert prescription_totals(unknown).distance_m.kind=="UNKNOWN"
    with pytest.raises(ValueError):
        validate_prescription_totals(unknown,claimed_distance_km=10,require_bounded_estimate=True)


def test_double_threshold_requires_two_sessions_not_two_repeats():
    data=versioned_plan();data["weeks"][0]["double_threshold_days"]=["2026-11-10"]
    with pytest.raises(BadRequestError,match="双阈值"):
        validate_plan_constraints(data,request(can_double_run=True))
    second=deepcopy(data["weeks"][0]["workouts"][0])
    data["weeks"][0]["workouts"].append(second)
    data["weeks"][0]["planned_distance_km"]=29.6
    data["weeks"][0]["intensity_distance_km"]={"E":18,"REC":1.6,"T2":10}
    validate_plan_constraints(data,request(can_double_run=True))
    assert prescription_validation(data)["weeks"][0]["training_days"]==2
    assert prescription_validation(data)["weeks"][0]["training_sessions"]==3


@pytest.mark.parametrize("level,preference,double,recovery",[
    ("beginner","双阈值",False,False),("intermediate","金字塔训练",False,False),
    ("advanced","丹尼尔斯、双阈值",True,False),("advanced","卡诺瓦马拉松专项",True,False),
    ("intermediate","极化",True,True),("advanced","双阈值",True,True),
])
def test_runner_philosophy_dimensions_and_limitations(level,preference,double,recovery):
    policy=training_principles(preference=preference,runner_level=level,allow_double=double,recovery_limited=recovery)
    assert set(policy["policy_categories"])=={"HARD_CONSTRAINT","SAFETY_POLICY","SOFT_CONSTRAINT","TRAINING_PREFERENCE","SCIENTIFIC_EVIDENCE","COACHING_JUDGMENT"}
    if "双阈值" in preference and (not double or recovery or level=="beginner"):
        assert any(row["method"]=="double_threshold" and row["status"]=="NOT_CURRENTLY_SUPPORTED" for row in policy["candidate_principles"])
    assert any("hours" in item and "kilometres" in item for item in policy["limitations"])


def test_serious_symptom_blocks_generation_and_agent_transport():
    issues=assess_feasibility(request(injury_notes="今天跑步时胸痛"),{})
    assert any(item.code=="SERIOUS_SYMPTOM_REVIEW_REQUIRED" and item.severity=="error" for item in issues)
    assert not any(item.code=="SERIOUS_SYMPTOM_REVIEW_REQUIRED" for item in assess_feasibility(request(injury_notes="无胸痛"),{}))
    gateway=MockAgentLLMGateway([])
    result=CoachAgentQueryService(None,settings=Settings(_env_file=None),gateway=gateway).query(
        user_id=140232,payload=CoachQueryRequest(message="我今天跑步时胸痛，今天该跑什么？"))
    assert result.provider_status=="NOT_CALLED" and result.risk_level==AgentRiskLevel.HIGH
    assert not result.tool_calls and gateway.call_count==0
    assert result.coaching_decision.status=="ADVISORY"
    from server.domain.training_science_policy import serious_symptom_report
    assert serious_symptom_report("我刚跑步时胸痛，如果休息一天可以吗？")
    assert not serious_symptom_report("假如跑步时胸痛，应该怎样处理？")
    assert not serious_symptom_report("没有胸痛，但今天有点疲劳。")


def test_coaching_decision_has_no_write_authority():
    context=AgentContext(user_id=1,request_id=uuid4(),intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS,
        current_time=datetime(2026,12,19,tzinfo=timezone.utc),timezone="UTC",
        runner_ability=project_ability([],DAY))
    answer=build_coaching_decision(context,answer="需要更多比赛依据。",summary=None,risk=AgentRiskLevel.UNKNOWN,
        warnings=[],limitations=[],references=[])
    assert answer.decision_type=="ABILITY_ASSESSMENT" and answer.status=="ADVISORY"
    assert answer.proposal_ref is None
    assert answer.assessment["runner_ability"]["current_ability"]["verified_current_vdot"] is None


def test_expiration_and_target_scope_declared_without_db_mutation():
    created=datetime.now(timezone.utc)-timedelta(days=8)
    proposal=PlanAdjustmentProposal(user_id=1,week_start=DAY,week_end=DAY,created_at=created,
        expires_at=created+timedelta(days=7))
    assert proposal_expired(proposal,datetime.now(timezone.utc))
    assert not proposal_expired(proposal,created)


def test_legacy_device_content_hash_keeps_original_serialization():
    import hashlib,json
    old='{"name":"Synthetic","description":null,"sport_type":"RUNNING","workout_version":1,"estimated_distance_m":null,"estimated_duration_s":null,"steps":[{"kind":"RUN","end":{"kind":"DISTANCE","meters":5000},"target":{"kind":"OPEN"}}]}'
    old_hash=hashlib.sha256(b"gaitlogic-workout-v1\0"+old.encode()).hexdigest()
    spec=WorkoutSpecification.model_validate_json(old)
    assert spec.model_dump_json()==old
    assert spec.content_hash()==old_hash


def test_science_query_is_task_specific_and_does_not_forward_private_message():
    from server.domain.training_science_policy import science_topic
    topic=science_topic("我自己私有的训练记录，想用挪威双阈值安排下周怎么办")
    assert "双阈值" in topic and "私有" not in topic
    assert science_topic("昨天跑了多少公里") is None


def test_time_distribution_and_session_counts_cannot_masquerade_as_distance_ratio():
    data=versioned_plan()
    data["weeks"][0]["training_sessions"]=3
    with pytest.raises(BadRequestError,match="训练天数或训练次数"):
        validate_plan_constraints(data,request())
    data["weeks"][0]["training_sessions"]=2
    data["weeks"][0]["intensity_time_seconds"]={"T2":1200}
    # The T2 pace range determines an estimated time, not an exact time.
    with pytest.raises(BadRequestError,match="时间口径"):
        validate_plan_constraints(data,request())
    del data["weeks"][0]["intensity_time_seconds"]
    data["weeks"][0]["workouts"][0]["high_intensity_distance_km"]=8
    with pytest.raises(BadRequestError,match="质量课距离"):
        validate_plan_constraints(data,request())


def test_new_client_requires_structured_plan_while_legacy_remains_compatible():
    with pytest.raises(AIPlanOutputError,match="结构化训练处方"):
        validate_generated_plan(output(),request(require_structured_prescription=True))
    checked=validate_generated_plan(versioned_plan(),request(require_structured_prescription=True),
                                    plan_context=observed_plan_context())
    assert checked["prescription_validation"]["status"]=="STRUCTURED_CHECKED"
    assert validate_generated_plan(output(),request())["prescription_validation"]["status"]=="PARTIAL_UNSTRUCTURED"
