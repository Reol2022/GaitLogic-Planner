"""Synthetic regressions for Phase 3 execution boundaries."""
from datetime import datetime, timezone, timedelta
from threading import Barrier, Lock, get_ident
from time import monotonic
from uuid import uuid4

import pytest
from pydantic import BaseModel

from server.agent.capabilities import ExecutionContext, execution_context_scope
from server.agent.enums import AgentIntent, AgentRunStatus, AgentToolStatus
from server.agent.errors import AgentErrorCode
from server.agent.execution_path import ExecutionPath, execution_path, glossary_answer
from server.agent.gateway import MockAgentLLMGateway
from server.agent.orchestrator import GaitLogicCoachAgent
from server.agent.preload_scheduler import execute_independent_batch
from server.agent.providers.openai_compatible import OpenAICompatibleAgentGateway, provider_context_payload
from server.agent.registry import AgentToolRegistry
from server.agent.schemas import AgentContext, AgentRequest, AgentToolResult
from server.agent.tool import AgentTool
from server.agent.trace import AgentTrace
from server.agent.providers.errors import AgentProviderError
from server.agent.training_context_builder import AgentTrainingContextBuilder
from server.model_tasks import coach_intent_model_profile
from tests.test_agent_provider_gateway import FakeClient, ProviderFailure, settings, context, response


class Args(BaseModel):
    days: int = 7


class Facts(BaseModel):
    owner: int
    days: int
    items: list[int] = []


class CountingTool(AgentTool):
    name = "get_recent_training"
    description = "Synthetic read"
    input_model = Args
    output_model = Facts
    allowed_intents = (AgentIntent.PERSONAL_TRAINING_ANALYSIS,)
    independent_read = True

    def __init__(self):
        self.calls = 0

    def execute(self, arguments, context):
        self.calls += 1
        return Facts(owner=context.user_id, days=arguments.days)


class OtherTool(CountingTool):
    name = "get_runner_state_history"


def owned_context():
    return AgentContext(request_id=uuid4(), user_id=1, intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS,
                        current_time=datetime(2026,12,19,tzinfo=timezone.utc),timezone="UTC")


def test_cache_checks_permission_identity_defaults_and_exact_range():
    tool = CountingTool()
    registry = AgentToolRegistry()
    registry.register(tool)
    owner = owned_context()
    with execution_context_scope():
        first = registry.invoke(tool.name, {}, owner)
        hit = registry.invoke(tool.name, {"days":7}, owner)
        assert hit.data == first.data and hit.tool_call_id != first.tool_call_id
        assert tool.calls == 1
        first.data["items"].append(123)
        assert registry.invoke(tool.name, {}, owner).data["items"] == []
        foreign = registry.invoke(tool.name, {}, owner.model_copy(update={"user_id":2}))
        assert foreign.data["owner"] == 2
        denied = registry.invoke(tool.name, {}, owner.model_copy(update={"intent":AgentIntent.CASUAL_CONVERSATION}))
        assert denied.status == AgentToolStatus.NOT_ALLOWED
        changed = registry.invoke(tool.name, {"days":14}, owner)
        assert changed.data["days"] == 14
        assert tool.calls == 3


def test_independent_preloads_overlap_return_in_order_and_fail_safely():
    registry = AgentToolRegistry()
    registry.register(CountingTool())
    registry.register(OtherTool())
    barrier = Barrier(2)
    seen = []
    lock = Lock()
    owner = owned_context()

    def isolated_reader(name, arguments, context):
        with lock:
            seen.append((name, get_ident(), context.user_id))
        barrier.wait(timeout=2)
        if name == "get_runner_state_history":
            raise RuntimeError("synthetic read failure")
        return AgentToolResult(tool_call_id=uuid4(), tool_name=name, status=AgentToolStatus.SUCCEEDED,
                               data={"owner":context.user_id,"days":7,"items":[]})

    calls = [("get_recent_training",{}),("get_runner_state_history",{})]
    with execution_context_scope():
        batch = execute_independent_batch(calls, registry=registry, context=owner, read_in_session=isolated_reader, workers=2)
        results = [result for result, _ in batch]
        assert [item.tool_name for item in results] == [item[0] for item in calls]
        assert results[1].status == AgentToolStatus.FAILED
        assert results[0].data["owner"] == 1
        assert len({thread for _,thread,_ in seen}) == 2
        reused = registry.invoke("get_recent_training",{"days":7},owner)
        assert reused.data == results[0].data
        assert registry.get("get_recent_training").calls == 0
        assert execute_independent_batch([*calls,("get_today_workout",{})],registry=registry,
            context=owner,read_in_session=isolated_reader,workers=2) is None


def test_tool_schema_cache_has_no_mutable_schema_leak():
    tool=CountingTool()
    definition=tool.definition
    definition.input_schema["properties"].clear()
    assert "days" in tool.definition.input_schema["properties"]


