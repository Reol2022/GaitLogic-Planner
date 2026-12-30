"""Synthetic model output only. No credentials, network or business database."""
import json
from copy import deepcopy
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from server.services import ai_plan_service as service
from server.services.ai_plan_calendar import plan_calendar
from server.services.ai_plan_context_service import assess_feasibility
from server.services.ai_plan_constraints import validate_plan_constraints
from server.services.ai_plan_prompt import build_ai_plan_user_prompt, build_ai_plan_system_prompt
from server.common.exceptions import BadRequestError
from test_ai_plan_personalization import request, output


@pytest.mark.parametrize('days,weeks,last_days', [(94,14,3),(98,14,7),(1,1,1),(6,1,6),(8,2,1),(29,5,1)])
def test_calendar_covers_race_with_partial_final_week(days,weeks,last_days):
    start=date(2026,11,9); race=start+timedelta(days=days-1)
    calendar=plan_calendar(start,weeks,race)
    assert not calendar.error and calendar.end==race
    assert len(calendar.week_ranges)==weeks
    last=calendar.week_ranges[-1]
    assert (date.fromisoformat(last['end_date'])-date.fromisoformat(last['start_date'])).days+1==last_days


def test_full_weeks_without_race_and_stage_before_distant_race():
    start=date(2026,11,9)
    assert plan_calendar(start,8).end==start+timedelta(days=55)
    assert plan_calendar(start,8,start+timedelta(days=140)).end==start+timedelta(days=55)


def test_excess_weeks_and_race_before_start_have_actionable_blockers():
    start=date(2026,11,9);race=start+timedelta(days=93)
    assert '最多可安排 14' in plan_calendar(start,15,race).error
    assert plan_calendar(start,1,start-timedelta(days=1)).error
    issues=assess_feasibility(request(plan_weeks=15,target_race_date=race),{})
    assert any(i.code=='PLAN_WEEKS_EXCEED_RACE' and i.severity=='error' for i in issues)


def test_partial_week_is_accepted_but_post_race_workout_stays_blocked():
    data=output();data['end_date']='2026-11-14';data['target_race_date']='2026-11-14'
    payload=request(target_race_date='2026-11-14')
    validate_plan_constraints(data,payload)
    data['weeks'][0]['workouts'][1]['date']='2026-11-15'
    with pytest.raises(BadRequestError):validate_plan_constraints(data,payload)


def test_prompt_has_exact_calendar_and_required_output_fields():
    payload=request(plan_weeks=14,target_race_date=date(2026,11,9)+timedelta(days=93))
    prompt=build_ai_plan_user_prompt(payload,plan_context={'hard_constraints':{}})
    assert '2027-02-10' in prompt and 'week_date_ranges' in prompt
    system=build_ai_plan_system_prompt()
    assert '"target_distance"' in system and '"planned_duration_minutes"' in system
    assert '最后一周' in system


@pytest.mark.parametrize("structured_context", [False, True])
def test_plan_prompt_carries_the_race_name_and_explicit_pace_choice(structured_context):
    context = {"hard_constraints": {}} if structured_context else None
    payload = request(target_race_name="合成目标赛事", include_pace_guidance=False)
    prompt = build_ai_plan_user_prompt(payload, plan_context=context)
    contract = json.loads(next(line.split("：", 1)[1] for line in prompt.splitlines() if line.startswith("服务端输出契约：")))
    assert contract["target_race_name"] == "合成目标赛事"
    assert contract["include_pace_guidance"] is False


@pytest.mark.parametrize("provider_name", [None, "模型改写的赛事"])
def test_generated_race_name_is_the_submitted_name(provider_name):
    data = output()
    if provider_name is not None:
        data["target_race_name"] = provider_name
    validated = service.validate_generated_plan(json.dumps(data), request(target_race_name="合成目标赛事"))
    assert validated["target_race_name"] == "合成目标赛事"


