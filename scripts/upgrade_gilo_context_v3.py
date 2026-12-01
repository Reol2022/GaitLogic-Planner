"""Add the nullable unique default-conversation owner; never merge history."""
from sqlalchemy import inspect, text


def upgrade(connection):
    if connection.dialect.name != "mysql":
        raise RuntimeError("Gilo Context v3 upgrade requires MySQL.")
    from scripts.upgrade_v0167_coach_context_summary import upgrade as upgrade_summary

    upgrade_summary(connection)
    table = "coach_conversations"
    if "default_owner_id" not in {row["name"] for row in inspect(connection).get_columns(table)}:
        connection.execute(text("ALTER TABLE coach_conversations ADD COLUMN default_owner_id BIGINT NULL"))
    if "uq_coach_conversations_default_owner" not in {row["name"] for row in inspect(connection).get_indexes(table)}:
        connection.execute(text("ALTER TABLE coach_conversations ADD CONSTRAINT uq_coach_conversations_default_owner UNIQUE (default_owner_id)"))
    if "ck_coach_conversations_default_owner" not in {row["name"] for row in inspect(connection).get_check_constraints(table)}:
        connection.execute(text("ALTER TABLE coach_conversations ADD CONSTRAINT ck_coach_conversations_default_owner CHECK (default_owner_id IS NULL OR default_owner_id = user_id)"))


if __name__ == "__main__":
    from planner_core.database.session import engine

    with engine.begin() as connection:
        upgrade(connection)
    print("Gilo Context v3 schema upgraded")
