"""Phase 2 regressions use synthetic messages, records and preferences."""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from server.agent.enums import AgentIntent, AgentToolStatus
from server.agent.schemas import AgentContext, AgentToolResult
from server.domain.decision_context import DecisionContext, read_decision, resolve_decision, task_from_decision, verified_decision
from server.domain.runner_memory import MemoryInput, extract_candidate
from server.services import runner_memory as memory
from server.services.runner_memory_extraction import ExtractedMemory, eligible, nominate
from server.services.runner_memory_insights import profile_sections
from tests.test_runner_memory import db
from tests.test_coach_conversation_service import _session, _service, FakeCoach
from server.schemas.coach_conversation import CoachConversationMessageCreate

NOW=datetime(2026,12,19,10,tzinfo=timezone(timedelta(hours=8)))
DAY=date(2026,12,14)


def decision(message,prior=None,now=NOW):
    return resolve_decision(message,now,"synthetic-turn-"+uuid4().hex[:8],prior)


def test_second_group_scope_and_no_guess_with_two_activities():
    first=decision("分析 external_activity:700 的训练")
    assert first and not first.subject_refs
    context=AgentContext(user_id=1,request_id=uuid4(),intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS,
        timezone="Asia/Shanghai",current_time=NOW,tool_results=[AgentToolResult(tool_name="get_workout_detail",
        tool_call_id=uuid4(),status=AgentToolStatus.SUCCEEDED,data={"selected_activity":{"activity_ref":"external_activity:700"}})])
    proven=verified_decision(first,context,"SUCCEEDED")
    follow=decision("第二组为什么掉速？",proven)
    assert follow.pending_constraints["segment_ordinal"]=="2"
    assert task_from_decision(follow,NOW).refs==("external_activity:700",)
    assert follow.source_turn_id==first.source_turn_id
    assert decision("第二组为什么掉速？",proven.model_copy(update={"subject_refs":["external_activity:700","external_activity:701"]})).status=="NEEDS_CLARIFICATION"
    assert decision("第二组为什么掉速？").status=="NEEDS_CLARIFICATION"


def test_next_day_and_repetition_patch_keep_discussion_scope():
    original=decision("明天怎么安排训练？")
    assert original.range_start==date(2026,12,20)
    change=decision("改成三个两公里。",original)
    assert change.pending_constraints=={"repetitions":"3","rep_distance_km":"2"}
    kept=decision("其他安排不变。",change)
    assert kept.pending_constraints==change.pending_constraints
    assert kept.confirmed_constraints["keep_other_arrangements"]=="true"
    assert kept.range_start==original.range_start
    assert decision("刚才那个建议先取消。",kept).status=="CANCELLED"
    assert decision("改成三个两公里。").status=="NEEDS_CLARIFICATION"
    next_day=decision("那明天呢？",original)
    assert next_day.range_start==date(2026,12,20)
    assert task_from_decision(next_day,NOW).kind=="TRAINING_ADVICE"


def test_race_correction_and_expiry_without_formal_mutation():
    prior=decision("下周日跑半马比赛")
    corrected=decision("不是半马，是全马。",prior)
    assert corrected.pending_constraints["race_distance"]=="FM"
    assert corrected.current_proposal_ref is None
    assert read_decision(corrected.model_dump(mode="json"),NOW+timedelta(days=8)) is None
    assert decision("假设某位虚构跑者昨天进行了训练",corrected) is None


def test_quality_day_change_temporary_exception_source_and_epoch(db):
    memory.set_enabled(db,1,True)
    old=memory.propose(db,1,extract_candidate("以后每周三跑质量课",DAY),DAY,source="user_structured")
    memory.decide(db,1,old.id,True,DAY)
    epoch=memory.generation(db,1)
    corrected=memory.propose(db,1,extract_candidate("以后周三的质量课改到周二",DAY),DAY,source="user_structured")
    memory.decide(db,1,corrected.id,True,DAY)
    with pytest.raises(memory.MemoryConflict):
        memory.propose(db,1,MemoryInput(kind="QUALITY_DAY",value="WED"),DAY,source="user_turn",expected_generation=epoch)
    db.rollback()
    temp=memory.propose(db,1,extract_candidate("本周质量课临时改到周四",DAY),DAY,source="user_structured")
    memory.decide(db,1,temp.id,True,DAY)
    rows=memory.context_memory(db,1,DAY,("QUALITY_DAY","TEMP_QUALITY_DAY"))
    assert [(r["kind"],r["value"]) for r in rows]==[("TEMP_QUALITY_DAY","THU"),("QUALITY_DAY","TUE")]
    assert [r["value"] for r in memory.context_memory(db,1,date(2026,12,18),("QUALITY_DAY","TEMP_QUALITY_DAY"))]==["TUE"]
    assert memory.context_memory(db,2,DAY,("QUALITY_DAY",))==[]


def test_declared_morning_and_observed_evening_coexist():
    projected={"current_cycle":None,"training_windows":[],"experiences":[],"observation":None,"configured_pace":None}
    profile=profile_sections(projected,[{"kind":"RUN_TIME","value":"MORNING"}],{"origin":"Observed","morning":0,"evening":8})
    assert profile["runner_preference"]["items"][0]["value"]=="MORNING"
    assert profile["runner_behavior"]["run_times"]["evening"]==8
    assert profile["runner_ability"]["current_verified_ability"] is None


