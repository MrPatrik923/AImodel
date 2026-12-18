from datetime import datetime, timezone
from uuid import uuid4

import pytest

from linecrossing.domain import (
    BoundingBox,
    CrossingDirection,
    CrossingEvent,
    Detection,
    FrameSize,
    Point,
    TrackObservation,
    VirtualLine,
)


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


def test_frame_size_rejects_non_positive_dimensions():
    with pytest.raises(ValueError):
        FrameSize(width=0, height=480)


def test_virtual_line_rejects_points_outside_normalized_frame():
    with pytest.raises(ValueError):
        make_line(end_normalized=Point(1.1, 0.5))


def test_virtual_line_rejects_zero_length_segment():
    with pytest.raises(ValueError):
        make_line(end_normalized=Point(0.1, 0.5))


def test_virtual_line_requires_at_least_two_confirmation_observations():
    with pytest.raises(ValueError):
        make_line(confirmation_observations=1)


def test_detection_rejects_confidence_outside_zero_to_one():
    with pytest.raises(ValueError):
        Detection(bbox=BoundingBox(0, 0, 10, 10), confidence=1.2, class_id=0)


def test_track_observation_rejects_naive_timestamp():
    with pytest.raises(ValueError):
        TrackObservation(
            camera_id="camera-1",
            session_id=uuid4(),
            track_id=7,
            frame_number=12,
            timestamp=datetime(2026, 12, 18, 12, 0, 0),
            bbox=BoundingBox(0, 0, 10, 10),
            confidence=0.9,
        )


def test_track_observation_accepts_timezone_aware_timestamp():
    observation = TrackObservation(
        camera_id="camera-1",
        session_id=uuid4(),
        track_id=7,
        frame_number=12,
        timestamp=datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc),
        bbox=BoundingBox(0, 0, 10, 10),
        confidence=0.9,
    )
    assert observation.track_id == 7


def test_bounding_box_rejects_non_positive_area():
    with pytest.raises(ValueError):
        BoundingBox(10, 10, 10, 20)


def test_virtual_line_rejects_empty_enabled_directions():
    with pytest.raises(ValueError):
        make_line(enabled_directions=frozenset())


def test_crossing_event_rejects_confirmation_before_crossing():
    from datetime import timedelta

    timestamp = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)
    with pytest.raises(ValueError):
        CrossingEvent(
            event_id=uuid4(),
            camera_id="camera-1",
            session_id=uuid4(),
            line_id="line-1",
            track_id=7,
            direction=CrossingDirection.A_TO_B,
            crossed_at=timestamp,
            confirmed_at=timestamp - timedelta(milliseconds=10),
            confidence=0.9,
        )
