import time

import pytest

from app.workers.manager import CameraRuntimeManager
from app.workers.worker import CameraWorker, WorkerState


class FakeSource:
    def __init__(self):
        self.closed = False

    def read(self):
        return None

    def close(self):
        self.closed = True


class FakePipeline:
    def process(self, frame):
        return []


def wait_for(predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def build_worker(camera_id, source):
    return CameraWorker(
        camera_id=camera_id, source_factory=lambda: source,
        pipeline_factory=lambda active_source: FakePipeline(), event_sink=lambda event: None,
        max_retries=0,
    )


def test_runtime_manager_starts_and_stops_workers_independently():
    manager = CameraRuntimeManager()
    source_one = FakeSource()
    source_two = FakeSource()
    worker_one = build_worker("camera-1", source_one)
    worker_two = build_worker("camera-2", source_two)
    manager.register(worker_one)
    manager.register(worker_two)

    manager.start("camera-1")
    manager.start("camera-2")
    assert wait_for(lambda: manager.status("camera-1").state is WorkerState.OFFLINE)
    manager.stop("camera-1")
    manager.stop_all()

    assert manager.status("camera-1").state is WorkerState.STOPPED
    assert manager.status("camera-2").state is WorkerState.STOPPED
    assert source_one.closed and source_two.closed


def test_runtime_manager_rejects_duplicate_registration_and_unknown_camera():
    manager = CameraRuntimeManager()
    worker = build_worker("camera-1", FakeSource())
    manager.register(worker)

    with pytest.raises(ValueError, match="already registered"):
        manager.register(worker)
    with pytest.raises(KeyError):
        manager.start("missing")
