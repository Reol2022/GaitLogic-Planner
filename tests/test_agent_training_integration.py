from __future__ import annotations

from datetime import date

from sqlalchemy import BigInteger, DefaultClause, create_engine, event, func, select, text
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker

from planner_core.database.base import Base
from planner_core.database.models import (
    ExternalSyncJob,
    PlannedWorkout,
    RunnerStateSnapshotRecord,
    RunnerStateSnapshotTriggerReceipt,
    TrainingCycle,
    TrainingBlock,
    UserAccount,
    WorkoutLog,
)
from planner_core.enums import BlockType, WorkoutMainTypeNormalized, WorkoutStatusNormalized
from server.agent.enums import AgentIntent, AgentRiskLevel, AgentRunStatus, AgentToolStatus
from server.agent.gateway import MockAgentLLMGateway
from server.agent.orchestrator import GaitLogicCoachAgent
from server.agent.schemas import AgentContext, AgentModelOutput, AgentRequest
from server.agent.tools.dependencies import CoachAgentToolDependencies
from server.agent.tools.factory import build_coach_agent_tool_registry
from server.agent.training_context_builder import AgentTrainingContextBuilder
from tests.agent_tool_fakes import NOW


@compiles(BigInteger, "sqlite")
def _compile_big_integer_as_integer(_type, _compiler, **_kwargs):
    return "INTEGER"


def make_database(url="sqlite:///:memory:"):
    engine = create_engine(url, future=True)
    mysql_only_defaults = []
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if column.server_default is not None and "ON UPDATE" in str(column.server_default.arg):
                mysql_only_defaults.append((column, column.server_default))
                column.server_default = DefaultClause(text("CURRENT_TIMESTAMP"))
    try:
        Base.metadata.create_all(engine)
    finally:
        for column, default in mysql_only_defaults:
            column.server_default = default
    factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)
    with factory() as db:
        db.add_all(
            [
                UserAccount(id=901, username="fictional-a", password_hash="x", status="active"),
                UserAccount(id=902, username="fictional-b", password_hash="x", status="active"),
                WorkoutLog(
                    id=9101, user_id=901, activity_date=date(2026, 7, 21),
                    status_normalized=WorkoutStatusNormalized.completed_normal,
                    actual_distance_km=8, actual_duration_seconds=3000, rpe=4,
                    workout_type="easy", source_type="garmin", is_unplanned=True,
                ),
                WorkoutLog(
                    id=9102, user_id=902, activity_date=date(2026, 7, 21),
                    status_normalized=WorkoutStatusNormalized.completed_normal,
                    actual_distance_km=42, actual_duration_seconds=12000, rpe=8,
                    workout_type="long_run", source_type="manual", is_unplanned=True,
                ),
            ]
        )
        db.commit()
    return engine, factory


def agent_context(user_id: int, intent: AgentIntent) -> AgentContext:
    request = AgentRequest(user_id=user_id, message="fictional", intent=intent)
    return AgentContext(request_id=request.request_id, user_id=user_id, intent=intent, current_time=NOW, timezone="Asia/Shanghai")


def test_two_users_are_isolated_and_tool_chain_issues_only_selects() -> None:
    engine, factory = make_database()
    writes: list[str] = []

    @event.listens_for(engine, "before_cursor_execute")
    def reject_writes(_conn, _cursor, statement, _parameters, _context, _executemany):
        verb = statement.lstrip().split(None, 1)[0].upper()
        if verb in {"INSERT", "UPDATE", "DELETE"}:
            writes.append(statement)
            raise AssertionError("read-only agent tool attempted a database write")

    with factory() as db:
        registry = build_coach_agent_tool_registry(CoachAgentToolDependencies.from_session(db))
        first = registry.invoke("get_recent_training", {"days": 7, "limit": 20}, agent_context(901, AgentIntent.WEEKLY_REVIEW))
        second = registry.invoke("get_recent_training", {"days": 7, "limit": 20}, agent_context(902, AgentIntent.WEEKLY_REVIEW))
        assert first.status == second.status == AgentToolStatus.SUCCEEDED
        assert first.data["items"][0]["record_ref"] == "workout_log:9101"
        assert second.data["items"][0]["record_ref"] == "workout_log:9102"
        repeated = registry.invoke("get_recent_training", {"days": 7, "limit": 20}, agent_context(901, AgentIntent.WEEKLY_REVIEW))
        assert repeated.data["items"][0]["record_ref"] == first.data["items"][0]["record_ref"]
        assert first.data["summary"]["total_distance_km"] == 8.0
        assert second.data["summary"]["total_distance_km"] == 42.0
        assert "user_id" not in str(first.data)
    assert writes == []