def test_provider_retries_share_actual_budget_and_keep_timeout_bounded():
    fake=FakeClient([ProviderFailure(500),ProviderFailure(500),ProviderFailure(500)])
    gateway=OpenAICompatibleAgentGateway(settings(COACH_AGENT_MAX_RETRIES=3),
        client_factory=lambda *_:fake,sleeper=lambda _: None)
    with execution_context_scope(ExecutionContext(max_provider_attempts=2,deadline=monotonic()+5)) as runtime:
        with pytest.raises(AgentProviderError):
            gateway.generate(system_instructions="Synthetic.",user_message="Synthetic.",
                context=context(),tools=[],trace=AgentTrace(request_id=uuid4()))
        assert runtime.attempted_provider_calls==2
        assert len(fake.completions.calls)==2
        assert all(0 < call["timeout"].read <= 5 for call in fake.completions.calls)
    assert gateway.provider_attempt_count==2


def test_provider_aggregate_usage_includes_format_repair_response():
    import json
    fake=FakeClient([response(content="broken json"),response(content=json.dumps({
        "answer":"Synthetic state unknown.","intent":"EXPLAIN_RUNNER_STATE","risk_level":"UNKNOWN"}))])
    gateway=OpenAICompatibleAgentGateway(settings(COACH_AGENT_MAX_RETRIES=1),client_factory=lambda *_:fake,sleeper=lambda _:None)
    with execution_context_scope(ExecutionContext(max_provider_attempts=2,deadline=monotonic()+5)):
        gateway.generate(system_instructions="Synthetic.",user_message="Synthetic.",
            context=context(),tools=[],trace=AgentTrace(request_id=uuid4()))
    usage=gateway.aggregate_usage()
    assert (usage.prompt_tokens,usage.completion_tokens,usage.total_tokens)==(240,60,300)
    assert usage.reasoning_tokens is None
    assert gateway.provider_attempt_count==2
    assert usage.duration_ms>=0


def test_glossary_fast_path_is_exact_and_validated_without_model_or_tools():
    registry=AgentToolRegistry()
    gateway=MockAgentLLMGateway([])
    agent=GaitLogicCoachAgent(gateway=gateway,registry=registry,
        context_builder=AgentTrainingContextBuilder(registry=registry))
    result=agent.run(AgentRequest(user_id=1,intent=AgentIntent.GENERAL_TRAINING_QUESTION,message="什么是VDOT？"))
    assert result.status==AgentRunStatus.SUCCEEDED
    assert gateway.call_count==0 and not result.tool_calls and not result.knowledge_references
    assert "VDOT" in result.answer and agent.last_context.analysis_task=="TERM_EXPLANATION"
    assert glossary_answer(AgentIntent.GENERAL_TRAINING_QUESTION,"我的VDOT是什么？") is None
    assert glossary_answer(AgentIntent.GENERAL_TRAINING_QUESTION,"什么是HRV，胸痛时能跑吗？") is None
    assert execution_path(AgentIntent.CASUAL_CONVERSATION,message="胸痛怎么办") == ExecutionPath.AGENT
    assert execution_path(AgentIntent.PLAN_ADJUSTMENT_ANALYSIS) == ExecutionPath.WORKFLOW
    configured=settings(GILO_THINKING_MODE="enabled")
    assert coach_intent_model_profile(configured,AgentIntent.GENERAL_TRAINING_QUESTION,safety_sensitive=True).thinking_enabled
    generic=settings(GILO_THINKING_MODE="enabled",COACH_PROVIDER_DIALECT="openai_generic")
    assert not coach_intent_model_profile(generic,AgentIntent.GENERAL_TRAINING_QUESTION,safety_sensitive=True).thinking_enabled


def test_wire_context_dedup_preserves_distinct_warning_and_native_receipts():
    owner=owned_context()
    tool="get_recent_training"
    first=AgentToolResult(tool_call_id=uuid4(),tool_name=tool,status=AgentToolStatus.SUCCEEDED,data={"distance":10})
    duplicate=first.model_copy(update={"tool_call_id":uuid4()})
    other=first.model_copy(update={"tool_call_id":uuid4(),"data":{"distance":12}})
    failed=AgentToolResult(tool_call_id=uuid4(),tool_name=tool,status=AgentToolStatus.FAILED,
        safe_error_code=AgentErrorCode.AGENT_TOOL_EXECUTION_FAILED)
    owner=owner.model_copy(update={"tool_results":[first,duplicate,other,failed]})
    payload=provider_context_payload(owner)
    assert len(payload["tool_results"])==3
    assert len(owner.tool_results)==4


