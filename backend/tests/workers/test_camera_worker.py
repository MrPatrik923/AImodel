from __future__ import annotations

import time
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from linecrossing.interfaces import Frame
from app.workers.worker import CameraWorker, WorkerState


class FakeSource:
    def __init__(self, frames=(), *, fail=False):
        self.frames = list(frames)
        self.fail = fail
        self.closed = False

    def read(self):
        if self.fail:
            raise RuntimeError("synthetic stream error")
        if not self.frames:
            return None
        return self.frames.pop(0)

    def close(self):
        self.closed = True


class FakePipeline:
    def __init__(self, events=None):
        self.events = events or {}
        self.processed = []

    def process(self, frame):
        self.processed.append(frame.frame_number)
        return self.events.get(frame.frame_number, [])


def wait_for(predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def make_frame(number=0):
    return Frame(
        camera_id="camera-1", session_id=uuid4(), frame_number=number,
        timestamp=datetime.now(UTC), image=SimpleNamespace(shape=(20, 20, 3)),
    )


def test_worker_processes_frames_and_delivers_events():
    frames = [make_frame(i) for i in range(3)]
    source = FakeSource(frames)
    pipeline = FakePipeline(events={1: ["crossing-event"]})
    received = []
    worker = CameraWorker(
        camera_id="camera-1", source_factory=lambda: source,
        pipeline_factory=lambda active_source: pipeline, event_sink=received.append,
        max_retries=0,
    )

    worker.start()
    assert wait_for(lambda: worker.state is WorkerState.OFFLINE)
    worker.stop()

    assert pipeline.processed == [0, 1, 2]
    assert received == ["crossing-event"]
    assert source.closed
    assert worker.snapshot().frames_processed == 3


def test_worker_retries_a_transient_source_failure():
    attempts = []
    created_sources = []

    def source_factory():
        attempts.append(len(attempts) + 1)
        if len(attempts) == 1:
            raise RuntimeError("unavailable")
        source = FakeSource([make_frame()])
        created_sources.append(source)
        return source

    worker = CameraWorker(
        camera_id="camera-1", source_factory=source_factory,
        pipeline_factory=lambda source: FakePipeline(), event_sink=lambda event: None,
        max_retries=1, retry_base_seconds=0.001, retry_max_seconds=0.001,
    )
    worker.start()
    assert wait_for(lambda: worker.state is WorkerState.OFFLINE)
    worker.stop()

    assert len(attempts) == 2
    assert worker.snapshot().reconnect_count == 1
    assert created_sources[0].closed


def test_worker_redacts_source_error_message_from_runtime_status():
    def source_factory():
        raise RuntimeError("rtsp://operator:secret@camera.local/live")

    worker = CameraWorker(
        camera_id="camera-1", source_factory=source_factory,
        pipeline_factory=lambda source: FakePipeline(), event_sink=lambda event: None,
        max_retries=0,
    )
    worker.start()
    assert wait_for(lambda: worker.state is WorkerState.OFFLINE)
    snapshot = worker.snapshot()
    worker.stop()

    assert snapshot.last_error == "RuntimeError"
    assert "secret" not in repr(snapshot)