def test_readonly_tools_preserve_key_table_counts() -> None:
    engine, factory = make_database()
    models = [TrainingCycle, PlannedWorkout, WorkoutLog, RunnerStateSnapshotRecord, RunnerStateSnapshotTriggerReceipt, ExternalSyncJob]
    with factory() as db:
        before = {model.__tablename__: db.scalar(select(func.count()).select_from(model)) for model in models}
        registry = build_coach_agent_tool_registry(CoachAgentToolDependencies.from_session(db))
        for name, args in (
            ("get_recent_training", {"days": 7, "limit": 20}),
            ("get_training_data_quality", {"window_days": 14}),
            ("get_today_workout", {}),
            ("get_current_training_cycle", {}),
            ("get_runner_state_history", {"limit": 7}),
        ):
            result = registry.invoke(name, args, agent_context(901, AgentIntent.WEEKLY_REVIEW))
            assert result.status in {AgentToolStatus.SUCCEEDED, AgentToolStatus.NOT_ALLOWED}
        after = {model.__tablename__: db.scalar(select(func.count()).select_from(model)) for model in models}
    assert before == after


def test_daily_rule_evaluation_readonly_path_does_not_persist() -> None:
    engine, factory = make_database()
    writes: list[str] = []

    @event.listens_for(engine, "before_cursor_execute")
    def capture_writes(_conn, _cursor, statement, _parameters, _context, _executemany):
        if statement.lstrip().split(None, 1)[0].upper() in {"INSERT", "UPDATE", "DELETE"}:
            writes.append(statement)

    with factory() as db:
        registry = build_coach_agent_tool_registry(CoachAgentToolDependencies.from_session(db))
        result = registry.invoke(
            "evaluate_today_workout",
            {},
            agent_context(901, AgentIntent.TODAY_RECOMMENDATION),
        )
        assert result.status == AgentToolStatus.SUCCEEDED
    assert writes == []


def test_orchestrator_uses_preloaded_context_without_real_provider() -> None:
    _engine, factory = make_database()
    with factory() as db:
        registry = build_coach_agent_tool_registry(CoachAgentToolDependencies.from_session(db))
        builder = AgentTrainingContextBuilder(registry=registry, clock=lambda: NOW)
        gateway = MockAgentLLMGateway(
            AgentModelOutput(
                intent=AgentIntent.EXPLAIN_RUNNER_STATE,
                answer="Fictional deterministic explanation.",
                risk_level=AgentRiskLevel.UNKNOWN,
            )
        )
        agent = GaitLogicCoachAgent(gateway=gateway, registry=registry, context_builder=builder)
        response = agent.run(
            AgentRequest(user_id=901, message="Explain the fictional state", intent=AgentIntent.EXPLAIN_RUNNER_STATE)
        )
        assert response.status == AgentRunStatus.SUCCEEDED
        assert gateway.call_count == 1
        assert agent.last_context is not None
        assert agent.last_context.runner_state is not None


