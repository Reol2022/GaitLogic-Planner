"""Same fixture on SQLite and an explicitly isolated loopback MySQL schema."""
from datetime import date, time, timedelta

import pytest
from sqlalchemy import select

from planner_core.database.models import UserAccount, WorkoutLog
from planner_core.enums import WorkoutStatusNormalized
from server.mcp.errors import McpErrorCode, McpSafeError
from server.mcp.facts_v2 import read_training
from tests.test_mcp_training_plan_write import lab  # noqa: F401


def test_snapshot_ties_scope_and_mutations(lab):
    _, factory, _, _, owner, _, _ = lab
    end = date(2026, 7, 22)
    start = end - timedelta(days=6)

    def row(uid):
        return WorkoutLog(user_id=uid, activity_date=end, start_time=time(9), actual_distance_km=5,
                          status_normalized=WorkoutStatusNormalized.completed_normal, is_unplanned=True)

    with factory.begin() as db:
        other = db.scalar(select(UserAccount.id).where(UserAccount.id != owner))
        stored = [row(owner) for _ in range(5)]
        db.add_all(stored + [row(other)])
        db.flush()
        ids = [r.id for r in stored]

    def read(cursor=None, *, uid=owner, limit=2):
        with factory() as db:
            return read_training(db, uid, start_date=start, end_date=end, limit=limit, cursor=cursor)

    first = read()
    middle = read(first.next_cursor)
    last = read(middle.next_cursor)
    assert [i.record_ref for p in (first, middle, last) for i in p.items] == [f'workout_log:{i}' for i in reversed(ids)]
    assert first.summary == middle.summary == last.summary and last.summary.total_distance_km == 25
    assert last.next_cursor is None
    for invalid in (lambda: read(first.next_cursor, uid=other), lambda: read(first.next_cursor, limit=3)):
        with pytest.raises(McpSafeError) as exc:
            invalid()
        assert exc.value.code == McpErrorCode.INVALID_ARGUMENT

    for mutate in (lambda db: db.add(row(owner)), lambda db: db.delete(db.get(WorkoutLog, ids[0])),
                   lambda db: setattr(db.get(WorkoutLog, ids[1]), 'actual_distance_km', 6)):
        cursor = read().next_cursor
        with factory.begin() as db:
            mutate(db)
        with pytest.raises(McpSafeError) as exc:
            read(cursor)
        assert exc.value.code == McpErrorCode.CURSOR_STALE
