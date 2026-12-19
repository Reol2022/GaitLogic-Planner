from datetime import datetime, timezone
from uuid import uuid4
import asyncio
import json

from server.agent.enums import AgentIntent, AgentToolStatus
from server.agent.schemas import AgentContext, AgentToolResult
from server.domain.workout_intelligence import analyze_workout
from server.schemas.coach_presentation import read_presentation, CoachPresentation
from server.schemas.coach_conversation import CoachConversationMessageCreate
from server.services.coach_presentation import annotate, build_presentation, glossary
from server.services.coach_sse import stream_coach_turn
from tests.test_gilo_v2_analysis import detail
from tests.test_coach_conversation_service import _session, _service, FakeCoach


def context(intent, task, **kwargs):
    return AgentContext(request_id=uuid4(), user_id=1, intent=intent, analysis_task=task,
        current_time=datetime(2026, 12, 19, tzinfo=timezone.utc), timezone="UTC", **kwargs)


def tool(name, data):
    return AgentToolResult(tool_call_id=uuid4(), tool_name=name, status=AgentToolStatus.SUCCEEDED, data=data)


def test_terms_skip_code_links_single_letters_and_handle_overlap():
    assert 30 <= len(glossary()) <= 50
    items = annotate("VDOT、vo2max、阈值跑和乳酸阈值。E、M、I。 `HRV` [TRIMP](https://example.org)\n```\nRPE\n```")
    assert [x.term_id for x in items] == ["vdot", "vo2max", "threshold-run", "threshold"]
    assert [x.term_id for x in annotate("E 配速 E跑 E M T I R HRV HRV")] == ["epace", "hrv"]


def test_ordinary_and_unknown_blocks_fallback():
    result = build_presentation(context(AgentIntent.GENERAL_TRAINING_QUESTION,None), "什么是VDOT", "VDOT 是跑步能力指标。", [], [])
    assert result.blocks == [] and result.suggested_questions == []
    assert result.term_annotations[0].term_id == "vdot"
    assert read_presentation({"schema_version":"2.0"}) is None
    assert read_presentation({"schema_version":"1.0","blocks":[{"type":"script","html":"<script>bad</script>"}]}).blocks == []


def test_splits_require_matching_successful_owner_scoped_fact():
    data = detail(rows=[(2000, 500), (2000, 500)])
    analysis = analyze_workout(data)
    compact = {k:v for k,v in data.items() if k not in {"segments","normalized_segments"}}
    ctx = context(AgentIntent.PERSONAL_TRAINING_ANALYSIS,"ACTIVITY_ANALYSIS",training_analysis=[analysis],
        tool_results=[tool("get_workout_detail",compact)])
    p = build_presentation(ctx,"复盘这次训练", "本次共4公里。", [], [])
    splits = next(b for b in p.blocks if b.type == "training_splits")
    assert len(splits.rows)==len(analysis["segments"]) and all(row.label!="第 99 段" for row in splits.rows)
    assert len(p.suggested_questions)==1 and "external_activity:" in p.suggested_questions[0].question
    ctx.tool_results=[]
    assert not build_presentation(ctx,"复盘","训练数据",[],[]).blocks


def test_volume_requires_exact_scope_and_complete_additive_records():
    data = {"data_status":"AVAILABLE","range_start":"2026-12-14","range_end":"2026-12-19",
            "details_complete":True,"summary":{"total_distance_km":12.0},
            "items":[{"date":"2026-12-14","distance_km":5.0,"record_ref":"workout_log:1","completion_status":"completed"},
                     {"date":"2026-12-18","distance_km":7.0,"record_ref":"workout_log:2","completion_status":"completed"}]}
    ctx=context(AgentIntent.PERSONAL_TRAINING_ANALYSIS,"PERIOD_ANALYSIS",recent_training=data,
                analysis_profile={"start_date":"2026-12-14","end_date":"2026-12-19"},tool_results=[tool("get_recent_training",data)])
    output=build_presentation(ctx,"复盘本周","累计 12 公里。",[],[])
    assert [b.type for b in output.blocks]==["metric_card","training_volume_chart"]
    assert "2026-12-14" in output.suggested_questions[0].question
    assert not build_presentation(ctx,"复盘本周","累计 99 公里。",[],[]).blocks
    ctx.recent_training["items"][1]["record_ref"]="workout_log:1"
    assert [b.type for b in build_presentation(ctx,"复盘本周","累计 12 公里。",[],[]).blocks]==["metric_card"]
    ctx.analysis_profile["start_date"]="2026-12-15"
    assert not build_presentation(ctx,"复盘本周","累计 12 公里。",[],[]).blocks


