"""Optional real, disposable MySQL fixture; deliberately refuses shared schemas."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, inspect, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from planner_core.database.models import RunnerMemory, UserAccount
from scripts.upgrade_runner_memory import upgrade
from server.domain.runner_memory import MemoryInput
from server.services.runner_memory import MemoryConflict, context_memory, decide, erase, propose, set_enabled

pytestmark = pytest.mark.mysql_integration
DAY = date(2026, 12, 1)


@pytest.fixture
def mysql():
    raw = os.environ.get("GAITLOGIC_RUNNER_MEMORY_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("explicit isolated runner memory MySQL URL is absent")
    url = make_url(raw)
    assert url.get_backend_name() == "mysql" and url.host == "127.0.0.1" and url.port in {3307, 33307}
    assert (url.database or "").startswith("gaitlogic_test_memory") and not url.query
    if url.port == 33307:
        assert url.database == "gaitlogic_test_memory_v211"
    engine = create_engine(url)
    user_id = other_id = None
    try:
        with engine.begin() as connection:
            UserAccount.__table__.create(connection, checkfirst=True)
            upgrade(connection)
            upgrade(connection)
        with Session(engine) as db:
            users = [UserAccount(username="memory_test_" + uuid4().hex, password_hash="not-a-real-password") for _ in range(2)]
            db.add_all(users)
            db.commit()
            user_id, other_id = [user.id for user in users]
            set_enabled(db, user_id, True)
            set_enabled(db, other_id, True)
        yield engine, user_id, other_id
    finally:
        if user_id is not None:
            with engine.begin() as connection:
                connection.execute(delete(UserAccount).where(UserAccount.id.in_([user_id, other_id])))
        engine.dispose()


def test_mysql_idempotent_upgrade_and_concurrent_confirmation(mysql):
    engine, owner, other = mysql
    meta = inspect(engine)
    assert any(item["name"] == "uq_runner_memory_version" for item in meta.get_unique_constraints("runner_memory"))
    assert any(item["referred_table"] == "user_account" for item in meta.get_foreign_keys("runner_memory"))

    def add(value, barrier=None):
        with Session(engine) as db:
            data = MemoryInput(kind="REST_DAY", value=value)
            if barrier:
                barrier.wait(timeout=5)
            return propose(db, owner, data, DAY, source="user_structured").id

    barrier = Barrier(2)
    with ThreadPoolExecutor(2) as workers:
        ids = list(workers.map(lambda value: add(value, barrier), ("FRI", "FRI")))
    assert ids[0] == ids[1]
    with Session(engine) as db:
        decide(db, owner, ids[0], True, DAY)
        assert not context_memory(db, other, DAY, ("REST_DAY",))
    revisions = [add("MON"), add("TUE")]
    barrier = Barrier(2)

    def approve(id):
        with Session(engine) as db:
            barrier.wait(timeout=5)
            try:
                decide(db, owner, id, True, DAY)
            except MemoryConflict:
                return "conflict"
            return "confirmed"

    with ThreadPoolExecutor(2) as workers:
        assert sorted(workers.map(approve, revisions)) == ["confirmed", "conflict"]
    with Session(engine) as db:
        assert len(list(db.scalars(select(RunnerMemory).where(RunnerMemory.user_id == owner,
                                                             RunnerMemory.status == "active")))) == 1
        erase(db, owner)
        assert not context_memory(db, owner, DAY, ("REST_DAY",))


def test_mysql_opt_out_prevents_confirming_pending_memory(mysql):
    engine, owner, _ = mysql
    with Session(engine) as db:
        pending = propose(db, owner, MemoryInput(kind="ANSWER_DETAIL", value="BRIEF"), DAY, source="user_structured").id
    with Session(engine) as db:
        set_enabled(db, owner, False)
    with Session(engine) as db:
        with pytest.raises(PermissionError):
            decide(db, owner, pending, True, DAY)
        db.rollback()
        erase(db, owner)
        assert db.get(RunnerMemory, pending) is None


@pytest.mark.parametrize("action", ["erase", "disable"])
def test_mysql_concurrent_confirmation_and_privacy_control(mysql, action):
    engine, owner, _ = mysql
    with Session(engine) as db:
        pending = propose(db, owner, MemoryInput(kind="ANSWER_DETAIL", value="BRIEF"), DAY, source="user_structured").id
    barrier = Barrier(2)

    def confirm():
        with Session(engine) as db:
            barrier.wait(timeout=5)
            try:
                decide(db, owner, pending, True, DAY)
            except (LookupError, PermissionError):
                db.rollback()

    def privacy():
        with Session(engine) as db:
            barrier.wait(timeout=5)
            if action == "erase":
                erase(db, owner)
            else:
                set_enabled(db, owner, False)

    with ThreadPoolExecutor(2) as workers:
        jobs = [workers.submit(fn) for fn in (confirm, privacy)]
        for job in jobs:
            job.result(timeout=10)
    with Session(engine) as db:
        assert not context_memory(db, owner, DAY, ("ANSWER_DETAIL",))
        if action == "erase":
            assert db.get(RunnerMemory, pending) is None
