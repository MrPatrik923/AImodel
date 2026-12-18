from datetime import UTC, datetime

import pytest

from linecrossing.video import RTSPVideoSource


class FakeCapture:
    def __init__(self, frames, opened=True):
        self.frames = list(frames)
        self.opened = opened
        self.released = False
        self.read_calls = 0

    def isOpened(self):
        return self.opened

    def read(self):
        self.read_calls += 1
        if not self.frames:
            return False, None
        return self.frames.pop(0)

    def release(self):
        self.released = True


class FakeImage:
    shape = (100, 200, 3)


def test_rtsp_source_reads_frames_with_session_and_monotonic_frame_numbers():
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    capture = FakeCapture([(True, FakeImage()), (True, FakeImage()), (False, None)])
    factory_calls = []

    def factory(uri, open_timeout_ms, read_timeout_ms):
        factory_calls.append((uri, open_timeout_ms, read_timeout_ms))
        return capture

    source = RTSPVideoSource(
        "rtsps://user:pass@camera.local:8554/live",
        "camera-1",
        open_timeout_ms=1000,
        read_timeout_ms=1500,
        capture_factory=factory,
        timestamp_factory=lambda: now,
    )
    first = source.read()
    second = source.read()

    assert factory_calls == [("rtsps://user:pass@camera.local:8554/live", 1000, 1500)]
    assert first is not None and second is not None
    assert first.frame_number == 0
    assert second.frame_number == 1
    assert first.session_id == second.session_id
    assert first.timestamp == now
    assert source.read() is None
    source.close()
    assert capture.released


def test_rtsp_source_releases_capture_when_connection_cannot_open():
    capture = FakeCapture([], opened=False)
    with pytest.raises(RuntimeError, match="could not open RTSP stream"):
        RTSPVideoSource(
            "rtsp://camera.local/live", "camera-1", capture_factory=lambda *args: capture
        )
    assert capture.released


@pytest.mark.parametrize(
    "uri",
    ["https://camera.local/live", "rtsp:///missing-host", "not-a-url"],
)
def test_rtsp_source_rejects_non_rtsp_urls(uri):
    with pytest.raises(ValueError, match="RTSP"):
        RTSPVideoSource(uri, "camera-1", capture_factory=lambda *args: FakeCapture([]))


def test_rtsp_source_rejects_invalid_timeouts_before_opening_stream():
    called = False

    def factory(*args):
        nonlocal called
        called = True
        return FakeCapture([])

    with pytest.raises(ValueError, match="positive integer"):
        RTSPVideoSource(
            "rtsp://camera.local/live",
            "camera-1",
            read_timeout_ms=0,
            capture_factory=factory,
        )
    assert not called


def test_rtsp_source_requires_timezone_aware_timestamp():
    capture = FakeCapture([(True, FakeImage())])
    source = RTSPVideoSource(
        "rtsp://camera.local/live",
        "camera-1",
        capture_factory=lambda *args: capture,
        timestamp_factory=lambda: datetime(2026, 12, 18),
    )
    with pytest.raises(ValueError, match="timezone-aware"):
        source.read()
    source.close()
