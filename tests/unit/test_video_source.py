from datetime import datetime, timedelta, timezone

import pytest

from linecrossing.video import VideoFileSource


BASE_TIME = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)


class FakeCapture:
    def __init__(self, frames, *, opened=True, fps=2.0):
        self.frames = list(frames)
        self.opened = opened
        self.fps = fps
        self.released = False

    def isOpened(self):
        return self.opened

    def get(self, property_id):
        return self.fps

    def read(self):
        if not self.frames:
            return False, None
        return True, self.frames.pop(0)

    def release(self):
        self.released = True


class FakeImage:
    shape = (100, 200, 3)


def test_video_file_source_preserves_frame_order_and_relative_timestamps():
    capture = FakeCapture([FakeImage(), FakeImage()])
    source = VideoFileSource(
        "clip.mp4",
        "camera-1",
        start_timestamp=BASE_TIME,
        fps=2.0,
        capture_factory=lambda path: capture,
    )

    first = source.read()
    second = source.read()
    end = source.read()

    assert first is not None and second is not None
    assert [first.frame_number, second.frame_number] == [0, 1]
    assert first.timestamp == BASE_TIME
    assert second.timestamp == BASE_TIME + timedelta(seconds=0.5)
    assert first.session_id == second.session_id
    assert end is None
    assert capture.released


def test_video_file_source_rejects_unopened_capture_and_releases_it():
    capture = FakeCapture([], opened=False)

    with pytest.raises(RuntimeError, match="could not open video"):
        VideoFileSource("missing.mp4", "camera-1", capture_factory=lambda path: capture)

    assert capture.released


def test_video_file_source_context_manager_releases_capture():
    capture = FakeCapture([FakeImage()])

    with VideoFileSource(
        "clip.mp4",
        "camera-1",
        start_timestamp=BASE_TIME,
        fps=25.0,
        capture_factory=lambda path: capture,
    ) as source:
        assert source.read() is not None

    assert capture.released


def test_video_file_source_rejects_non_positive_fps():
    capture = FakeCapture([], fps=0)
    with pytest.raises(ValueError, match="fps must be positive"):
        VideoFileSource("clip.mp4", "camera-1", capture_factory=lambda path: capture)
    assert capture.released
