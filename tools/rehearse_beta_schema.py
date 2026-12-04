"""Synthetic-only migration rehearsal. Never upgrades a production database."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
import re
import sys
from threading import Barrier
from uuid import uuid4

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


def verify(db):
    checks = [
        ("user_account", "username = 'synthetic-beta-runner'"),
        ("coach_conversations", "title = 'synthetic-history' AND context_summary_version = 1"),
        ("coach_messages", "content = 'synthetic-message' AND progress_stage = 'COMPLETED'"),
        ("training_cycles", "name = 'synthetic-cycle'"),
        ("training_blocks", "block_name = 'synthetic-phase'"),
        ("planned_workouts", "planned_content = 'synthetic-workout' AND plan_version = 1"),
        ("training_plan_write_proposals", "request_hash = REPEAT('a',64) AND state = 'PENDING'"),
        ("mcp_oauth_grants", "grant_id = 'synthetic-grant'"),
        ("external_sync_job", "data_scope = 'activities' AND status = 'queued'"),
    ]
    for table, predicate in checks:
        assert db.execute(text(f"SELECT COUNT(*) FROM {table} WHERE {predicate}")).scalar_one() == 1, table
    return len(checks)


def seed(engine, source):
    sys.path.insert(0, str(source))
    from planner_core.database import models as legacy
    with engine.connect() as db:
        assert not set(inspect(db).get_table_names()) - {"workout_templates"}, "target is not empty"
    legacy.Base.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        user = legacy.UserAccount(username="synthetic-beta-runner", password_hash="unused", status="active")
        db.add(user)
        db.flush()
        cycle = legacy.TrainingCycle(user_id=user.id, name="synthetic-cycle", start_date=date(2027, 1, 1),
                                     end_date=date(2027, 2, 1))
        chat = legacy.CoachConversation(user_id=user.id, title="synthetic-history",
                                        context_summary_version=1, context_summary_json={"fictional": True})
        account = legacy.ExternalAccountConnection(user_id=user.id, provider="garmin", status="disconnected")
        db.add_all([cycle, chat, account])
        db.flush()
        block = legacy.TrainingBlock(user_id=user.id, cycle_id=cycle.id, block_name="synthetic-phase", sort_order=1)
        db.add_all([
            block,
            legacy.CoachMessage(conversation_id=chat.id, role="assistant", content="synthetic-message",
                                sequence_no=1, status="completed", progress_stage="COMPLETED"),
            legacy.McpOAuthGrant(user_id=user.id, grant_id="synthetic-grant", client_id="synthetic-client",
                                 resource_uri="https://example.invalid/mcp"),
            legacy.TrainingPlanWriteProposal(user_id=user.id, request_hash="a"*64, content_hash="b"*64,
                                             expires_at=datetime(2027, 2, 1), payload={"synthetic": True}),
            legacy.ExternalSyncJob(user_id=user.id, connection_id=account.id, data_scope="activities",
                                   trigger_source="manual", sync_mode="recent_7d", status="queued"),
        ])
        db.flush()
        db.add(legacy.PlannedWorkout(user_id=user.id, cycle_id=cycle.id, block_id=block.id,
                                     workout_date=date(2027, 1, 3), planned_content="synthetic-workout", sort_order=1))
    with engine.connect() as db:
        print("baseline_synthetic_records_verified", verify(db), "tables", len(inspect(db).get_table_names()))


def verify_old_models(engine, source):
    sys.path.insert(0, str(source))
    from planner_core.database.models import CoachConversation, ExternalSyncJob, PlannedWorkout, TrainingBlock
    from sqlalchemy import select
    with Session(engine) as db:
        for model in (CoachConversation, ExternalSyncJob, PlannedWorkout, TrainingBlock):
            assert db.execute(select(model).limit(1)).scalar_one() is not None
        print("old_release_orm_reads_verified", verify(db.connection()))


def exercise_unique(engine):
    with engine.connect() as db:
        uid = db.execute(text("SELECT id FROM user_account WHERE username = 'synthetic-beta-runner'")).scalar_one()
    gate = Barrier(2, timeout=10)

    def insert_default(_):
        gate.wait()
        try:
            with engine.begin() as db:
                db.execute(text("INSERT INTO coach_conversations(user_id, default_owner_id, public_id, title) "
                                "VALUES (:uid,:uid,:ref,'synthetic-concurrent-default')"),
                           {"uid": uid, "ref": str(uuid4())})
            return True
        except IntegrityError as exc:
            assert exc.orig.args[0] == 1062 and "default_owner" in str(exc.orig)  # synthetic values only
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(insert_default, range(2))) == [False, True]
    print("concurrent_default_owner_unique", "one accepted, one rejected")


def upgrade(engine):
    from planner_core.database.models import Base
    from scripts.upgrade_plan_changes import upgrade as phase
    from scripts.upgrade_workout_library import upgrade as library
    from scripts.upgrade_plan_write_policy import upgrade as policy
    with engine.begin() as db:
        verify(db)
        before = set(inspect(db).get_table_names())
    for _ in range(2):
        with engine.begin() as db:
            policy(db)
            library(db)
            phase(db)
            assert verify(db) == 9
            inspector = inspect(db)
            present = set(inspector.get_table_names())
            missing = [(t.name, c.name) for t in Base.metadata.sorted_tables for c in t.columns
                       if t.name not in present or c.name not in {x["name"] for x in inspector.get_columns(t.name)}]
            assert not missing, missing
            assert db.execute(text("SELECT archived FROM training_blocks")).scalar_one() == 0
            assert {"uq_coach_conversations_default_owner"} <= {
                i["name"] for i in inspector.get_unique_constraints("coach_conversations")}
    print("upgrade_two_runs_verified", "new_tables", sorted(present - before), "rows_unchanged", 9)
    exercise_unique(engine)


def interrupt(engine):
    from planner_core.database.models import UserAccount
    from scripts.upgrade_workout_library import upgrade as library
    from sqlalchemy.exc import DBAPIError
    with engine.connect() as db:
        assert not inspect(db).get_table_names(), "target is not empty"
    with engine.begin() as db:
        UserAccount.__table__.create(db)
    try:
        with engine.begin() as db:
            library(db)
    except DBAPIError as exc:
        assert exc.orig.args[0] == 1824
        with engine.connect() as db:
            assert set(inspect(db).get_table_names()) == {"user_account", "workout_templates"}
        print("ddl_interruption_reproduced", "first table persisted; prerequisites missing; do not enable application")
    else:
        raise AssertionError("expected missing foreign-key prerequisites")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("seed", "upgrade", "old-read", "interrupt"))
    parser.add_argument("schema")
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"gaitlogic_test_beta_[a-z0-9_]{6,40}", args.schema):
        parser.error("A disposable beta schema name is required")
    sys.path.append(str(args.source.resolve()))
    engine = create_engine(URL.create("mysql+pymysql", username="root", host="127.0.0.1", port=33307,
                                      database=args.schema), hide_parameters=True)
    try:
        with engine.connect() as db:
            datadir = db.exec_driver_sql("SELECT @@datadir").scalar_one().replace("\\", "/").lower()
            assert "/temp/gaitlogic-plan-v11-" in datadir and datadir.endswith("/data/"), "unrecognized test server"
        if args.action in {"seed", "old-read"}:
            (seed if args.action == "seed" else verify_old_models)(engine, args.source.resolve())
        else:
            (upgrade if args.action == "upgrade" else interrupt)(engine)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