def test_model_candidates_require_verbatim_supported_user_evidence():
    settings=SimpleNamespace(runner_memory_llm_extraction_enabled=True)
    assert not eligible("假设我朋友以后每周三跑质量课")
    # Use a real settings object so the existing model profile can be constructed.
    from planner_core.config import Settings
    settings=Settings(_env_file=None,RUNNER_MEMORY_LLM_EXTRACTION_ENABLED=True)
    class Provider:
        def __init__(self,quote,value): self.quote=quote;self.value=value
        def generate(self,**kwargs): return SimpleNamespace(value=ExtractedMemory(evidence_quote=self.quote,candidate=self.value))
    message="以后每周二跑质量课。还有，周末再讨论计划。"
    value=MemoryInput(kind="QUALITY_DAY",value="TUE")
    assert nominate(message,DAY,settings,Provider("以后每周二跑质量课。",value))==value
    assert nominate(message,DAY,settings,Provider("以后每周五跑质量课",value)) is None
    assert nominate(message,DAY,settings,Provider("以后每周二跑质量课。",MemoryInput(kind="QUALITY_DAY",value="FRI"))) is None


def test_durable_decision_reopens_after_unrelated_turns(monkeypatch):
    original=FakeCoach.query
    captured=[]
    def query(self,*args,**kwargs):
        request=kwargs["payload"]
        captured.append(request.decision_context)
        result=original(self,*args,**kwargs)
        state=request.decision_context
        if state and state.task_type=="ACTIVITY" and not state.subject_refs:
            state=state.model_copy(update={"subject_refs":["external_activity:700"]})
        result.decision_context=state
        return result
    monkeypatch.setattr(FakeCoach,"query",query)
    with _session() as db:
        svc=_service(db)
        convo=svc.get_or_create_default(user_id=1)
        def send(key,text):
            return svc.send_message(user_id=1,conversation_id=convo.id,payload=CoachConversationMessageCreate(client_turn_id=key,message=text))
        initial=send("phase2-activity","分析 external_activity:700 的训练")
        send("phase2-other","谢谢")
        follow=send("phase2-reopen","继续分析上一堂课")
        assert follow.response.decision_context.subject_refs==["external_activity:700"]
        assert captured[-1].revision==2
        svc.erase_message(user_id=1,conversation_id=convo.id,message_id=initial.message_id)
        send("phase2-other2","谢谢")
        send("phase2-after-delete","继续分析上一堂课")
        assert captured[-1].status=="NEEDS_CLARIFICATION"


def test_user_turn_source_isolation_and_candidate_failure_preserves_answer(monkeypatch):
    # Source row is real persisted synthetic account data; no external provider.
    from tests.test_training_cycle_lifecycle import _session as full_session
    from server.services.runner_memory_extraction import extract_after_turn
    from planner_core.config import Settings
    from planner_core.database.models import CoachMessage, UserAccount
    from sqlalchemy import select
    with full_session() as db:
        db.add(UserAccount(id=2,username="synthetic-phase2-other",password_hash="x",status="active"))
        db.commit()
        memory.set_enabled(db,1,True); memory.set_enabled(db,2,True)
        svc=_service(db)
        convo=svc.get_or_create_default(user_id=1)
        result=svc.send_message(user_id=1,conversation_id=convo.id,payload=CoachConversationMessageCreate(
            client_turn_id="source-extract-phase2",message="以后每周二跑质量课"))
        source=db.scalar(select(CoachMessage).where(CoachMessage.role=="user"))
        with pytest.raises(LookupError):
            memory.propose(db,2,MemoryInput(kind="QUALITY_DAY",value="TUE"),DAY,source="user_turn",source_message_id=source.public_id)
        db.rollback()
        generation=memory.generation(db,1)
        extract_after_turn(db.get_bind(),1,source.public_id,DAY,generation,Settings(_env_file=None))
        items=memory.memories(db,1,DAY)
        assert items[0].source_ref==f"coach_message:{source.public_id}"
        assert items[0].status=="pending_confirmation"
        assert memory.read_source(db,1,items[0].id)["message"]=="以后每周二跑质量课"
        with pytest.raises(LookupError):
            memory.read_source(db,2,items[0].id)
        assert result.status=="completed"
        monkeypatch.setattr("server.services.runner_memory_extraction.nominate",lambda *args,**kw: (_ for _ in ()).throw(RuntimeError()))
        extract_after_turn(db.get_bind(),1,source.public_id,DAY,memory.generation(db,1),Settings(_env_file=None))
        assert len(memory.memories(db,1,DAY))==1


def test_dated_daily_context_keeps_constraints_and_applies_corrections_without_history():
    from server.agent.today_recommendation import today_review
    initial=decision("今天该跑什么？")
    effort=decision("昨天跑了强度",initial)
    assert effort.pending_constraints["recent_effort_date"]=="2026-12-18"
    follow=decision("直接说",effort)
    context=SimpleNamespace(current_time=NOW,stored_history=True,conversation_context=[],decision_context=follow)
    assert today_review(context,"直接说")["reported_recent_effort"]
    corrected=decision("昨天没跑强度",follow)
    context.decision_context=decision("直接说",corrected)
    assert "recent_effort_date" not in context.decision_context.pending_constraints
    assert not (today_review(context,"直接说") or {}).get("reported_recent_effort")