def test_late_completion_after_absolute_lease_without_takeover_is_rejected():
    from sqlalchemy import select
    from planner_core.database.models import CoachConversation, CoachMessage
    from server.schemas.coach_conversation import CoachConversationCreate, CoachConversationMessageCreate
    from tests.test_coach_conversation_service import _session, _service, FakeCoach
    from types import SimpleNamespace
    with _session() as db:
        svc=_service(db)
        conversation=svc.create(user_id=1,payload=CoachConversationCreate())
        payload=CoachConversationMessageCreate(client_turn_id="phase3-expired-only",message="合成请求")
        _,assistant,_,lease=svc._reserve_turn(user_id=1,conversation_id=conversation.id,payload=payload)
        row=db.scalar(select(CoachConversation).where(CoachConversation.public_id==conversation.id))
        row.processing_started_at=datetime.now(timezone.utc).replace(tzinfo=None)-timedelta(hours=1)
        db.commit()
        result=FakeCoach(db,tracer=None).query(user_id=1,payload=SimpleNamespace(conversation_context=[]))
        assert not svc._complete_turn(assistant_message_id=assistant.id,client_turn_id=payload.client_turn_id,lease_id=lease,response=result)
        db.expire_all()
        assert db.get(CoachMessage,assistant.id).status=="failed"
        assert row.processing_lease_id is None


def test_exact_quality_read_is_reused_within_same_session_only(monkeypatch):
    from datetime import date
    from server.agent.tools.dependencies import CoachAgentToolDependencies
    from server.schemas.training_read import TrainingDataQualityRead
    calls=[]
    def read(db, **kw):
        calls.append(kw)
        return TrainingDataQualityRead(as_of_date=kw["end_date"],window_days=(kw["end_date"]-kw["start_date"]).days+1,
            valid_workout_count=0,coverage={},missing_fields=[],source_mix={},freshness_days=None)
    monkeypatch.setattr("server.services.training_load_service.get_training_data_quality_read",read)
    deps=CoachAgentToolDependencies(None,None,None)
    day=date(2026,12,19)
    deps.training_data_quality(1,7,as_of_date=day)
    deps.training_data_quality(1,7,start_date=day-timedelta(days=6),end_date=day)
    assert len(calls)==1
    deps.training_data_quality(2,7,as_of_date=day)
    deps.training_data_quality(1,14,as_of_date=day)
    assert len(calls)==3


def test_actual_tool_budget_counts_distinct_attempts_and_allows_cached_zero_receipt():
    registry=AgentToolRegistry()
    tool=CountingTool()
    registry.register(tool)
    owner=owned_context()
    with execution_context_scope(ExecutionContext(max_tool_executions=2,max_same_tool_executions=2)) as runtime:
        assert registry.invoke(tool.name,{},owner).status==AgentToolStatus.SUCCEEDED
        assert registry.invoke(tool.name,{"days":14},owner).status==AgentToolStatus.SUCCEEDED
        assert registry.invoke(tool.name,{"days":7},owner).status==AgentToolStatus.SUCCEEDED
        rejected=registry.invoke(tool.name,{"days":21},owner)
        assert rejected.safe_error_code==AgentErrorCode.AGENT_CALL_LIMIT_EXCEEDED
        assert tool.calls==2 and runtime.attempted_tools[tool.name]==2


def test_run_token_budget_reserves_reasoning_headroom_and_blocks_before_network():
    fake=FakeClient([response(content='{"answer":"Synthetic state unknown.","intent":"EXPLAIN_RUNNER_STATE","risk_level":"UNKNOWN"}')])
    gateway=OpenAICompatibleAgentGateway(settings(),client_factory=lambda *_:fake,sleeper=lambda _:None)
    with execution_context_scope(ExecutionContext(max_input_tokens=40,max_output_tokens=32,deadline=monotonic()+5)) as runtime:
        with pytest.raises(AgentProviderError) as exc:
            gateway.generate(system_instructions="Synthetic.",user_message="Synthetic.",
                context=context(),tools=[],trace=AgentTrace(request_id=uuid4()))
        assert exc.value.code==AgentErrorCode.AGENT_CALL_LIMIT_EXCEEDED
        assert runtime.attempted_provider_calls==0 and not fake.completions.calls
    budget=ExecutionContext(max_input_tokens=100,max_output_tokens=100)
    assert budget.reserve_provider_attempt(input_tokens=60,output_tokens=80)
    assert not budget.reserve_provider_attempt(input_tokens=41,output_tokens=1)
    assert not budget.reserve_provider_attempt(input_tokens=1,output_tokens=21)


def test_cache_does_not_replay_a_read_invalidated_by_new_sync():
    runtime=ExecutionContext()
    owner=owned_context()
    result=AgentToolResult(tool_call_id=uuid4(),tool_name="get_recent_training",status=AgentToolStatus.SUCCEEDED,
        data={"freshness":{"status":"REFRESHED_AFTER_READ"},"items":[]})
    runtime.put(result.tool_name,{"days":7},result,owner)
    assert runtime.get(result.tool_name,{"days":7},owner) is None
