"""Install opt-in Gilo automation preferences without rewriting existing data."""
from planner_core.database.models import GiloAutomationPreference


def upgrade(connection):
    if connection.dialect.name != "mysql":
        raise RuntimeError("Gilo automation upgrade requires MySQL.")
    GiloAutomationPreference.__table__.create(connection, checkfirst=True)


if __name__ == "__main__":
    from planner_core.database.session import engine

    with engine.begin() as connection:
        upgrade(connection)
