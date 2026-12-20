"""Bounded, conversation-scoped decision state. No plan or memory writes."""
from __future__ import annotations

from datetime import date, datetime, timedelta
import re
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

TaskKind = Literal["ACTIVITY", "DAY_PLAN", "PLAN_DISCUSSION", "RACE", "PERIOD"]
_REF = re.compile(r"^(?:workout_log|external_activity):[1-9][0-9]{0,17}$")
_SEGMENT = re.compile(r"(?:第([1-9]\d?|[一二三四五六七八九十])组|上一组|这一组)")
_RECALL_ACTIVITY = re.compile(r"继续(?:分析|复盘|评价)|上一堂课|上一次训练|这次训练|刚才那(?:次|堂)")
_NEXT_DAY = re.compile(r"^(?:那|那么)?明天(?:呢|怎么办|怎么练|怎么跑|怎么安排)?[？?。！!]*$")
_CHANGE = re.compile(r"(?:改成|改为|调整为)\s*([1-9]\d?|[一二两三四五六七八九十])\s*(?:个|组|×|x|\*)\s*([1-9]\d?(?:\.\d+)?|[一二两三四五六七八九十])\s*(?:k(?:m)?|公里|千米)", re.I)
_RACE_CORRECTION = re.compile(r"不是(?:半马|全马|马拉松)[，,\s]*是(全马|半马|马拉松)")
_CANCEL = re.compile(r"^(?:刚才|之前|上一条)?(?:那(?:个|项)|这(?:个|项))?(?:建议|方案|讨论)?(?:先)?取消(?:吧|了)?[。！!？?]*$")
_FOREIGN_OR_HYPOTHETICAL = re.compile(r"假设|假如|虚构|举例|角色扮演|朋友|队友|另一位跑者|某位跑者|引用|my friend|hypothetical", re.I)
_NUMBERS = dict(zip("一二三四五六七八九十",range(1,11))) | {"两":2}


