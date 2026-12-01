"""Add nullable structured workout columns; never rewrites existing plans."""
from sqlalchemy import inspect, text


def upgrade(connection):
    if connection.dialect.name != "mysql":
        raise RuntimeError("Structured workout upgrade requires MySQL.")
    columns = {item["name"] for item in inspect(connection).get_columns("planned_workouts")}
    if "structured_workout" not in columns:
        connection.execute(text("ALTER TABLE planned_workouts ADD COLUMN structured_workout JSON NULL"))
    if "workout_schema_version" not in columns:
        connection.execute(text("ALTER TABLE planned_workouts ADD COLUMN workout_schema_version INTEGER NULL"))
    from planner_core.database.models import TrainingPlanWriteProposal
    TrainingPlanWriteProposal.__table__.create(connection, checkfirst=True)


def downgrade(connection):
    """Refuse destructive downgrade while structured data remains."""
    if connection.dialect.name != "mysql":
        raise RuntimeError("Structured workout downgrade requires MySQL.")
    from planner_core.database.models import TrainingPlanWriteProposal
    proposal_table = TrainingPlanWriteProposal.__table__
    has_proposals = inspect(connection).has_table(proposal_table.name)
    if has_proposals and connection.execute(proposal_table.select().limit(1)).first():
        raise RuntimeError("PLAN_WRITE_PROPOSALS_EXIST: preserve the approval and execution records before downgrade")
    columns = {item["name"] for item in inspect(connection).get_columns("planned_workouts")}
    present = columns & {"structured_workout", "workout_schema_version"}
    checks = " OR ".join(f"{column} IS NOT NULL" for column in sorted(present))
    if present and connection.execute(text(f"SELECT 1 FROM planned_workouts WHERE {checks} LIMIT 1")).first():
        raise RuntimeError("STRUCTURED_WORKOUT_DATA_EXISTS: export and explicitly preserve data before downgrade")
    for column in sorted(present):
        connection.execute(text(f"ALTER TABLE planned_workouts DROP COLUMN {column}"))
    if has_proposals:
        proposal_table.drop(connection)


if __name__ == "__main__":
    from planner_core.database.session import engine
    with engine.begin() as connection:
        upgrade(connection)