def test_recent_training_uses_actual_date_and_excludes_unstarted_plan_logs() -> None:
    _engine, factory = make_database()
    with factory() as db:
        cycle = TrainingCycle(user_id=901, name="synthetic cycle", start_date=date(2026, 7, 1), end_date=date(2026, 7, 31))
        db.add(cycle)
        db.flush()
        block = TrainingBlock(
            user_id=901, cycle_id=cycle.id, block_name="synthetic week",
            block_type=BlockType.week, sort_order=1,
            start_date=date(2026, 7, 20), end_date=date(2026, 7, 26),
        )
        db.add(block)
        db.flush()
        completed_plan = PlannedWorkout(
            user_id=901, cycle_id=cycle.id, block_id=block.id,
            workout_date=date(2026, 7, 20), session_index=1,
            planned_content="synthetic quality session", sort_order=1,
            main_type_normalized=WorkoutMainTypeNormalized.tempo,
        )
        unstarted_plan = PlannedWorkout(
            user_id=901, cycle_id=cycle.id, block_id=block.id,
            workout_date=date(2026, 7, 22), session_index=1,
            planned_content="synthetic easy session", sort_order=2,
            main_type_normalized=WorkoutMainTypeNormalized.easy,
        )
        db.add_all([completed_plan, unstarted_plan])
        db.flush()
        db.add_all([
            WorkoutLog(
                user_id=901, cycle_id=cycle.id, planned_workout_id=completed_plan.id,
                activity_date=date(2026, 7, 21), status_normalized=WorkoutStatusNormalized.completed_normal,
                actual_distance_km=10, workout_type="tempo", source_type="garmin_sync",
            ),
            WorkoutLog(
                user_id=901, cycle_id=cycle.id, planned_workout_id=unstarted_plan.id,
                activity_date=date(2026, 7, 22), status_normalized=WorkoutStatusNormalized.not_started,
                workout_type="easy", source_type="manual",
            ),
        ])
        db.commit()

        registry = build_coach_agent_tool_registry(CoachAgentToolDependencies.from_session(db))
        result = registry.invoke(
            "get_recent_training",
            {"start_date": "2026-07-20", "end_date": "2026-07-22", "limit": 20},
            agent_context(901, AgentIntent.PERSONAL_TRAINING_ANALYSIS),
        )

        assert result.status == AgentToolStatus.SUCCEEDED
        matching = [item for item in result.data["items"] if item["distance_km"] == 10.0]
        assert matching[0]["date"] == "2026-07-21"
        assert matching[0]["planned_date"] == "2026-07-20"
        assert matching[0]["association_status"] == "MATCHED_CROSS_DATE"
        assert result.data["summary"]["planned_sessions_due"] == 2
        assert result.data["summary"]["completed_planned_sessions"] == 1
        assert result.data["summary"]["completion_rate"] == 0.5


def test_recent_review_candidates_include_earlier_sessions_beyond_the_visible_page():
    _engine, factory = make_database()
    with factory() as db:
        cycle = TrainingCycle(user_id=901, name="synthetic cycle",
                              start_date=date(2026, 6, 1), end_date=date(2026, 6, 30))
        db.add(cycle)
        db.flush()
        for day in range(1, 23):
            db.add(WorkoutLog(
                user_id=901, cycle_id=cycle.id, activity_date=date(2026, 6, day),
                status_normalized=WorkoutStatusNormalized.completed_normal,
                actual_distance_km=24 if day == 1 else 5, workout_type="easy", source_type="manual",
            ))
        db.commit()
        registry = build_coach_agent_tool_registry(CoachAgentToolDependencies.from_session(db))
        result = registry.invoke("get_recent_training",
            {"start_date": "2026-06-01", "end_date": "2026-06-22", "limit": 20},
            agent_context(901, AgentIntent.PERSONAL_TRAINING_ANALYSIS))
        assert result.status == AgentToolStatus.SUCCEEDED
        assert len(result.data["items"]) == 20
        assert result.data["summary"]["total_sessions"] == 22
        assert result.data["summary"]["total_distance_km"] == 129
        assert all(row["date"] != "2026-06-01" for row in result.data["items"])
        assert result.data["review_candidates"][0]["date"] == "2026-06-01"


