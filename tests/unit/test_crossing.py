from datetime import datetime, timedelta, timezone
from uuid import uuid4

from linecrossing.crossing import CrossingEngine
from linecrossing.domain import (
    BoundingBox,
    CrossingDirection,
    FrameSize,
    Point,
    TrackObservation,
    VirtualLine,
)


BASE_TIME = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)
FRAME_SIZE = FrameSize(100, 100)
SESSION_ID = uuid4()


def make_line(**overrides):
    values = {
        "id": "line-1",
        "camera_id": "camera-1",
        "start_normalized": Point(0.1, 0.5),
        "end_normalized": Point(0.9, 0.5),
        "enabled_directions": frozenset({CrossingDirection.A_TO_B}),
        "dead_band_px": 3.0,
        "confirmation_observations": 2,
        "cooldown_seconds": 1.0,
    }
    values.update(overrides)
    return VirtualLine(**values)


def observation(seconds, y, x=50, *, track_id=7, session_id=SESSION_ID):
    return TrackObservation(
        camera_id="camera-1",
        session_id=session_id,
        track_id=track_id,
        frame_number=int(seconds * 10),
        timestamp=BASE_TIME + timedelta(seconds=seconds),
        bbox=BoundingBox(x - 1, y - 10, x + 1, y),
        confidence=0.9,
    )


def test_crossing_a_to_b_emits_after_two_destination_observations():
    engine = CrossingEngine()
    line = make_line()

    assert engine.process(observation(0, 40), line, FRAME_SIZE) is None
    assert engine.process(observation(2, 60), line, FRAME_SIZE) is None
    event = engine.process(observation(3, 70), line, FRAME_SIZE)

    assert event is not None
    assert event.direction is CrossingDirection.A_TO_B
    assert event.crossed_at == BASE_TIME + timedelta(seconds=1)
    assert event.confirmed_at == BASE_TIME + timedelta(seconds=3)


def test_crossing_b_to_a_emits_when_reverse_direction_is_enabled():
    engine = CrossingEngine()
    line = make_line(
        enabled_directions=frozenset({CrossingDirection.A_TO_B, CrossingDirection.B_TO_A})
    )

    assert engine.process(observation(0, 60), line, FRAME_SIZE) is None
    assert engine.process(observation(2, 40), line, FRAME_SIZE) is None
    event = engine.process(observation(3, 30), line, FRAME_SIZE)

    assert event is not None
    assert event.direction is CrossingDirection.B_TO_A


def test_disabled_direction_does_not_emit_event():
    engine = CrossingEngine()
    line = make_line()

    assert engine.process(observation(0, 60), line, FRAME_SIZE) is None
    assert engine.process(observation(2, 40), line, FRAME_SIZE) is None
    assert engine.process(observation(3, 30), line, FRAME_SIZE) is None


def test_dead_band_jitter_does_not_create_crossing_candidate():
    engine = CrossingEngine()
    line = make_line()

    samples = [
        observation(0, 40),
        observation(1, 48),
        observation(2, 52),
        observation(3, 48),
        observation(4, 52),
        observation(5, 40),
    ]
    assert [engine.process(item, line, FRAME_SIZE) for item in samples] == [None] * len(samples)


def test_crossing_requires_configured_number_of_observations():
    engine = CrossingEngine()
    line = make_line(confirmation_observations=3)

    assert engine.process(observation(0, 40), line, FRAME_SIZE) is None
    assert engine.process(observation(2, 60), line, FRAME_SIZE) is None
    assert engine.process(observation(3, 65), line, FRAME_SIZE) is None
    event = engine.process(observation(4, 70), line, FRAME_SIZE)

    assert event is not None
    assert event.confirmed_at == BASE_TIME + timedelta(seconds=4)


def test_crossing_supporting_line_outside_segment_is_ignored():
    engine = CrossingEngine()
    line = make_line()

    assert engine.process(observation(0, 40, x=95), line, FRAME_SIZE) is None
    assert engine.process(observation(2, 60, x=95), line, FRAME_SIZE) is None
    assert engine.process(observation(3, 70, x=95), line, FRAME_SIZE) is None


def test_touch_and_move_along_line_do_not_count():
    engine = CrossingEngine()
    line = make_line()

    assert engine.process(observation(0, 40, x=20), line, FRAME_SIZE) is None
    assert engine.process(observation(1, 50, x=30), line, FRAME_SIZE) is None
    assert engine.process(observation(2, 50, x=70), line, FRAME_SIZE) is None
    assert engine.process(observation(3, 40, x=80), line, FRAME_SIZE) is None


def test_track_lost_before_confirmation_drops_candidate():
    engine = CrossingEngine()
    line = make_line()

    assert engine.process(observation(0, 40), line, FRAME_SIZE) is None
    assert engine.process(observation(2, 60), line, FRAME_SIZE) is None
    engine.on_track_lost("camera-1", SESSION_ID, 7)
    assert engine.process(observation(3, 70), line, FRAME_SIZE) is None
    assert engine.process(observation(4, 80), line, FRAME_SIZE) is None


def test_cooldown_suppresses_nearby_crossing_but_allows_later_one():
    engine = CrossingEngine()
    line = make_line(
        enabled_directions=frozenset({CrossingDirection.A_TO_B, CrossingDirection.B_TO_A}),
        cooldown_seconds=5.0,
    )

    assert engine.process(observation(0, 40), line, FRAME_SIZE) is None
    assert engine.process(observation(2, 60), line, FRAME_SIZE) is None
    first_event = engine.process(observation(3, 70), line, FRAME_SIZE)
    assert first_event is not None

    assert engine.process(observation(3.5, 40), line, FRAME_SIZE) is None
    assert engine.process(observation(4, 30), line, FRAME_SIZE) is None
    assert engine.process(observation(8, 40), line, FRAME_SIZE) is None
    assert engine.process(observation(10, 60), line, FRAME_SIZE) is None
    later_event = engine.process(observation(11, 70), line, FRAME_SIZE)

    assert later_event is not None
    assert later_event.direction is CrossingDirection.A_TO_B


def test_one_crossing_emits_only_one_event():
    engine = CrossingEngine()
    line = make_line()

    assert engine.process(observation(0, 40), line, FRAME_SIZE) is None
    assert engine.process(observation(2, 60), line, FRAME_SIZE) is None
    event = engine.process(observation(3, 70), line, FRAME_SIZE)
    assert event is not None
    assert engine.process(observation(4, 75), line, FRAME_SIZE) is None
    assert engine.process(observation(5, 80), line, FRAME_SIZE) is None


def test_track_ids_in_different_sessions_do_not_share_state():
    engine = CrossingEngine()
    line = make_line()
    second_session = uuid4()

    assert engine.process(observation(0, 40), line, FRAME_SIZE) is None
    assert engine.process(observation(1, 60, session_id=second_session), line, FRAME_SIZE) is None
    assert engine.process(observation(2, 70, session_id=second_session), line, FRAME_SIZE) is None
