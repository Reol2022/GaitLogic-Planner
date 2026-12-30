"""Add resumable AI Plan worker leases to an existing MySQL schema."""
from pathlib import Path
import sys

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def upgrade(connection: Connection) -> None:
    if connection.dialect.name != "mysql":
        raise RuntimeError("AI Plan job leases require MySQL.")
    columns = {column["name"] for column in inspect(connection).get_columns("ai_plan_job")}
    additions = {
        "async_attempts": "INT NULL",
        "lease_token": "VARCHAR(32) NULL",
        "lease_until": "DATETIME NULL",
    }
    clauses = [
        f"ADD COLUMN `{name}` {definition}"
        for name, definition in additions.items()
        if name not in columns
    ]
    indexes = {index["name"] for index in inspect(connection).get_indexes("ai_plan_job")}
    if "ix_ai_plan_job_status_lease" not in indexes:
        clauses.append("ADD INDEX ix_ai_plan_job_status_lease (`status`, `lease_until`)")
    if clauses:
        connection.execute(text("ALTER TABLE `ai_plan_job` " + ", ".join(clauses)))


if __name__ == "__main__":
    from planner_core.database.session import engine

    with engine.begin() as connection:
        upgrade(connection)
    print("AI Plan job lease schema is ready.")
