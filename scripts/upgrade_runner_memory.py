"""Add opt-in memory tables; standalone command restricted to an isolated MySQL DB."""

import os

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from planner_core.database.models import RunnerMemory, RunnerMemoryPreference


def upgrade(connection):
    for model in (RunnerMemoryPreference, RunnerMemory):
        model.__table__.create(connection, checkfirst=True)
    columns = {c["name"] for c in inspect(connection).get_columns("runner_memory_preference")}
    if "revision" not in columns:
        connection.execute(text("ALTER TABLE runner_memory_preference ADD COLUMN revision INT NOT NULL DEFAULT 0"))
    columns = {c["name"] for c in inspect(connection).get_columns("runner_memory")}
    if "source_ref" not in columns:
        connection.execute(text("ALTER TABLE runner_memory ADD COLUMN source_ref VARCHAR(80) NULL"))


def main() -> None:
    url = make_url(os.environ["GAITLOGIC_RUNNER_MEMORY_TEST_DATABASE_URL"])
    if (
        url.get_backend_name() != "mysql" or url.host != "127.0.0.1" or url.port != 3307
        or not (url.database or "").startswith("gaitlogic_test_memory")
        or url.query
    ):
        raise SystemExit("Use an isolated MySQL memory test database on 127.0.0.1:3307")
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            upgrade(connection)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
