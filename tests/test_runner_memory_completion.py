from datetime import date
from types import SimpleNamespace

import pytest

from server.agent.memory_response import clean_memory_output
from server.agent.schemas import AgentModelOutput
from server.domain.runner_memory import extract_candidate
from server.services.runner_memory import MemoryConflict, context_memory, decide, enabled, propose, set_enabled
from server.services.runner_memory_insights import observation
from tests.test_runner_memory import db

TODAY = date(2026, 11, 30)


@pytest.mark.parametrize("text,kind,value", [
    ("我考虑跑明年仁寿半马。", "GOAL_DISCUSSION", "明年仁寿半马"),
    ("以后目标改成半马70分钟。", "GOAL_RESULT", "HM:70"),
    ("我不准备跑之前那场比赛了。", "GOAL_CANCEL", "CURRENT"),
    ("记住，以后周五休息。", "REST_DAY", "FRI"),
    ("这周五有事，不能训练。", "TEMP_REST_DAY", "FRI"),
    ("以后周一休息，周五正常跑。", "REST_DAY", "MON"),
])
def test_new_chat_patterns(text, kind, value):
    result = extract_candidate(text, TODAY)
    assert (result.kind, result.value) == (kind, value)


def test_separate_goal_candidates_never_become_confirmed_training_fact(db):
    from sqlalchemy import select
    from planner_core.database.models import TrainingCycle
    from planner_core.enums import TrainingCycleStatus

    assert not enabled(db, 1)
    set_enabled(db, 1, True)
    cycle = TrainingCycle(user_id=1, name="Synthetic", status=TrainingCycleStatus.active,
                          target_result="01:25:00")
    db.add(cycle)
    db.commit()
    candidates = [
        propose(db, 1, extract_candidate(utterance, TODAY), TODAY, source="user_structured")
        for utterance in ("我考虑跑仁寿半马", "我考虑跑成都马拉松", "以后目标改成半马70分钟")
    ]
    assert len({row.subject for row in candidates}) == 3
    decide(db, 1, candidates[-1].id, True, TODAY)
    assert context_memory(db, 1, TODAY, ("GOAL_RESULT",))[0]["status"] == "goal_candidate"
    assert db.scalar(select(TrainingCycle)).target_result == "01:25:00"
    cancel = propose(db, 1, extract_candidate("我不准备跑之前那场比赛了", TODAY), TODAY, source="user_structured")
    cycle.status = TrainingCycleStatus.completed
    db.commit()
    with pytest.raises(MemoryConflict):
        decide(db, 1, cancel.id, True, TODAY)
    db.rollback()


def row(i, when, **kwargs):
    return {"record_ref": f"workout_log:{i}", "date": when, "actual_type_confirmation": "USER_CONFIRMED",
            "actual_training_type": "tempo", "distance_km": 10, "duration_seconds": 2400,
            "source": "garmin", "origin_source": "garmin", **kwargs}


def test_observation_requires_recomputable_matching_evidence():
    rows = [row(1, "2026-11-29"), row(2, "2026-11-22"), row(3, "2026-11-16")]
    result = observation(rows, TODAY)
    assert result["sample_count"] == 2
    assert result["range_start"] == "2026-11-16"
    assert result["valid_until"] == "2026-12-06"
    assert observation(rows[:2], TODAY) is None
    assert observation(rows, date(2026, 12, 7)) is None
    assert observation([*rows[:2], {**rows[2], "source": "manual"}], TODAY) is None
    assert observation([*rows[:2], {**rows[2], "distance_km": 12}], TODAY) is None


def test_invalid_or_stale_memory_cannot_override_current_training_facts():
    content = "本周跑了 10 公里。\n[memory:REST_DAY]可以考虑周五休息。\n[memory:TEMP_REST_DAY]已过期。"
    output = AgentModelOutput(intent="PERSONAL_TRAINING_ANALYSIS", answer=content)
    ctx = SimpleNamespace(runner_memory=[{"kind": "REST_DAY", "status": "confirmed_preference"}])
    assert clean_memory_output(output, ctx).answer == "本周跑了 10 公里。\n可以考虑周五休息。"
    assert clean_memory_output(output, SimpleNamespace(runner_memory=[])).answer == "本周跑了 10 公里。"
    output = output.model_copy(update={"answer": "实际 10 公里。\n[memory:REST_DAY]正式课表要求周五跑步。"})
    assert clean_memory_output(output, ctx).answer == "实际 10 公里。"