def test_followup_origin_is_owner_scoped_persisted_and_idempotent(monkeypatch):
    from server.common.exceptions import BadRequestError
    import pytest
    original=FakeCoach.query
    def query(self,*args,**kwargs):
        result=original(self,*args,**kwargs)
        if result.status=="SUCCEEDED":
            result.presentation=CoachPresentation(suggested_questions=[{"id":"question-1","question":"解释 2026-12-19 的恢复指标"}])
        return result
    monkeypatch.setattr(FakeCoach,"query",query)
    with _session() as db:
        svc=_service(db)
        convo=svc.get_or_create_default(user_id=1)
        source=svc.send_message(user_id=1,conversation_id=convo.id,payload=CoachConversationMessageCreate(client_turn_id="phase1-source",message="问训练"))
        q=CoachConversationMessageCreate(client_turn_id="phase1-followup",message="解释 2026-12-19 的恢复指标",
            follow_up={"message_id":source.message_id,"question_id":"question-1"})
        follow=svc.send_message(user_id=1,conversation_id=convo.id,payload=q)
        assert svc.send_message(user_id=1,conversation_id=convo.id,payload=q).message_id==follow.message_id
        history=svc.cursor_messages(user_id=1,conversation_id=convo.id,limit=20,before=None)
        assert any(m.follow_up and m.follow_up.message_id==source.message_id for m in history.items)
        assert any(m.presentation and m.presentation.suggested_questions for m in history.items)
        with pytest.raises(BadRequestError):
            svc.send_message(user_id=1,conversation_id=convo.id,payload=q.model_copy(update={"client_turn_id":"phase1-forged", "message":"修改正式计划"}))
    with _session() as db:
        svc=_service(db)
        convo=svc.get_or_create_default(user_id=1)
        source=svc.send_message(user_id=1,conversation_id=convo.id,payload=CoachConversationMessageCreate(client_turn_id="phase1-source2",message="问训练"))
        other=svc.get_or_create_default(user_id=2)
        with pytest.raises(BadRequestError):
            svc.send_message(user_id=2,conversation_id=other.id,payload=CoachConversationMessageCreate(
                client_turn_id="foreign-source",message="解释 2026-12-19 的恢复指标",follow_up={"message_id":source.message_id,"question_id":"question-1"}))


def test_sse_validated_answer_precedes_final_with_extensions():
    from server.schemas.coach_agent import CoachQueryResponse
    from server.schemas.coach_conversation import CoachConversationMessageResult
    from server.agent.enums import AgentRiskLevel
    response=CoachQueryResponse(request_id=uuid4(),trace_id=uuid4(),status="SUCCEEDED",intent=AgentIntent.GENERAL_TRAINING_QUESTION,
        answer="VDOT",risk_level=AgentRiskLevel.LOW,provider_status="SUCCEEDED",generated_at=datetime.now(timezone.utc),
        presentation=CoachPresentation(term_annotations=annotate("VDOT")))
    result=CoachConversationMessageResult(conversation_id="c",message_id="m",status="completed",content=response.answer,response=response)
    async def collect():
        return [x async for x in stream_coach_turn(lambda *_:result)]
    events=asyncio.run(collect())
    assert events[-2].startswith("event: answer") and events[-1].startswith("event: final")
    assert "term_annotations" not in events[-2] and "term_annotations" in events[-1]


def test_proposal_metadata_from_owned_pending_snapshot_only():
    from types import SimpleNamespace
    from server.services.coach_presentation import attach_proposal
    from server.schemas.coach_presentation import CoachPresentation
    proposal = {"week_start":"2026-12-21","week_end":"2026-12-27",
                "created_at":"2026-12-19T10:00:00Z","changes":[]}
    row = SimpleNamespace(id=99,user_id=1,status="pending_approval",applied_at=None,adjustment_json=proposal,revision=2)
    p = attach_proposal(None,row,1)
    assert p.actions[0].proposal_id==99 and p.blocks[0].source_kind=="proposal"
    assert attach_proposal(None,row,2) is None
    row.status="applied"
    assert attach_proposal(None,row,1) is None
    row.status="pending_approval"
    row.adjustment_json={"unexpected":"invalid"}
    assert attach_proposal(None,row,1) is None


def test_knowledge_card_binds_exact_request_catalog_and_rejects_false_reference():
    from tests.test_agent_knowledge_references import context as knowledge_context
    from server.agent.knowledge_references import materialize_knowledge_references
    ctx=knowledge_context()
    refs=materialize_knowledge_references(["knowledge_1"],ctx)
    result=build_presentation(ctx,"什么是恢复","恢复与训练有关。",[],refs)
    assert [b.evidence_ref for b in result.blocks]==["knowledge_1"]
    bad=refs[0].model_copy(update={"document_id":"fabricated"})
    assert build_presentation(ctx,"恢复","恢复与训练有关。",[],[bad]).blocks==[]
