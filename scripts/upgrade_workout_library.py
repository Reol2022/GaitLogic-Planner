"""Install the optional workout library; do not rewrite existing plans."""
from planner_core.database.models import McpExplicitSyncGrant, ScheduledTemplateSource, WorkoutTemplate


def upgrade(connection):
    if connection.dialect.name != 'mysql':
        raise RuntimeError('Workout library upgrade requires MySQL.')
    for model in (WorkoutTemplate, ScheduledTemplateSource, McpExplicitSyncGrant):
        model.__table__.create(connection, checkfirst=True)


if __name__ == '__main__':
    from planner_core.database.session import engine

    with engine.begin() as connection:
        upgrade(connection)