def test_projection_and_feedback_follow_current_business_links():
    from datetime import datetime
    from planner_core.database.models import PlanAdjustmentDraft, PlanAdjustmentItem, PlannedWorkout, TrainingBlock, TrainingCycle, WorkoutLog
    from planner_core.enums import TrainingCycleStatus, WorkoutStatusNormalized
    from server.services.runner_memory_insights import project
    from tests.test_training_cycle_lifecycle import _session

    with _session() as session:
        cycle = TrainingCycle(user_id=1, name="Synthetic", status=TrainingCycleStatus.active,
                              target_race_date=date(2026, 12, 20))
        session.add(cycle)
        session.flush()
        block = TrainingBlock(cycle_id=cycle.id, user_id=1, block_name="Week", sort_order=1,
                              start_date=date(2026, 11, 27), end_date=TODAY, phase_name="Specific")
        session.add(block)
        session.flush()
        planned = PlannedWorkout(cycle_id=cycle.id, block_id=block.id, user_id=1, sort_order=1,
                                 planned_content="Synthetic", workout_date=TODAY)
        draft = PlanAdjustmentDraft(cycle_id=cycle.id, user_id=1, applied_at=datetime(2026, 11, 25))
        session.add_all((planned, draft))
        session.flush()
        session.add(PlanAdjustmentItem(draft_id=draft.id, planned_workout_id=planned.id, action="keep",
                                      original_content="Before", suggested_content="After", reason="Synthetic",
                                      is_applied=True))
        log = WorkoutLog(user_id=1, planned_workout_id=planned.id, activity_date=TODAY,
                         status_normalized=WorkoutStatusNormalized.completed_normal, actual_distance_km=10)
        session.add(log)
        session.commit()
        result = project(session, 1, TODAY)
        assert result["current_cycle"]["phase"]["name"] == "Specific"
        assert result["current_cycle"]["days_to_race"] == 20
        assert result["training_windows"][0]["distance_km"] == 10
        assert result["configured_pace"] is None
        assert result["experiences"][0]["linked_records"] == [
            {"record_ref": f"workout_log:{log.id}", "date": TODAY.isoformat(), "session_rpe": None}
        ]
        session.delete(log)
        session.commit()
        assert project(session, 1, TODAY)["experiences"][0]["linked_records"] == []


def test_main_agent_path_drops_memory_deleted_during_generation():
    from server.agent.coach_task_classifier import CoachTaskClassifier
    from server.agent.gateway import MockAgentLLMGateway
    from server.agent.orchestrator import GaitLogicCoachAgent
    from server.agent.schemas import AgentLimits, AgentRequest
    from server.agent.tools.factory import build_coach_agent_tool_registry
    from server.agent.training_context_builder import AgentTrainingContextBuilder
    from tests.agent_tool_fakes import FakeDependencies, NOW

    message = "分析我今天的训练"
    intent = CoachTaskClassifier.classify(message)
    limits = AgentLimits()
    registry = build_coach_agent_tool_registry(FakeDependencies(), limits=limits)
    reads = iter(([{"kind": "ANSWER_DETAIL", "value": "BRIEF", "status": "confirmed_preference"}], []))
    builder = AgentTrainingContextBuilder(
        registry=registry, clock=lambda: NOW, limits=limits, runner_memory_reader=lambda *_: next(reads),
    )
    output = AgentModelOutput(
        intent=intent, answer="你一向只想看三行，所以我没有展开。\n[memory:ANSWER_DETAIL]按之前偏好，用简短版。",
        summary="按你过去的三行限制撰写。",
    )
    gateway = MockAgentLLMGateway(output)
    request = AgentRequest(user_id=91, message=message, intent=intent,
                           conversation_summary="- User-stated preference or constraint: detailed answers\n- Unresolved discussion item: split analysis",
                           conversation_context=[{"role": "user", "content": "记住以后回答简短一点"}])
    agent = GaitLogicCoachAgent(gateway=gateway, registry=registry, context_builder=builder)
    reply = agent.run(request)
    assert reply.answer is None
    assert reply.summary is None
    assert [item.code for item in reply.limitations] == ["AGENT_MEMORY_CONTEXT_CHANGED"]
    assert not agent.last_context.runner_memory
    assert gateway.call_count == 1
    assert "detailed answers" not in (agent.last_context.conversation_summary or "")
    assert "split analysis" in agent.last_context.conversation_summary
    assert not agent.last_context.conversation_context
