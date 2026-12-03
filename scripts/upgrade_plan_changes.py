"""Install non-destructive phase retirement before deploying the new ORM."""
from sqlalchemy import inspect


def upgrade(connection):
    if connection.dialect.name != "mysql":
        raise RuntimeError("Plan changes upgrade requires MySQL.")
    columns = {column["name"] for column in inspect(connection).get_columns("training_blocks")}
    if "archived" not in columns:
        connection.exec_driver_sql("ALTER TABLE training_blocks ADD COLUMN archived BOOLEAN NOT NULL DEFAULT FALSE")


if __name__ == "__main__":
    from planner_core.database.session import engine

    with engine.begin() as connection:
        upgrade(connection)
