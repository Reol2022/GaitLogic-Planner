"""Four-arm replay using synthetic facts, real Coach tools and an optional live provider."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timedelta
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from planner_core.config import Settings
from planner_core.enums import WorkoutMainTypeNormalized
from server.agent import prompts, required_facts_policy
from server.agent.coach_task_classifier import CoachTaskClassifier
from server.agent.coaching_task_policy import response_decision_contract, task_response_instructions
from server.agent.orchestrator import GaitLogicCoachAgent
from server.agent.providers import openai_compatible as provider
from server.agent.schemas import AgentConversationMessage, AgentLimits, AgentRequest
from server.agent.tools.factory import build_coach_agent_tool_registry
from server.agent.training_context_builder import AgentTrainingContextBuilder
from server.agent.validator import AgentResponseValidator
from server.domain import decision_context
from server.schemas.runner_state import RecoveryFacts
from server.schemas.training_read import RecentTrainingRead, RecentTrainingSessionRead
from tests.agent_tool_fakes import FakeDependencies

BASELINE = "b9c1338"
NOW = datetime(2026, 12, 21, 20, tzinfo=ZoneInfo("Asia/Shanghai"))
USER = 990001
QUESTIONS = ("分析一下上周训练", "下周日比赛，27号合成半马，接下来几天怎么训练")
# Frozen previous answer, identical across arms; no real runner metrics.
PRIOR_ANSWER = "上周已按统计窗口完成七次训练，周六原为休息日但有较长训练，周日也有训练。实际类型未确认。今天的恢复数值不能反推上周状态。"


class Dependencies(FakeDependencies):
    db = None

    def __init__(self):
        super().__init__()
        today = NOW.date()
        self.snapshot = self.snapshot.model_copy(update={
            "identity": self.snapshot.identity.model_copy(update={"calculation_window_end": today, "generated_at": NOW}),
            "recovery": RecoveryFacts(as_of_date=today, freshness="PARTIAL", source="GARMIN",
                                      sleep_duration_minutes=420, resting_heart_rate_bpm=48,
                                      hrv_value=55, missing_fields=["body_battery_end", "sleep_score", "subjective_fatigue"]),
        })
        self.quality = self.quality.model_copy(update={"as_of_date": today, "valid_workout_count": 7,
            "coverage": {"distance": 1, "duration": 1, "rpe": .3, "heart_rate": 1},
            "missing_fields": ["rpe"], "source_mix": {"MANUAL": 7}})
        self.cycle = SimpleNamespace(id=9901, name="合成周期", start_date=today-timedelta(days=40),
            actual_start_date=today-timedelta(days=40), end_date=today+timedelta(days=6), actual_end_date=None,
            goal="合成半马", target_race_name="合成半马", target_race_date=today+timedelta(days=6),
            target_result=None, blocks=[])
        sessions = [(10, "recovery"), (9, "tempo"), (6, "easy"), (10, "easy"), (8, "easy"), (18, "rest"), (10, "long_run")]
        self.rows = [
            RecentTrainingSessionRead(record_ref=f"workout_log:{990010+i}", date=today-timedelta(days=7-i),
                training_type="unknown", planned_training_type=kind, actual_training_type=None,
                planned_or_unplanned="planned" if kind != "rest" else "unplanned", completion_status="completed_normal",
                source="MANUAL", distance_km=km, duration_seconds=km*300, average_pace_seconds_per_km=300,
                average_heart_rate=140+i, rpe=2 if i in (2,4) else None)
            for i,(km,kind) in enumerate(sessions)]
        self.rows += [row.model_copy(update={"record_ref": f"workout_log:{991000+i}",
            "date": today-timedelta(days=8+i), "distance_km": 8.0, "duration_seconds": 2400})
            for i,row in enumerate((self.rows*3)[:20])]
        metrics = {}
        for days in (7,28):
            rows = [row for row in self.rows if today-timedelta(days=days-1)<=row.date<=today]
            metrics.update({f"distance_{days}d_km": sum(row.distance_km for row in rows),
                f"duration_{days}d_minutes": sum(row.duration_seconds for row in rows)/60,
                f"sessions_{days}d":len(rows),f"completed_sessions_{days}d":len(rows),
                f"planned_sessions_{days}d":sum(row.planned_training_type!="rest" for row in rows),
                f"completion_rate_{days}d":1.0})
        self.snapshot = self.snapshot.model_copy(update={
            "recent_training": self.snapshot.recent_training.model_copy(update=metrics)})
        plan = [("recovery", 6, "极轻松恢复跑"), ("tempo", 12, "2×2km 可控节奏"),
                ("easy", 14, "轻松跑"), ("easy", 8, "轻松跑"), ("easy_with_speed", 6, "轻松跑加短加速"),
                ("rest", None, "休息"), ("mixed", 21.1, "半马比赛")]
        self.plans = [SimpleNamespace(workout_date=today+timedelta(days=i),
            main_type_normalized=WorkoutMainTypeNormalized(kind), planned_content=title,
            planned_distance_km=km, workout_log=None, target_pace_text=None, focus_note=None)
            for i,(kind,km,title) in enumerate(plan)]
        self.today = (today, self.cycle, self.plans[:1])

    def recent_training(self, owner, days, limit, *, as_of_date=None, start_date=None, end_date=None):
        assert owner == USER
        end = end_date or as_of_date or NOW.date()
        start = start_date or end-timedelta(days=days-1)
        rows = sorted((r for r in self.rows if start<=r.date<=end), key=lambda r:r.date, reverse=True)
        return RecentTrainingRead(as_of_date=end, start_date=start, end_date=end, window_days=(end-start).days+1,
            items=rows[:limit], total_sessions=len(rows), total_distance_km=sum(r.distance_km for r in rows),
            completed_key_sessions=0, classified_sessions=0, unclassified_sessions=len(rows),
            classification_coverage=0, key_session_count_status="UNKNOWN", rest_days=1,
            planned_sessions_due=sum(r.planned_training_type!="rest" for r in rows),
            completed_planned_sessions=sum(r.planned_training_type!="rest" for r in rows),
            unplanned_sessions=sum(r.planned_training_type=="rest" for r in rows),
            completion_rate=1.0)

    def planned_workouts(self, owner, *, start_date, end_date):
        assert owner == USER
        return [p for p in self.plans if start_date<=p.workout_date<=end_date]


class MeteredGateway(provider.OpenAICompatibleAgentGateway):
    def __init__(self, settings, live, arm):
        super().__init__(settings)
        self.arm = arm
        self.decision_contract = None
        self.live = live
        self.calls = []

    def generate(self, **kwargs):
        self.decision_contract = (response_decision_contract(kwargs["context"], kwargs["user_message"])
                                  if self.arm == "D" else None)
        if self.decision_contract:
            self.decision_contract["judgment"] = self.decision_contract["judgment"].replace(
                " For an existing quality workout decide to keep, shorten, replace, or rest, based on the available evidence.", "")
        return super().generate(**kwargs)

    def _request(self, **kwargs):
        messages = deepcopy(kwargs["messages"])
        if self.decision_contract is not None:
            row = next(item for item in messages if item["role"] == "user")
            envelope = json.loads(row["content"])
            envelope["coaching_task_contract"] = self.decision_contract
            dated = any(item.get("occurred_at") for item in envelope.get("context", {}).get("conversation_context", []))
            row["content"] = json.dumps(envelope, ensure_ascii=False, sort_keys=not dated, separators=(",",":"))
        kwargs["messages"] = messages
        entry = {"model": kwargs["profile"].model,
                 "system_sha256": sha256(messages[0]["content"].encode()).hexdigest(),
                 "system_chars": len(messages[0]["content"]),
                 "input": [json.loads(m["content"]) for m in messages if m["role"]=="user"],
                 "offered_tools": [t.get("function", {}).get("name") for t in kwargs["tools"]]}
        self.calls.append(entry)
        start = perf_counter()
        try:
            if not self.live:
                raise RuntimeError("Offline rehearsal, no provider request")
            result = super()._request(**kwargs)
            usage = getattr(result, "usage", None)
            choice = result.choices[0]
            entry.update(status="RECEIVED", finish_reason=choice.finish_reason,
                         raw_answer=choice.message.content, prompt_tokens=getattr(usage,"prompt_tokens",None),
                         completion_tokens=getattr(usage,"completion_tokens",None),
                         reasoning_tokens=getattr(getattr(usage,"completion_tokens_details",None),"reasoning_tokens",None),
                         total_tokens=getattr(usage,"total_tokens",None))
            return result
        except Exception as exc:
            entry.update(status="ERROR", error_type=type(exc).__name__, http_status=getattr(exc,"status_code",None))
            raise
        finally:
            entry.update(ms=round((perf_counter()-start)*1000,2), budget=self.last_budget)


class MeteredValidator(AgentResponseValidator):
    def __init__(self, limits):
        super().__init__(limits)
        self.results = []

    def validate_model_output(self, *args, **kwargs):
        start=perf_counter()
        result=super().validate_model_output(*args,**kwargs)
        self.results.append({"valid":result.valid,"reasons":list(result.reason_codes),
                             "ms":round((perf_counter()-start)*1000,2)})
        return result


def comparison_instructions(intent, message, analysis_task=None):
    result = task_response_instructions(intent, message, analysis_task)
    return (result
        .replace("A rolling seven-day range is 最近7天, never 上周. ", "")
        .replace("Aim for 350–550 Chinese characters, excluding mandatory warnings. A downgrade for fatigue or poor sleep means rest or easy running without added fast segments. Do not derive race pace from average easy-run pace; use a verified ability reference or state that race pace is uncertain. ",
                 "Aim for 300–450 Chinese characters, excluding mandatory warnings. ")
        .replace(" For an existing quality workout decide to keep, shorten, replace, or rest, based on the available evidence.", ""))


def baseline_race_parser():
    module = ModuleType("baseline_date_parser")
    sys.modules[module.__name__]=module
    source=subprocess.check_output(["git","show",f"{BASELINE}:server/agent/training_date_range.py"],cwd=ROOT)
    exec(compile(source,"baseline_date_parser","exec"),module.__dict__)
    return module.parse_race_context


def run(arm, gateway):
    with ExitStack() as stack:
        if arm in ("A","B","C","D"):
            stack.enter_context(patch.object(provider,"selected_response_decision_contract",return_value=None))
            stack.enter_context(patch.object(prompts,"task_response_instructions",side_effect=comparison_instructions))
        if arm == "A":
            stack.enter_context(patch.object(prompts,"task_response_instructions",return_value=""))
            stack.enter_context(patch.object(prompts,"_BASE",prompts._BASE.replace("1.14.0","1.13.0")))
        if arm in ("A","B"):
            old=baseline_race_parser()
            stack.enter_context(patch("server.agent.coach_task_classifier.is_race_scheduling_request",return_value=False))
            stack.enter_context(patch.object(required_facts_policy,"parse_race_context",old))
            stack.enter_context(patch.object(required_facts_policy,"imminent_race_schedule",return_value=False))
            stack.enter_context(patch("server.agent.training_date_range.parse_race_context",old))
        if arm in ("A","B"):
            stack.enter_context(patch.object(provider,"project_coaching_context",side_effect=lambda context,payload:payload))
        if arm in ("A","B","C"):
            stack.enter_context(patch("server.agent.validator.period_classification_errors",return_value=[]))
        for index,question in enumerate(QUESTIONS):
            history = [] if index == 0 else [
                AgentConversationMessage(role="user",content=QUESTIONS[0],occurred_at=NOW),
                AgentConversationMessage(role="assistant",content=PRIOR_ANSWER,occurred_at=NOW)]
            prior=decision_context.resolve_decision(QUESTIONS[0],NOW,"synthetic-previous",None) if index else None
            state=decision_context.resolve_decision(question,NOW,"synthetic-current",prior)
            intent=CoachTaskClassifier.classify(question,history)
            request=AgentRequest.for_authenticated_user(user_id=USER,message=question,intent=intent,
                conversation_context=history,stored_history=True,decision_context=state)
            limits=AgentLimits(max_model_calls=3)
            deps=Dependencies()
            registry=build_coach_agent_tool_registry(deps,limits=limits)
            validator=MeteredValidator(limits)
            agent=GaitLogicCoachAgent(gateway=gateway,registry=registry,limits=limits,validator=validator,
                context_builder=AgentTrainingContextBuilder(registry=registry,limits=limits,clock=lambda:NOW))
            gateway.calls=[]
            start=perf_counter()
            result=agent.run(request)
            context=agent.last_context
            yield {"arm":arm,"live":gateway.live,"turn":index+1,"question":question,"intent":intent.value,
                "outcome":result.status.value,"answer":result.answer,"summary":result.summary,
                "warnings":[x.model_dump(mode="json") for x in result.warnings],
                "limitations":[x.model_dump(mode="json") for x in result.limitations],
                "analysis_task":context.analysis_task if context else None,
                "decision_constraints":state.pending_constraints if state else None,
                "tool_receipts":[{"tool":x.tool_name,"status":x.status.value} for x in result.tool_calls],
                "provider_calls":gateway.calls,"validation":validator.results,
                "elapsed_ms":round((perf_counter()-start)*1000,2)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--arm",choices="ABCDE",required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--tokens",type=int,default=8192)
    parser.add_argument("--provider-env",type=Path)
    args=parser.parse_args()
    key=""
    if args.live:
        from dotenv import dotenv_values
        if args.provider_env is None or not args.provider_env.is_file():
            parser.error("Live evaluation requires an explicit provider configuration file")
        config=dotenv_values(args.provider_env)
        key=config.get("COACH_AGENT_API_KEY") or ""
        host=urlsplit(config.get("COACH_AGENT_BASE_URL") or "").hostname
        if not key or host!="api.deepseek.com" or config.get("COACH_AGENT_MODEL")!="deepseek-v4-flash":
            parser.error("Configured DeepSeek Flash provider is unavailable")
    settings=Settings(_env_file=None,COACH_AGENT_ENABLED=True,COACH_AGENT_API_KEY=key or "synthetic",
        COACH_AGENT_BASE_URL="https://api.deepseek.com/v1",COACH_AGENT_MODEL="deepseek-v4-flash",
        COACH_AGENT_THINKING_MODE="enabled",GILO_THINKING_MODE="enabled",
        COACH_AGENT_RESPONSE_FORMAT_MODE="json_object",COACH_AGENT_MAX_RETRIES=0,
        COACH_AGENT_MAX_OUTPUT_TOKENS=args.tokens,COACH_ANALYSIS_MAX_OUTPUT_TOKENS=args.tokens,PLAN_DESIGN_MAX_OUTPUT_TOKENS=args.tokens,WEEKLY_REVIEW_MAX_OUTPUT_TOKENS=args.tokens,
        COACH_AGENT_READ_TIMEOUT_SECONDS=90,COACH_AGENT_TOTAL_TIMEOUT_SECONDS=120)
    logging.disable(logging.WARNING)
    gateway=MeteredGateway(settings,args.live,args.arm)
    try:
        with args.out.open("x",encoding="utf-8") as out:
            for row in run(args.arm,gateway):
                out.write(json.dumps(row,ensure_ascii=False,default=str)+"\n")
                out.flush()
                print(json.dumps({"arm":args.arm,"turn":row["turn"],"status":row["outcome"],
                                  "calls":len(row["provider_calls"]),"ms":row["elapsed_ms"]}))
    finally:
        gateway.close()


if __name__=="__main__":
    main()