def test_pace_off_timed_workout_can_have_unestimated_distance():
    data = output()
    data["prescription_version"] = "1.0"
    week = data["weeks"][0]
    week["planned_distance_km"] = None
    week["workouts"] = [{
        **week["workouts"][0],
        "planned_content": "轻松跑 30 分钟",
        "planned_distance_km": None,
        "planned_duration_minutes": 30,
        "target_pace_text": "",
        "structured_workout": {
            "name": "合成轻松跑",
            "steps": [{"kind": "RUN", "end": {"kind": "TIME", "seconds": 1800}, "intensity_zone": "E"}],
        },
    }]
    payload = request(include_pace_guidance=False, require_structured_prescription=True, daily_available_minutes={"周二": 30})
    checked = service.validate_generated_plan(json.dumps(data), payload)
    workout = checked["weeks"][0]["workouts"][0]
    assert workout["planned_distance_km"] is None and workout["target_pace_text"] == ""
    assert checked["prescription_validation"]["weeks"][0]["distance_kind"] == "UNKNOWN"
    row = week["workouts"][0]
    row["structured_workout"]["steps"][0]["end"]["seconds"] = 1860
    with pytest.raises(service.AIPlanOutputError, match="结构化分段时长"):
        service.validate_generated_plan(json.dumps(data), payload)
    row["planned_duration_minutes"] = 31
    with pytest.raises(service.AIPlanOutputError, match="超过每日可用训练时间"):
        service.validate_generated_plan(json.dumps(data), payload)


def test_pace_off_never_persists_a_structured_pace_target():
    data = output()
    row = data["weeks"][0]["workouts"][0]
    row["target_pace_text"] = ""
    row["structured_workout"] = {
        "name": "合成轻松跑",
        "steps": [{
            "kind": "RUN",
            "end": {"kind": "DISTANCE", "meters": round(row["planned_distance_km"] * 1000)},
            "target": {"kind": "PACE_RANGE", "fastest_seconds_per_km": 350, "slowest_seconds_per_km": 390},
            "intensity_zone": "E",
        }],
    }
    with pytest.raises(service.AIPlanOutputError, match="配速"):
        service.validate_generated_plan(json.dumps(data), request(include_pace_guidance=False))


@pytest.mark.parametrize("text", ["轻松跑，约 5:30/km", "轻松跑，配速 5:30"])
def test_pace_off_rejects_numeric_pace_in_prose(text):
    data = output()
    data["weeks"][0]["workouts"][0]["focus_note"] = text
    with pytest.raises(service.AIPlanOutputError, match="配速"):
        service.validate_generated_plan(json.dumps(data), request(include_pace_guidance=False))


def test_missing_request_metadata_is_filled_without_changing_workouts():
    data=output();original=deepcopy(data['weeks'])
    for field in ['target_distance','start_date','end_date','target_race_date','target_result']:data.pop(field)
    validated=service.validate_generated_plan(json.dumps(data),request())
    assert validated['target_distance']=='half_marathon' and validated['end_date']=='2026-11-15'
    assert validated['weeks']==original


def invoke(monkeypatch,values,payload=None):
    calls=[]
    def fake(*args):
        calls.append(args)
        return values[len(calls)-1]
    monkeypatch.setattr(service,'call_deepseek',fake)
    result=service.generate_validated_plan('system','synthetic prompt',payload or request(),SimpleNamespace())
    return calls,result


def response(data):
    return service.DeepSeekResult(content=json.dumps(data),input_tokens=100,output_tokens=200,total_tokens=300)


def test_schema_retry_once_and_usage_includes_both_calls(monkeypatch):
    malformed=output();malformed['weeks'][0]['workouts'][0].pop('focus_note')
    calls,(data,usage)=invoke(monkeypatch,[response(malformed),response(output())])
    assert len(calls)==2 and '结构校验' in calls[1][1]
    assert data['weeks']==output()['weeks'] and usage.total_tokens==600
    assert usage.input_tokens==200 and usage.output_tokens==400


def test_parse_retry_can_recover_without_persisting_bad_output(monkeypatch):
    calls,_=invoke(monkeypatch,[service.DeepSeekResult(content='{broken'),response(output())])
    assert len(calls)==2 and '{broken' not in calls[1][1]


