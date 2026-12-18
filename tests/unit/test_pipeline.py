from collections import deque
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

from linecrossing.crossing import CrossingEngine
from linecrossing.domain import (
    BoundingBox,
    CrossingDirection,
    Detection,
    FrameSize,
    Point,
    TrackObservation,
    VirtualLine,
)
from linecrossing.interfaces import Frame, TrackerUpdate
from linecrossing.pipeline import VisionPipeline


BASE_TIME = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)
SESSION_ID = uuid4()


def make_line():
    return VirtualLine(
        id="line-1",
        camera_id="camera-1",
        start_normalized=Point(0.1, 0.5),
        end_normalized=Point(0.9, 0.5),
        enabled_directions=frozenset({CrossingDirection.A_TO_B}),
        dead_band_px=3.0,
        confirmation_observations=2,
        cooldown_seconds=1.0,
    )


def make_observation(seconds, y):
    return TrackObservation(
        camera_id="camera-1",
        session_id=SESSION_ID,
        track_id=7,
        frame_number=seconds,
        timestamp=BASE_TIME + timedelta(seconds=seconds),
        bbox=BoundingBox(49, y - 10, 51, y),
        confidence=0.9,
    )


def make_frame(frame_number):
    return Frame(
        camera_id="camera-1",
        session_id=SESSION_ID,
        frame_number=frame_number,
        timestamp=BASE_TIME + timedelta(seconds=frame_number),
        image=SimpleNamespace(shape=(100, 100, 3)),
    )


class FakeDetector:
    def __init__(self, log):
        self.log = log

    def detect(self, frame):
        self.log.append("detect")
        return [Detection(BoundingBox(49, 30, 51, 40), 0.9, 0)]


class FakeTracker:
    def __init__(self, updates, log):
        self.updates = deque(updates)
        self.log = log
        self.frame_sizes = []

    def update(self, detections, timestamp, frame_size):
        self.log.append("track")
        self.frame_sizes.append(frame_size)
        return self.updates.popleft()

    def reset(self):
        self.updates.clear()


def test_pipeline_calls_detector_then_tracker_and_returns_confirmed_event():
    log = []
    tracker = FakeTracker(
        [
            TrackerUpdate((make_observation(0, 40),), ()),
            TrackerUpdate((make_observation(2, 60),), ()),
            TrackerUpdate((make_observation(3, 70),), ()),
        ],
        log,
    )
    pipeline = VisionPipeline(FakeDetector(log), tracker, lambda camera_id: [make_line()])

    assert pipeline.process(make_frame(0)) == []
    assert pipeline.process(make_frame(2)) == []
    events = pipeline.process(make_frame(3))

    assert log == ["detect", "track", "detect", "track", "detect", "track"]
    assert tracker.frame_sizes == [FrameSize(100, 100)] * 3
    assert len(events) == 1
    assert events[0].direction is CrossingDirection.A_TO_B


def test_empty_detections_and_empty_tracks_do_not_create_event():
    log = []
    tracker = FakeTracker([TrackerUpdate((), ())], log)
    pipeline = VisionPipeline(FakeDetector(log), tracker, lambda camera_id: [make_line()])

    assert pipeline.process(make_frame(0)) == []


def test_pipeline_clears_crossing_candidate_for_lost_track():
    log = []
    tracker = FakeTracker(
        [
            TrackerUpdate((make_observation(0, 40),), ()),
            TrackerUpdate((make_observation(2, 60),), ()),
            TrackerUpdate((), (7,)),
            TrackerUpdate((make_observation(4, 80),), ()),
        ],
        log,
    )
    pipeline = VisionPipeline(FakeDetector(log), tracker, lambda camera_id: [make_line()])

    assert pipeline.process(make_frame(0)) == []
    assert pipeline.process(make_frame(2)) == []
    assert pipeline.process(make_frame(3)) == []
    assert pipeline.process(make_frame(4)) == []