class DecisionContext(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    schema_version: Literal["1.0"] = "1.0"
    decision_id: str = Field(default_factory=lambda: str(uuid4()), max_length=64)
    task_type: TaskKind
    source_turn_id: str = Field(max_length=64)
    last_turn_id: str | None = Field(default=None,max_length=64)
    revision: int = Field(default=1, ge=1)
    subject_refs: list[str] = Field(default_factory=list, max_length=3)
    range_start: date | None = None
    range_end: date | None = None
    user_intent: Literal["analyze", "recommend", "discuss", "cancel", "clarify"] = "discuss"
    # An explicit user's constraint is not a confirmed formal training plan.
    confirmed_constraints: dict[str, str] = Field(default_factory=dict, max_length=8)
    pending_constraints: dict[str, str] = Field(default_factory=dict, max_length=8)
    constraint_sources: dict[str,str] = Field(default_factory=dict,max_length=8)
    evidence_refs: list[str] = Field(default_factory=list, max_length=8)
    current_proposal_ref: str | None = Field(default=None, max_length=64)
    plan_version: int | None = Field(default=None, ge=1)
    unresolved_questions: list[str] = Field(default_factory=list, max_length=3)
    status: Literal["ACTIVE", "CANCELLED", "NEEDS_CLARIFICATION"] = "ACTIVE"
    updated_at: datetime
    expires_at: datetime

    @model_validator(mode="after")
    def validate_bounds(self):
        if any(not _REF.fullmatch(ref) for ref in self.subject_refs) or len(set(self.subject_refs)) != len(self.subject_refs):
            raise ValueError("invalid activity reference")
        if (self.range_start is None) != (self.range_end is None) or (self.range_start and self.range_end < self.range_start):
            raise ValueError("invalid date scope")
        if self.updated_at.tzinfo is None or self.expires_at.tzinfo is None or self.expires_at <= self.updated_at:
            raise ValueError("invalid decision lifetime")
        for values in (self.confirmed_constraints,self.pending_constraints):
            if any(key not in {"repetitions","rep_distance_km","segment_ordinal","race_distance","recent_effort_date","upcoming_session_date","race_date","keep_other_arrangements"} or not isinstance(value,str) or len(value)>32 for key,value in values.items()):
                raise ValueError("invalid constraint")
            for key,value in values.items():
                if key in {"repetitions","segment_ordinal"} and (not value.isdecimal() or not 1<=int(value)<=100):
                    raise ValueError("invalid repetition count")
                if key=="rep_distance_km" and (not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?",value) or not 0<float(value)<=50):
                    raise ValueError("invalid repetition distance")
                if key=="race_distance" and value not in {"HM","FM"}:
                    raise ValueError("invalid race distance")
                if key.endswith("_date"):
                    date.fromisoformat(value)
                if key=="keep_other_arrangements" and value!="true":
                    raise ValueError("invalid keep flag")
        return self


def read_decision(value, now: datetime) -> DecisionContext | None:
    try:
        state = DecisionContext.model_validate(value) if value else None
        if state and state.updated_at <= now < state.expires_at:
            return state
    except (ValidationError, TypeError):
        pass
    return None


def _number(value):
    return _NUMBERS.get(value, value)


def _update(state, now, turn, **changes):
    return DecisionContext.model_validate({**state.model_dump(), "last_turn_id":turn,
        "revision":state.revision+1,"updated_at":now,"expires_at":now+timedelta(days=7),**changes})


def resolve_decision(message: str, now: datetime, turn: str, prior: DecisionContext | None,
                     explicit_task=None, proposal_ref=None) -> DecisionContext | None:
    """Resolve only bounded references; unrelated turns do not inherit stale tasks."""
    if _FOREIGN_OR_HYPOTHETICAL.search(message):
        return None
    from server.agent.coach_analysis_task import is_daily_recommendation_request, resolve_analysis_task
    from server.agent.training_date_range import parse_race_context
    task = explicit_task or resolve_analysis_task(message, now)
    text = message.strip()
    prior_active = prior if prior and prior.status == "ACTIVE" else None
    segment = _SEGMENT.search(text)
    if segment or _RECALL_ACTIVITY.search(text):
        if task and task.refs:
            # A newly named record is still resolved by the owner-scoped tool.
            return DecisionContext(task_type="ACTIVITY",source_turn_id=turn,user_intent="analyze",
                pending_constraints={"segment_ordinal":str(_number(segment[1]))} if segment and segment[1] else {},
                updated_at=now,expires_at=now+timedelta(days=7))
        if not prior_active or prior_active.task_type != "ACTIVITY" or len(prior_active.subject_refs) != 1:
            return DecisionContext(task_type="ACTIVITY",source_turn_id=turn,user_intent="clarify",
                unresolved_questions=["请确认你指的是哪次训练或哪条活动记录。"],status="NEEDS_CLARIFICATION",
                updated_at=now,expires_at=now+timedelta(days=7))
        constraints=dict(prior_active.pending_constraints)
        if segment and segment[1]:
            constraints["segment_ordinal"]=str(_number(segment[1]))
        return _update(prior_active,now,turn,user_intent="analyze",pending_constraints=constraints)
    daily=is_daily_recommendation_request(text) or bool(re.search(r"(?:今天|今日).{0,16}(?:该跑|该练|该训练|怎么练|怎么跑)",text))
    brief=bool(re.fullmatch(r"(?:所以呢|直接说|不要废话|说重点|那今天呢)[。！!？?]*",text))
    supplemental=bool(re.search(r"(?:昨天|昨日|前一天|刚刚).{0,18}(?:强度|间歇|阈值|长距离)|(?:本|这)?周[一二三四五六日天].{0,20}(?:长距离|递增|间歇|阈值)|比赛取消|不参赛|不比了",text))
    if daily or ((brief or supplemental) and prior_active and prior_active.task_type=="DAY_PLAN"):
        same_topic=prior_active and prior_active.task_type in {"DAY_PLAN","RACE"}
        pending=dict(prior_active.pending_constraints) if same_topic else {}
        sources=dict(prior_active.constraint_sources) if same_topic else {}
        effort=re.search(r"(?:昨天|昨日|前一天|刚刚).{0,18}(?:强度|间歇|阈值|长距离)",text)
        if effort:
            if re.search(r"没|未|取消|不跑|不做",effort.group()):
                pending.pop("recent_effort_date",None);sources.pop("recent_effort_date",None)
            else:
                pending["recent_effort_date"]=str(now.date()-(timedelta(days=1) if effort.group().startswith(("昨天","昨日","前一天")) else timedelta()))
                sources["recent_effort_date"]=turn
        upcoming=re.search(r"(?:本|这)?周([一二三四五六日天]).{0,20}(?:长距离|递增|间歇|阈值)",text)
        if upcoming:
            if re.search(r"取消|不跑|不做",upcoming.group()+text[upcoming.end():upcoming.end()+4]):
                pending.pop("upcoming_session_date",None);sources.pop("upcoming_session_date",None)
            else:
                offset="一二三四五六日".index(upcoming[1].replace("天","日"))-now.weekday()
                target=now.date()+timedelta(days=offset)
                if target>=now.date():
                    pending["upcoming_session_date"]=str(target);sources["upcoming_session_date"]=turn
        race=parse_race_context(text,now)
        if race:
            pending["race_date"]=str(race.race_date);sources["race_date"]=turn
        if re.search(r"比赛取消|不参赛|不比了",text):
            pending.pop("race_date",None);sources.pop("race_date",None)
        for key,value in list(pending.items()):
            if key.endswith("_date") and date.fromisoformat(value)<now.date()-timedelta(days=1):
                pending.pop(key);sources.pop(key,None)
        if same_topic:
            return _update(prior_active,now,turn,task_type="DAY_PLAN",range_start=now.date(),range_end=now.date(),
                user_intent="recommend",pending_constraints=pending,constraint_sources=sources)
        return DecisionContext(task_type="DAY_PLAN",source_turn_id=turn,range_start=now.date(),range_end=now.date(),
            user_intent="recommend",pending_constraints=pending,constraint_sources=sources,updated_at=now,expires_at=now+timedelta(days=2))
    if _NEXT_DAY.fullmatch(text):
        if prior_active and prior_active.task_type in {"DAY_PLAN","PLAN_DISCUSSION"}:
            day=now.date()+timedelta(days=1)
            return _update(prior_active,now,turn,task_type="DAY_PLAN",range_start=day,range_end=day,
                subject_refs=[],evidence_refs=[],pending_constraints={key:value for key,value in prior_active.pending_constraints.items() if key.endswith("_date") or key=="race_distance"},user_intent=prior_active.user_intent if prior_active.user_intent in {"recommend","discuss"} else "recommend")
        return DecisionContext(task_type="DAY_PLAN",source_turn_id=turn,user_intent="clarify",status="NEEDS_CLARIFICATION",
            unresolved_questions=["明天想核对正式课表，还是讨论训练建议？"],updated_at=now,expires_at=now+timedelta(days=7))
    if _CANCEL.fullmatch(text):
        if prior_active:
            return _update(prior_active,now,turn,status="CANCELLED",user_intent="cancel",pending_constraints={})
        return DecisionContext(task_type="PLAN_DISCUSSION",source_turn_id=turn,user_intent="clarify",status="NEEDS_CLARIFICATION",
            unresolved_questions=["请确认需要取消哪一项讨论建议。"],updated_at=now,expires_at=now+timedelta(days=7))
    change=_CHANGE.search(text)
    if change or re.fullmatch(r"其他(?:安排|条件|训练)?不变[。！!？?]*",text):
        if not prior_active or prior_active.task_type not in {"PLAN_DISCUSSION","DAY_PLAN"} or not (prior_active.range_start or prior_active.current_proposal_ref):
            return DecisionContext(task_type="PLAN_DISCUSSION",source_turn_id=turn,user_intent="clarify",status="NEEDS_CLARIFICATION",
                unresolved_questions=["请确认你要讨论哪天或哪份训练安排。"],updated_at=now,expires_at=now+timedelta(days=7))
        pending=dict(prior_active.pending_constraints)
        if change:
            pending.update(repetitions=str(_number(change[1])),rep_distance_km=str(_number(change[2])))
        confirmed=dict(prior_active.confirmed_constraints)
        if "不变" in text:
            confirmed["keep_other_arrangements"]="true"
        return _update(prior_active,now,turn,task_type="PLAN_DISCUSSION",user_intent="discuss",
            pending_constraints=pending,confirmed_constraints=confirmed)
    correction=_RACE_CORRECTION.search(text)
    if correction:
        # An explicit correction suppresses older user race type but never edits a cycle.
        previous = prior_active if prior_active and prior_active.task_type=="RACE" else DecisionContext(
            task_type="RACE",source_turn_id=turn,updated_at=now,expires_at=now+timedelta(days=7))
        pending=dict(previous.pending_constraints)
        pending["race_distance"]="HM" if correction[1]=="半马" else "FM"
        return _update(previous,now,turn,pending_constraints=pending,user_intent="discuss")
    race = parse_race_context(text,now)
    if race and ("半马" in text or "全马" in text or "马拉松" in text):
        pending={"race_distance":"HM" if "半马" in text else "FM","race_date":str(race.race_date)}
        return DecisionContext(task_type="RACE",source_turn_id=turn,pending_constraints=pending,updated_at=now,expires_at=now+timedelta(days=7))
    if proposal_ref or (task and task.kind in {"PLAN_REVIEW","PLAN_COMPLIANCE","TRAINING_ADVICE","NEXT_WEEK_DRAFT","PLAN_FACT"}):
        tomorrow=now.date()+timedelta(days=1) if task and task.kind=="TRAINING_ADVICE" else None
        return DecisionContext(task_type="DAY_PLAN" if task and task.kind=="PLAN_FACT" else "PLAN_DISCUSSION",
            source_turn_id=turn,range_start=tomorrow or (task.window.start_date if task else None),
            range_end=tomorrow or (task.window.end_date if task else None),
            current_proposal_ref=proposal_ref,user_intent="recommend" if tomorrow else "discuss",
            updated_at=now,expires_at=now+timedelta(days=7))
    if task and task.kind in {"ACTIVITY_ANALYSIS","TODAY_WORKOUT_ANALYSIS","RACE_REVIEW","PERIOD_ANALYSIS"}:
        return DecisionContext(task_type="PERIOD" if task.kind=="PERIOD_ANALYSIS" else "ACTIVITY",source_turn_id=turn,
            range_start=None if task.refs else task.window.start_date,range_end=None if task.refs else task.window.end_date,
            user_intent="analyze",updated_at=now,expires_at=now+timedelta(days=7))
    if re.search(r"(?:今天|今日).{0,12}(?:跑什么|该跑|怎么练|怎么跑)",text):
        return DecisionContext(task_type="DAY_PLAN",source_turn_id=turn,range_start=now.date(),range_end=now.date(),user_intent="recommend",
            updated_at=now,expires_at=now+timedelta(days=2))
    return None


def task_from_decision(state, now):
    """Offer a task only for the explicit continuation stored in this snapshot."""
    from server.agent.coach_analysis_task import AnalysisTask
    from server.agent.training_date_range import TrainingDateRange
    if state is None:
        return None
    if state.status != "ACTIVE":
        return None
    day=state.range_start or now.date()
    window=TrainingDateRange(day,state.range_end or day,"DECISION_SCOPE","已确认讨论范围")
    if state.task_type=="ACTIVITY" and len(state.subject_refs)==1:
        return AnalysisTask("ACTIVITY_ANALYSIS",window,tuple(state.subject_refs))
    if state.task_type=="DAY_PLAN" and state.range_start:
        if state.user_intent=="recommend" and state.range_start==now.date():
            return None
        if state.user_intent=="recommend":
            recent=TrainingDateRange(now.date()-timedelta(days=6),now.date(),"ROLLING_7_DAYS","最近七天")
            return AnalysisTask("TRAINING_ADVICE",recent,next_advice=True)
        return AnalysisTask("PLAN_FACT",window)
    if state.task_type=="PLAN_DISCUSSION" and state.range_start and state.pending_constraints:
        return AnalysisTask("PLAN_REVIEW",window)
    return None


def verified_decision(state, context, answer_status):
    """Only canonical successful, owner-scoped activity results become persistent refs."""
    if state is None or context is None or state.status!="ACTIVE" or answer_status!="SUCCEEDED":
        return state
    if state.task_type=="ACTIVITY":
        refs=[]
        sources=[]
        for result in context.tool_results:
            if result.tool_name!="get_workout_detail" or result.status.value!="SUCCEEDED" or not isinstance(result.data,dict):
                continue
            source=result.data.get("selected_activity") or result.data.get("record") or {}
            ref=source.get("activity_ref") or source.get("record_ref")
            if isinstance(ref,str) and _REF.fullmatch(ref) and ref not in refs:
                refs.append(ref);sources.append(f"tool:{result.tool_call_id}")
        if refs:
            return state.model_copy(update={"subject_refs":refs[:3],"evidence_refs":sources[:8]})
        return state.model_copy(update={"subject_refs":[],"evidence_refs":[]})
    return state