def test_retry_is_bounded_and_reports_safe_failure(monkeypatch,caplog):
    count=[]
    def fake(*args):count.append(1);return service.DeepSeekResult(content='private-raw-invalid')
    monkeypatch.setattr(service,'call_deepseek',fake)
    with pytest.raises(service.AIPlanOutputError) as error:
        service.generate_validated_plan('s','u',request(),SimpleNamespace())
    assert len(count)==2 and error.value.category=='OUTPUT_PARSE_FAILED'
    assert 'private-raw-invalid' not in caplog.text+error.value.message
    assert '未扣除' in error.value.message


@pytest.mark.parametrize('violation',['rest','target','date','duration','high'])
def test_real_constraint_violations_do_not_trigger_format_retry(monkeypatch,violation):
    data=output();payload=request();calls=[]
    if violation=='rest':payload=request(fixed_rest_days=['周二'])
    elif violation=='target':data['target_result']='00:45:00'
    elif violation=='date':data['start_date']='2026-11-08'
    elif violation=='duration':payload=request(daily_available_minutes={'周二':30})
    else:
        data['weeks'][0]['workouts'][0]['main_type']='T1'
        data['weeks'][0]['workouts'][1].update(date='2026-11-11',main_type='I')
    def fake(*args):calls.append(1);return response(data)
    monkeypatch.setattr(service,'call_deepseek',fake)
    with pytest.raises(service.AIPlanOutputError) as error:
        service.generate_validated_plan('s','u',payload,SimpleNamespace())
    assert len(calls)==1 and error.value.category in {'CONSTRAINT_VIOLATION','SAFETY_BOUNDARY'}


def test_weekly_display_total_is_derived_without_model_retry_or_daily_edits(monkeypatch):
    data = output()
    workouts = deepcopy(data['weeks'][0]['workouts'])
    data['weeks'][0]['planned_distance_km'] = 999
    calls, (validated, usage) = invoke(monkeypatch, [response(data)])
    assert len(calls) == 1 and usage.total_tokens == 300
    assert validated['weeks'][0]['workouts'] == workouts
    assert validated['weeks'][0]['planned_distance_km'] == sum(w['planned_distance_km'] for w in workouts)
    validate_plan_constraints(validated, request())


@pytest.mark.parametrize('distance', [-1, True, float('inf'), float('nan'), None])
def test_weekly_total_derivation_never_hides_invalid_daily_distance(distance):
    data = output()
    data['weeks'][0]['planned_distance_km'] = 999
    data['weeks'][0]['workouts'][0]['planned_distance_km'] = distance
    with pytest.raises(service.AIPlanOutputError):
        service.validate_generated_plan(json.dumps(data), request())


def test_total_correction_does_not_bypass_a_rest_day_constraint(monkeypatch):
    data = output()
    data['weeks'][0]['planned_distance_km'] = 999
    monkeypatch.setattr(service, 'call_deepseek', lambda *args: response(data))
    with pytest.raises(service.AIPlanOutputError) as exc:
        service.generate_validated_plan('system', 'synthetic', request(fixed_rest_days=['周二']), SimpleNamespace())
    assert exc.value.category == 'CONSTRAINT_VIOLATION'


@pytest.mark.parametrize('result,category',[(service.DeepSeekResult(content='{}',finish_reason='length'),'OUTPUT_TRUNCATED'),(service.DeepSeekResult(content=''),'OUTPUT_EMPTY')])
def test_truncation_and_empty_outputs_have_specific_errors(monkeypatch,result,category):
    calls=[]
    def fake(*args):calls.append(1);return result
    monkeypatch.setattr(service,'call_deepseek',fake)
    with pytest.raises(service.AIPlanOutputError) as error:service.generate_validated_plan('s','u',request(),SimpleNamespace())
    assert len(calls)==2 and error.value.category==category


