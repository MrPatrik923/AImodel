from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import create_database_engine
from app.repositories.cameras import CameraRepository
from app.repositories.events import EventRepository
from app.repositories.lines import VirtualLineRepository
from linecrossing.domain import CrossingDirection, CrossingEvent


def setup_db():
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def test_camera_line_and_event_repository_persists_idempotent_event():
    engine = setup_db()
    now = datetime.now(UTC)
    with Session(engine) as session:
        camera = CameraRepository(session).create(
            name="Entrance", source_uri_ciphertext=b"ciphertext",
            source_display="rtsp://camera.local/live",
        )
        line = VirtualLineRepository(session).create(
            camera_id=camera.id, name="Door",
            start=(0.1, 0.5), end=(0.9, 0.5),
            enabled_directions=[CrossingDirection.A_TO_B],
            dead_band_px=3.0, confirmation_observations=2, cooldown_seconds=1.0,
        )
        event = CrossingEvent(
            event_id=uuid4(), camera_id=str(camera.id), session_id=uuid4(),
            line_id=str(line.id), track_id=7, direction=CrossingDirection.A_TO_B,
            crossed_at=now, confirmed_at=now + timedelta(milliseconds=100), confidence=0.9,
        )
        record, inserted = EventRepository(session).append(event)
        session.commit()
        assert inserted
        duplicate, inserted_again = EventRepository(session).append(event)
        session.commit()
        assert duplicate.event_id == record.event_id
        assert not inserted_again
    engine.dispose()


def test_event_repository_filters_camera_line_direction_and_time():
    engine = setup_db()
    now = datetime.now(UTC)
    with Session(engine) as session:
        camera = CameraRepository(session).create(
            name="Entrance", source_uri_ciphertext=b"ciphertext",
            source_display="rtsp://camera.local/live",
        )
        line = VirtualLineRepository(session).create(
            camera_id=camera.id, name="Door",
            start=(0.1, 0.5), end=(0.9, 0.5),
            enabled_directions=[CrossingDirection.A_TO_B, CrossingDirection.B_TO_A],
            dead_band_px=3.0, confirmation_observations=2, cooldown_seconds=1.0,
        )
        for direction, seconds in (
            (CrossingDirection.A_TO_B, 1),
            (CrossingDirection.B_TO_A, 2),
        ):
            crossed_at = now + timedelta(seconds=seconds)
            event = CrossingEvent(
                event_id=uuid4(), camera_id=str(camera.id), session_id=uuid4(),
                line_id=str(line.id), track_id=7, direction=direction,
                crossed_at=crossed_at, confirmed_at=crossed_at + timedelta(milliseconds=100),
                confidence=0.8,
            )
            EventRepository(session).append(event)
        session.commit()
        records, total = EventRepository(session).list(
            camera_id=camera.id, line_id=line.id,
            direction=CrossingDirection.B_TO_A,
        )
        assert total == 1
        assert records[0].direction == CrossingDirection.B_TO_A.value
        assert EventRepository(session).count_by_direction(camera_id=camera.id) == {
            "a_to_b": 1, "b_to_a": 1
        }
    engine.dispose()


def test_line_repository_count_includes_more_than_one_page():
    engine = setup_db()
    with Session(engine) as session:
        camera = CameraRepository(session).create(
            name="Entrance", source_uri_ciphertext=b"ciphertext",
            source_display="rtsp://camera.local/live",
        )
        repository = VirtualLineRepository(session)
        for index in range(505):
            repository.create(
                camera_id=camera.id, name=f"Line {index:03d}",
                start=(0.1, 0.2), end=(0.9, 0.2),
                enabled_directions=[CrossingDirection.A_TO_B],
                dead_band_px=3.0, confirmation_observations=2, cooldown_seconds=1.0,
            )
        assert repository.count_by_camera(camera.id) == 505
        assert len(repository.list_by_camera(camera.id, limit=500)) == 500
    engine.dispose()


def test_event_query_rejects_naive_or_reversed_time_ranges():
    engine = setup_db()
    with Session(engine) as session:
        repository = EventRepository(session)
        with pytest.raises(ValueError):
            repository.list(crossed_from=datetime(2026, 12, 18))
        with pytest.raises(ValueError):
            repository.list(
                crossed_from=datetime(2026, 12, 19, tzinfo=UTC),
                crossed_to=datetime(2026, 12, 18, tzinfo=UTC),
            )
    engine.dispose()
