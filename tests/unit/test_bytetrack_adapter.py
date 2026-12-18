from datetime import datetime, timedelta, timezone
from uuid import uuid4

import numpy as np
import pytest

from linecrossing.domain import BoundingBox, Detection, FrameSize
from linecrossing.trackers.bytetrack import ByteTrackAdapter

BASE_TIME = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)
SESSION_ID = uuid4()


class FakeTrack:
    def __init__(self, track_id, tlbr, score=0.9):
        self.track_id = track_id
        self.tlbr = np.asarray(tlbr, dtype=np.float32)
        self.score = score


class FakeTracker:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = []
        self.reset_called = False

    def update(self, detections, img_info, img_size):
        self.calls.append((detections.copy(), img_info, img_size))
        return self.outputs.pop(0)

    def reset(self):
        self.reset_called = True


def test_adapter_formats_detections_and_returns_track_observation():
    tracker = FakeTracker([[FakeTrack(12, [10, 20, 30, 70], 0.91)]])
    adapter = ByteTrackAdapter(tracker, "camera-1", SESSION_ID)
    detections = [Detection(BoundingBox(10, 20, 30, 70), 0.91, 0)]

    update = adapter.update(detections, BASE_TIME, FrameSize(200, 100))

    assert tracker.calls[0][0].shape == (1, 5)
    assert tracker.calls[0][0][0].tolist() == pytest.approx([10, 20, 30, 70, 0.91])
    assert tracker.calls[0][1:] == ((100, 200), (100, 200))
    assert len(update.observations) == 1
    observation = update.observations[0]
    assert observation.camera_id == "camera-1"
    assert observation.session_id == SESSION_ID
    assert observation.track_id == 12
    assert observation.frame_number == 0
    assert observation.timestamp == BASE_TIME
    assert observation.bbox == BoundingBox(10, 20, 30, 70)
    assert observation.confidence == 0.91
    assert update.lost_track_ids == ()


def test_adapter_reports_tracks_that_disappear_from_active_output():
    tracker = FakeTracker([[FakeTrack(12, [10, 20, 30, 70])], []])
    adapter = ByteTrackAdapter(tracker, "camera-1", SESSION_ID)

    first = adapter.update([], BASE_TIME, FrameSize(200, 100))
    second = adapter.update([], BASE_TIME + timedelta(seconds=0.1), FrameSize(200, 100))

    assert [item.track_id for item in first.observations] == [12]
    assert second.observations == ()
    assert second.lost_track_ids == (12,)


def test_adapter_advances_frame_number_and_accepts_empty_detections():
    tracker = FakeTracker([[FakeTrack(1, [1, 2, 4, 6])], [FakeTrack(1, [2, 3, 5, 7])]])
    adapter = ByteTrackAdapter(tracker, "camera-1", SESSION_ID)

    first = adapter.update([], BASE_TIME, FrameSize(20, 10))
    second = adapter.update([], BASE_TIME + timedelta(seconds=1), FrameSize(20, 10))

    assert first.observations[0].frame_number == 0
    assert second.observations[0].frame_number == 1
    assert tracker.calls[0][0].shape == (0, 5)


def test_adapter_rejects_non_monotonic_timestamps():
    tracker = FakeTracker([[FakeTrack(1, [1, 2, 4, 6])], []])
    adapter = ByteTrackAdapter(tracker, "camera-1", SESSION_ID)
    adapter.update([], BASE_TIME, FrameSize(20, 10))

    with pytest.raises(ValueError, match="strictly increasing"):
        adapter.update([], BASE_TIME, FrameSize(20, 10))


def test_adapter_reset_resets_external_tracker_and_session_state():
    tracker = FakeTracker([[FakeTrack(1, [1, 2, 4, 6])]])
    adapter = ByteTrackAdapter(tracker, "camera-1", SESSION_ID)
    adapter.update([], BASE_TIME, FrameSize(20, 10))

    adapter.reset()

    assert tracker.reset_called
    assert adapter.frame_number == 0