def test_actual_intensity_is_independent_of_plan_type(monkeypatch):
    from server.services.runner_intelligence_service import runner_intelligence

    _engine, factory = make_database()
    with factory() as db:
        cycle = TrainingCycle(user_id=901, name="synthetic cycle", start_date=date(2026, 7, 1), end_date=date(2026, 7, 31))
        db.add(cycle)
        db.flush()
        block = TrainingBlock(
            user_id=901, cycle_id=cycle.id, block_name="synthetic week",
            block_type=BlockType.week, sort_order=1,
            start_date=date(2026, 7, 20), end_date=date(2026, 7, 26),
        )
        db.add(block)
        db.flush()
        plan = PlannedWorkout(
            user_id=901, cycle_id=cycle.id, block_id=block.id,
            workout_date=date(2026, 7, 20), session_index=1,
            planned_content="synthetic session", sort_order=1,
            main_type_normalized=WorkoutMainTypeNormalized.easy,
        )
        db.add(plan)
        db.flush()
        log = db.get(WorkoutLog, 9101)
        log.planned_workout_id = plan.id
        log.source_type = "garmin_sync"
        log.workout_type = "tempo"  # A legacy synced label without actual-type provenance.
        db.commit()

        deps = CoachAgentToolDependencies.from_session(db)
        monkeypatch.setattr(
            CoachAgentToolDependencies, "current_runner_state",
            lambda self, user_id: self.runner_state_service.get_current_for_user_id(user_id, generated_at=NOW),
        )
        registry = build_coach_agent_tool_registry(deps)

        def read():
            snapshot = deps.current_runner_state(901)
            coach = registry.invoke("get_runner_state", {}, agent_context(901, AgentIntent.EXPLAIN_RUNNER_STATE))
            assert coach.status == AgentToolStatus.SUCCEEDED
            mcp = runner_intelligence(db, 901, as_of=NOW.date()).dimensions["intensity_load"]
            return snapshot, coach.data, mcp.facts

        for plan_type in (WorkoutMainTypeNormalized.easy, WorkoutMainTypeNormalized.interval_speed):
            plan.main_type_normalized = plan_type
            db.commit()
            snapshot, coach, mcp = read()
            assert snapshot.recent_training.distance_7d_km == coach["metrics"]["distance_7d_km"] == 8
            assert snapshot.recent_training.duration_7d_minutes == 50
            assert snapshot.derived_metrics.high_intensity_sessions_7d == 0
            assert snapshot.intensity.hard_distance_7d_km is None
            assert snapshot.intensity.quality_sessions_7d == snapshot.intensity.quality_sessions_28d == 0
            assert coach["metrics"]["quality_sessions_7d"] == 0
            assert coach["metrics"]["hard_distance_ratio_7d"] is None
            assert coach["metrics"]["days_since_last_quality_session"] is None
            assert "intensity_classification" in coach["data_quality"]["missing_fields"]
            assert mcp["actual_type_counts"] == {}
            assert mcp["classification_coverage"]["unclassified_sessions"] == 1

        # Actual classification wins even if the original plan was easy.
        plan.main_type_normalized = WorkoutMainTypeNormalized.easy
        log.field_sources_json = {"workout_type": "manual"}
        db.commit()
        snapshot, coach, mcp = read()
        assert snapshot.derived_metrics.high_intensity_sessions_7d == 1
        assert snapshot.intensity.hard_distance_7d_km == 8
        assert coach["metrics"]["quality_sessions_7d"] == 1
        assert coach["metrics"]["hard_distance_ratio_7d"] == 1
        assert coach["metrics"]["days_since_last_quality_session"] == 1
        assert mcp["actual_type_counts"] == {"tempo": 1}
