"""Real disposable-MySQL parallel reads and owner isolation."""
import os
from datetime import datetime, time
from zoneinfo import ZoneInfo
from threading import Barrier, Lock, get_ident
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from planner_core.database.models import Base, UserAccount, WorkoutLog
from planner_core.enums import WorkoutStatusNormalized
from server.agent.capabilities import execution_context_scope
from server.agent.enums import AgentIntent, AgentToolStatus
from server.agent.preload_scheduler import execute_independent_batch
from server.agent.schemas import AgentContext
from server.agent.tools.dependencies import CoachAgentToolDependencies
from server.agent.tools.factory import build_coach_agent_tool_registry
from server.services.weekly_review_stats_service import local_today

pytestmark = pytest.mark.mysql_integration


def test_real_mysql_parallel_fact_reads_match_serial_and_keep_sessions_isolated():
    raw=os.getenv("GAITLOGIC_EXECUTION_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Dedicated isolated MySQL URL absent")
    url=make_url(raw)
    assert url.get_backend_name()=="mysql" and url.host=="127.0.0.1"
    assert (url.database or "").startswith("gaitlogic_test_execution_")
    engine=create_engine(url)
    Base.metadata.create_all(engine)
    ids=[]
    day=local_today()
    try:
        with Session(engine) as db:
            users=[UserAccount(username="exec-test-"+uuid4().hex,password_hash="synthetic",status="active") for _ in range(2)]
            db.add_all(users)
            db.flush()
            ids=[user.id for user in users]
            for user_id,distance in zip(ids,(8,23),strict=True):
                db.add(WorkoutLog(user_id=user_id,activity_date=day,workout_type="easy",is_unplanned=True,
                    status_normalized=WorkoutStatusNormalized.completed_normal,source_type="manual",
                    actual_distance_km=distance,actual_duration_seconds=3600))
            db.commit()
        def deny_writes(_conn,_cursor,statement,*_args):
            assert statement.lstrip().split()[0].upper() not in {"INSERT","UPDATE","DELETE","ALTER","CREATE","DROP"}
        event.listen(engine,"before_cursor_execute",deny_writes)
        try:
            preloads=[("get_recent_training",{"days":7}),("get_training_data_quality",{"window_days":7})]
            with Session(engine) as main:
                parent=build_coach_agent_tool_registry(CoachAgentToolDependencies.from_session(main))
                for user_id,expected in zip(ids,(8,23),strict=True):
                    context=AgentContext(user_id=user_id,request_id=uuid4(),intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS,
                        timezone="Asia/Shanghai",current_time=datetime.combine(day,time(12),tzinfo=ZoneInfo('Asia/Shanghai')))
                    serial=[parent.invoke(name,args,context) for name,args in preloads]
                    barrier=Barrier(2)
                    session_ids=[]
                    thread_ids=[]
                    lock=Lock()
                    def reader(name,args,context):
                        with Session(engine) as db:
                            with lock:
                                session_ids.append(id(db))
                                thread_ids.append(get_ident())
                            barrier.wait(timeout=5)
                            registry=build_coach_agent_tool_registry(CoachAgentToolDependencies.from_session(db))
                            return registry.invoke(name,args,context)
                    with execution_context_scope():
                        batch=execute_independent_batch(preloads,registry=parent,context=context,
                            read_in_session=reader,workers=2)
                    parallel=[result for result,_ in batch]
                    assert len(set(session_ids))==len(set(thread_ids))==2
                    assert id(main) not in session_ids
                    assert all(result.status==AgentToolStatus.SUCCEEDED for result in parallel+serial)
                    assert parallel[0].data["summary"]["total_distance_km"]==expected
                    assert [item.data for item in parallel]==[item.data for item in serial]
        finally:
            event.remove(engine,"before_cursor_execute",deny_writes)
    finally:
        with Session(engine) as db:
            if ids:
                db.execute(delete(WorkoutLog).where(WorkoutLog.user_id.in_(ids)))
                db.execute(delete(UserAccount).where(UserAccount.id.in_(ids)))
                db.commit()
        engine.dispose()
