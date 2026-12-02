"""Add the user-specific MCP policy without rewriting accounts or plans."""
from sqlalchemy import inspect

from planner_core.database.models import TrainingPlanWritePolicy


def upgrade(connection):
    if connection.dialect.name != "mysql":
        raise RuntimeError("Plan write policy upgrade requires MySQL.")
    TrainingPlanWritePolicy.__table__.create(connection, checkfirst=True)


def downgrade(connection):
    if connection.dialect.name != "mysql":
        raise RuntimeError("Plan write policy downgrade requires MySQL.")
    table = TrainingPlanWritePolicy.__table__
    if inspect(connection).has_table(table.name):
        if connection.execute(table.select().limit(1)).first():
            raise RuntimeError("PLAN_WRITE_POLICIES_EXIST: preserve permissions and keep MCP write disabled during rollback")
        table.drop(connection)


if __name__ == "__main__":
    from planner_core.database.session import engine

    with engine.begin() as connection:
        upgrade(connection)
