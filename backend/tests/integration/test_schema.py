from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Camera, CrossingEvent, Role, User, VirtualLine
from app.db.session import create_database_engine


@pytest.fixture()
def engine():
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


def test_initial_schema_contains_all_required_tables(engine):
    table_names = set(inspect(engine).get_table_names())

    assert {
        "cameras",
        "virtual_lines",
        "crossing_events",
        "users",
        "roles",
        "audit_logs",
    }.issubset(table_names)


def test_camera_line_event_and_user_role_records_can_be_persisted(engine):
    timestamp = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    camera = Camera(
        name="Entrance",
        source_uri_ciphertext=b"encrypted-uri",
        source_display="rtsp://camera.local/stream",
        is_active=True,
    )
    role = Role(name="viewer", description="Read-only access")
    user = User(username="viewer1", password_hash="scrypt-hash", role=role)
    line = VirtualLine(
        camera=camera,
        name="Entrance line",
        x1_normalized=0.1,
        y1_normalized=0.5,
        x2_normalized=0.9,
        y2_normalized=0.5,
        enabled_directions=["a_to_b"],
        dead_band_px=3.0,
        confirmation_observations=2,
        cooldown_seconds=1.0,
        is_active=True,
    )
    event = CrossingEvent(
        camera=camera,
        line=line,
        camera_session_id=uuid4(),
        track_id=11,
        direction="a_to_b",
        crossed_at=timestamp,
        confirmed_at=timestamp,
        confidence=0.94,
    )

    with Session(engine) as session:
        session.add_all([camera, role, user, line, event])
        session.commit()
        session.refresh(event)

        assert event.event_id is not None
        assert event.camera_id == camera.id
        assert event.line_id == line.id
        assert event.confirmed_at == timestamp
        assert user.role.name == "viewer"


def test_line_coordinates_are_constrained_to_normalized_frame(engine):
    camera = Camera(
        name="Entrance",
        source_uri_ciphertext=b"encrypted-uri",
        source_display="rtsp://camera.local/stream",
        is_active=True,
    )
    invalid_line = VirtualLine(
        camera=camera,
        name="Invalid line",
        x1_normalized=-0.1,
        y1_normalized=0.5,
        x2_normalized=0.9,
        y2_normalized=0.5,
        enabled_directions=["a_to_b"],
        dead_band_px=3.0,
        confirmation_observations=2,
        cooldown_seconds=1.0,
        is_active=True,
    )

    with Session(engine) as session:
        session.add(invalid_line)
        with pytest.raises(IntegrityError):
            session.commit()


def test_duplicate_event_id_is_rejected(engine):
    timestamp = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    camera = Camera(
        name="Entrance",
        source_uri_ciphertext=b"encrypted-uri",
        source_display="rtsp://camera.local/stream",
        is_active=True,
    )
    line = VirtualLine(
        camera=camera,
        name="Entrance line",
        x1_normalized=0.1,
        y1_normalized=0.5,
        x2_normalized=0.9,
        y2_normalized=0.5,
        enabled_directions=["a_to_b"],
        dead_band_px=3.0,
        confirmation_observations=2,
        cooldown_seconds=1.0,
        is_active=True,
    )
    event_id = uuid4()

    with Session(engine) as session:
        session.add(camera)
        session.flush()
        session.add(line)
        session.flush()
        session.add_all(
            [
                CrossingEvent(
                    event_id=event_id,
                    camera=camera,
                    line=line,
                    camera_session_id=uuid4(),
                    track_id=7,
                    direction="a_to_b",
                    crossed_at=timestamp,
                    confirmed_at=timestamp,
                    confidence=0.9,
                ),
                CrossingEvent(
                    event_id=event_id,
                    camera=camera,
                    line=line,
                    camera_session_id=uuid4(),
                    track_id=7,
                    direction="a_to_b",
                    crossed_at=timestamp,
                    confirmed_at=timestamp,
                    confidence=0.9,
                ),
            ]
        )
        with pytest.raises(IntegrityError):
            session.commit()


def test_alembic_upgrade_and_downgrade_round_trip(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config

    from app.config import get_settings

    database_path = tmp_path / "migration-test.db"
    monkeypatch.setenv("LINECROSSING_DATABASE_URL", f"sqlite:///{database_path}")
    backend_root = Path(__file__).resolve().parents[2]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "alembic"))
    get_settings.cache_clear()

    command.upgrade(config, "head")
    migrated_engine = create_database_engine(f"sqlite:///{database_path}")
    table_names = set(inspect(migrated_engine).get_table_names())
    assert {
        "cameras", "virtual_lines", "crossing_events", "users", "roles", "audit_logs"
    }.issubset(table_names)
    migrated_engine.dispose()

    command.downgrade(config, "base")
    downgraded_engine = create_database_engine(f"sqlite:///{database_path}")
    remaining_tables = set(inspect(downgraded_engine).get_table_names())
    assert not {
        "cameras", "virtual_lines", "crossing_events", "users", "roles", "audit_logs"
    }.intersection(remaining_tables)
    downgraded_engine.dispose()
    get_settings.cache_clear()