def test_generation_orchestration_saves_partial_week_and_charges_only_success(monkeypatch):
    data=output();data.update(end_date='2026-11-14',target_race_date='2026-11-14')
    payload=request(target_race_date='2026-11-14')
    job=SimpleNamespace(id=1,user_id=123)
    quota=SimpleNamespace(used_count=0,last_generated_at=None)
    db=SimpleNamespace(rollback=lambda:None,get=lambda *args:job,commit=lambda:None)
    runtime=SimpleNamespace(ai_model='synthetic',ai_base_url='https://example.invalid',ai_timeout_seconds=120,ai_plan_daily_limit=5,
                            ai_plan_cooldown_seconds=0,temperature=.2,top_p=.9)
    monkeypatch.setattr(service,'get_effective_ai_settings',lambda db:runtime)
    monkeypatch.setattr(service,'get_or_create_preference',lambda *args:None)
    monkeypatch.setattr(service,'preference_to_prompt_dict',lambda *args:{})
    monkeypatch.setattr(service,'build_plan_context',lambda *args:SimpleNamespace(feasibility=[],model_dump=lambda **kw:{}))
    monkeypatch.setattr(service,'return_cached_draft_if_same_prompt',lambda *args:None)
    monkeypatch.setattr(service,'check_ai_plan_quota',lambda *args:quota)
    monkeypatch.setattr(service,'save_job',lambda *args:job)
    monkeypatch.setattr(service,'call_deepseek',lambda *args:response(data))
    saved=[]
    monkeypatch.setattr(service,'save_draft',lambda db,job,value:saved.append(value) or value)
    result=service.generate_ai_plan(db,123,payload)
    assert result['end_date']=='2026-11-14' and len(saved)==1 and quota.used_count==1
    # A second invalid output cannot create a second applicable draft or charge.
    data['weeks'][0]['workouts'][1]['date']='2026-11-15'
    with pytest.raises(service.AIPlanOutputError):service.generate_ai_plan(db,123,payload)
    assert len(saved)==1 and quota.used_count==1


@pytest.mark.parametrize("weeks,effort,budgets", [(7, "high", [32768, 49152]), (8, "max", [49152, 65536])])
def test_plan_sdk_budget_and_truncated_retry(monkeypatch, weeks, effort, budgets):
    import openai
    from planner_core.config import Settings
    cfg = Settings(
        _env_file=None,
        COACH_AGENT_THINKING_MODE="enabled",
        AI_PLAN_GENERATION_THINKING_MODE="enabled",
        AI_PLAN_GENERATION_TIMEOUT_SECONDS=260,
    )
    monkeypatch.setattr(service, "get_settings", lambda: cfg)
    calls = []
    class SDK:
        def __init__(self, **opts):
            assert opts["timeout"] == 260 and opts["max_retries"] == 0
            self.chat = SimpleNamespace(completions=self)
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def create(self, **opts):
            calls.append(opts)
            msg = SimpleNamespace(content="{}" if len(calls)==2 else "", reasoning_content="private-marker")
            return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason="length" if len(calls)==1 else "stop")])
    monkeypatch.setattr(openai, "OpenAI", SDK)
    monkeypatch.setattr(service, "validate_generated_plan", lambda *args, **kwargs: {})
    runtime = SimpleNamespace(ai_api_key="fake", ai_base_url="https://example.invalid", ai_model="deepseek-v4-flash", ai_timeout_seconds=120)
    service.generate_validated_plan("s", "u", SimpleNamespace(plan_weeks=weeks), runtime)
    assert [c["max_tokens"] for c in calls] == budgets
    assert all(c["extra_body"]["thinking"]["type"]=="enabled" and c["reasoning_effort"]==effort for c in calls)
    assert all("temperature" not in c and "top_p" not in c for c in calls)
    assert "private-marker" not in str(calls)


def test_plan_timeout_and_truncation_share_retry_limit(monkeypatch):
    calls = []
    def fake(*args):
        calls.append(args)
        if len(calls)==1:
            raise TimeoutError()
        return service.DeepSeekResult(content="", finish_reason="length")
    monkeypatch.setattr(service, "call_deepseek", fake)
    with pytest.raises(service.AIPlanOutputError) as error:
        service.generate_validated_plan("s", "u", request(), SimpleNamespace())
    assert error.value.category=="OUTPUT_TRUNCATED" and len(calls)==2


def test_plan_generation_thinking_defaults_disabled_even_when_coach_enabled():
    from planner_core.config import Settings
    from server.model_tasks import generation_profile

    cfg = Settings(_env_file=None, COACH_AGENT_THINKING_MODE="enabled")
    profile = generation_profile(cfg, 8, 120)
    assert profile.thinking_enabled is False
    assert profile.reasoning_effort is None
    assert profile.request_timeout_seconds == 120
