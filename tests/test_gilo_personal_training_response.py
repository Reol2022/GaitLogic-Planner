"""Synthetic regressions for the Phase 5 observation and lifecycle policies."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from planner_core.config import Settings
from planner_core.enums import WorkoutMainTypeNormalized, WorkoutStatusNormalized
from server.agent.gateway import MockAgentLLMGateway
from server.domain.personal_training_response import evaluate_hypothesis
from server.schemas.coach_agent import CoachQueryRequest
from server.schemas.personal_training_response import ResponseObservation
from server.services.coach_agent_query_service import CoachAgentQueryService
from server.services.conversation_context_builder import ConversationContextBuilder
from server.services.personal_response_presentation import is_shadow_request, shadow_presentation
from server.services.personal_training_response import (
    long_run_samples, threshold_samples, load_samples, weekly_samples, race_split, type_samples,
)
from tests.test_gilo_coaching_intelligence_phase4 import quality_spec, race

TODAY = date(2026, 12, 20)
DAY = timedelta(days=1)


def observation(day, sign, identifier):
    return ResponseObservation(date=day, direction=sign, evidence_refs=[f"workout_log:{identifier}"],
                               values={"fatigue_change": 1 if sign == "SUPPORT" else 0})


def evaluate(rows, today=TODAY):
    return evaluate_hypothesis("long_run_recovery", rows, today=today, conditions={"phase":"base"}, limitations=["Synthetic"])


def test_single_repeated_contradicting_and_stale_observations():
    positives = [observation(TODAY-timedelta(days=n), "SUPPORT", i) for i,n in enumerate((56,49,42,35), 1)]
    assert evaluate(positives[:1], positives[0].date).status == "CANDIDATE"
    assert evaluate(positives[:3], positives[2].date).status == "CANDIDATE"
    assert evaluate(positives, positives[-1].date).status == "SUPPORTED"
    assert evaluate(positives).status == "STALE"
    mixed = positives+[observation(TODAY-timedelta(days=n), "CONTRADICT", i) for i,n in enumerate((28,21), 5)]
    assert evaluate(mixed).status == "UNCERTAIN"
    mixed.extend([observation(TODAY-timedelta(days=n), "CONTRADICT", i) for i,n in enumerate((14,7), 7)])
    result = evaluate(mixed)
    assert result.status == "INVALIDATED" and result.sample_count == 8
    assert result.summary_metrics["median_fatigue_change"] == .5
    assert len(result.supporting_evidence_refs) == len(result.contradicting_evidence_refs) == 4
    assert evaluate(mixed).evaluation_id == result.evaluation_id
    assert evaluate(mixed[:-1]).evaluation_id != result.evaluation_id


def log(i, day, distance=20, **kwargs):
    defaults = dict(id=i, activity_date=day, actual_distance_km=distance, actual_duration_seconds=3600,
        source_type="manual", status_normalized=WorkoutStatusNormalized.completed_normal, planned_workout_id=None,
        t1_effective_km=None,t2_effective_km=None,avg_heart_rate=None,
        field_sources_json={"workout_type":"manual","rpe":"manual"}, sport_type="running",workout_type="tempo",rpe=5)
    return SimpleNamespace(**{**defaults, **kwargs})


def checkin(i, day, fatigue):
    return SimpleNamespace(id=i,checkin_date=day,subjective_fatigue=fatigue,source="manual",
        sleep_duration_minutes=None,sleep_source=None,hrv_value=None,hrv_metric=None,hrv_source=None,stress_level=None)


def test_long_run_requires_actual_type_pairs_and_same_window():
    days = [TODAY-timedelta(days=n) for n in (28,21,14,7)]
    logs = [log(i, day) for i,day in enumerate(days,1)]
    daily=defaultdict(list,{row.activity_date:[row] for row in logs})
    recovery={d+offset:checkin(i,d+offset,2 if offset==-DAY else 3) for i,d in enumerate(days,1)
              for offset in (-DAY,DAY)}
    samples, conditions=long_run_samples(logs,daily,{i:"long_run" for i in range(1,5)},recovery,days[0]-DAY,TODAY)
    assert len(samples)==4 and conditions["anchor_distance_km"]==20
    assert all(row.conditions["hrv_before"] is None and row.conditions["sleep_after_minutes"] is None for row in samples)
    assert evaluate(samples).status=="SUPPORTED"
    # Competing session, changed source and current phase boundary remove three observations.
    daily[days[1]+DAY].append(log(99,days[1]+DAY))
    recovery[days[2]+DAY].subjective_fatigue=None
    selected,_=long_run_samples(logs,daily,{i:"long_run" for i in range(1,5)},recovery,days[0],TODAY)
    assert len(selected)==1 and evaluate(selected).status=="CANDIDATE"
    assert not long_run_samples(logs,daily,{},recovery,days[0]-DAY,TODAY)[0]


def test_threshold_uses_original_quality_distance_not_total_or_unknown_feedback():
    day=TODAY-7*DAY
    plan=SimpleNamespace(id=3,workout_date=day,updated_at=datetime.combine(day-DAY,datetime.min.time()),
                         plan_version=1,structured_workout=quality_spec())
    row=log(1, day, 8.8, planned_workout_id=3,t1_effective_km=0,t2_effective_km=5)
    samples,_=threshold_samples([row],{1:"tempo"},{3:plan})
    assert samples[0].values["completion_ratio"]==1 and samples[0].direction=="SUPPORT"
    row.t2_effective_km=3
    assert threshold_samples([row],{1:"tempo"},{3:plan})[0][0].direction=="CONTRADICT"
    row.t1_effective_km=None
    assert not threshold_samples([row],{1:"tempo"},{3:plan})[0]
    row.t1_effective_km=0
    plan.updated_at=datetime.combine(day,datetime.min.time())
    assert not threshold_samples([row],{1:"tempo"},{3:plan})[0]


def test_relative_load_uses_prior_session_rpe_and_nonoverlapping_recovery():
    start=TODAY-25*DAY
    training=[log(i,start+i*DAY,distance=8,actual_duration_seconds=3600) for i in range(1,8)]
    days=[start+10*DAY,start+11*DAY]
    training.extend([log(20,days[0],actual_duration_seconds=7200),log(21,days[1],actual_duration_seconds=7200)])
    by_day=defaultdict(list,{row.activity_date:[row] for row in training})
    rpes={row.id:5 for row in training}
    checkins={days[0]-DAY:checkin(1,days[0]-DAY,2),days[1]+DAY:checkin(2,days[1]+DAY,4)}
    samples=load_samples(training,by_day,rpes,checkins,start,TODAY)
    assert len(samples)==1 and samples[0].values["prior_observed_median_au"]==300
    assert samples[0].values["second_srpe_au"]==600 and "workout_log:1" in samples[0].evidence_refs
    rpes.pop(1)
    assert not load_samples(training,by_day,rpes,checkins,start,TODAY)


def test_weekly_changes_require_two_complete_log_weeks_and_actual_distance():
    start=date(2026,11,2)
    plans={}
    rows=[]
    for i,(day,distance,status) in enumerate([(start,10,"completed_normal"),(start+2*DAY,10,"completed_normal"),
        (start+7*DAY,24,"completed_normal"),(start+9*DAY,None,"missed")],1):
        plans[i]=SimpleNamespace(id=i,workout_date=day,main_type_normalized=WorkoutMainTypeNormalized.easy,
                                 updated_at=datetime.combine(day-DAY,datetime.min.time()))
        rows.append(log(i,day,distance,planned_workout_id=i,status_normalized=WorkoutStatusNormalized(status)))
    accepted=[row for row in rows if row.status_normalized==WorkoutStatusNormalized.completed_normal]
    samples=weekly_samples(rows,accepted,plans,start,TODAY)
    assert len(samples)==1 and samples[0].values["prior_week_km"]==20
    assert samples[0].values["current_week_km"]==24 and samples[0].values["current_completion_fraction"]==.5
    assert not weekly_samples(rows[:-1],accepted,plans,start,TODAY)


def test_race_halves_use_valid_laps_and_explicit_timer_basis():
    activity=race(1,7,10000,2500)
    activity.timer_time_seconds=2500
    laps=[SimpleNamespace(lap_index=0,distance_m=4000,timer_time_seconds=960,data_quality="valid"),
          SimpleNamespace(lap_index=1,distance_m=6000,timer_time_seconds=1540,data_quality="valid")]
    distance,sample=race_split(activity,laps)
    assert distance=="10000m" and sample.values["split_method"]=="INTERPOLATED_WITHIN_LAP"
    assert sample.direction=="SUPPORT"
    assert sample.values["first_half_timer_pace_s_per_km"]==pytest.approx(243.33,.001)
    assert sample.values["second_half_timer_pace_s_per_km"]==pytest.approx(256.67,.001)
    laps[1].data_quality="invalid"
    assert race_split(activity,laps) is None


def test_descriptive_rpe_grouping_never_promotes_to_supported():
    logs=[log(i,TODAY-(i+1)*DAY,distance=10,rpe=4+i%2) for i in range(1,8)]
    daily=defaultdict(list,{row.activity_date:[row] for row in logs})
    actual={row.id:"easy" if row.id%2==0 else "tempo" for row in logs}
    samples=type_samples(logs,actual,{row.id:row.rpe for row in logs},daily)
    hypothesis=evaluate_hypothesis("workout_type_feedback",samples,today=TODAY,conditions={},limitations=[])
    assert hypothesis.status=="CANDIDATE" and hypothesis.summary_metrics["by_training_type"]["easy"]["median_rpe"]==4
    assert hypothesis.summary_metrics["by_training_type"]["tempo"]["sessions"]==4


def test_shadow_request_does_not_route_mixed_or_other_people_as_observations():
    assert is_shadow_request("分析我的训练响应")
    assert is_shadow_request("我的训练响应怎么样？")
    assert not is_shadow_request("我今天胸痛，分析我的训练响应")
    assert not is_shadow_request("分析朋友的训练响应")
    assert not is_shadow_request("分析我的训练响应，今天训练怎么安排")
    gateway=MockAgentLLMGateway([])
    response=CoachAgentQueryService(None,settings=Settings(_env_file=None,RUNNER_MEMORY_ENABLED=False),gateway=gateway).query(
        user_id=321,payload=CoachQueryRequest(message="分析我的训练响应"))
    assert response.shadow_observation and response.provider_status=="NOT_CALLED" and gateway.call_count==0
    assert response.personal_response_shadow.decision_use_allowed is False
    assert response.coaching_decision is None and not response.presentation.actions


def test_shadow_historical_response_never_enters_model_context():
    rows=[SimpleNamespace(id=1,sequence_no=1,role="user",status="completed",content="分析我的训练响应"),
          SimpleNamespace(id=2,sequence_no=2,role="assistant",status="completed",content="旧的训练响应",
                          response_kind="SHADOW_OBSERVATION"),
          SimpleNamespace(id=3,sequence_no=3,role="user",status="completed",content="今天该跑什么")]
    for raw_first in (False,True):
        context=ConversationContextBuilder(raw_first=raw_first).build(rows)
        assert all("旧的训练响应" not in message.content for message in context.messages)
        assert all(row.id!=2 for row in context.omitted_messages)
