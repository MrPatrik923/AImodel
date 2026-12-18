from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.db.base import Base
from app.db.models import CrossingEvent, VirtualLine


def test_initial_schema_upgrade_and_downgrade(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'migration.db'}"
    from app.config import Settings

    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")

    from app.db.session import create_database_engine

    engine = create_database_engine(database_url)
    tables = set(inspect(engine).get_table_names())
    assert {
        "cameras", "virtual_lines", "crossing_events", "users", "roles", "audit_logs",
        "alembic_version",
    } <= tables
    assert "event_id" in {column["name"] for column in inspect(engine).get_columns("crossing_events")}
    engine.dispose()

    command.downgrade(config, "base")
    engine = create_database_engine(database_url)
    tables_after = set(inspect(engine).get_table_names())
    assert "cameras" not in tables_after
    assert "crossing_events" not in tables_after
    engine.dispose()
