from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from app.config import Settings
from app.db.base import Base
from app.db.models import Camera, CameraRuntimeRecord
from app.db.session import create_database_engine, create_session_factory
from app.workers.manager import CameraRuntimeManager
from app.workers.process_runner import reconcile_workers
from app.workers.worker import WorkerSnapshot, WorkerState


class FakeWorker:
    def __init__(self, camera_id, state=WorkerState.STOPPED):
        self.camera_id = str(camera_id)
        self.state = state
        self.start_calls = 0
        self.stop_calls = 0

    def start(self):
        self.start_calls += 1
        self.state = WorkerState.ONLINE

    def stop(self):
        self.stop_calls += 1
        self.state = WorkerState.STOPPED
        return True

    def snapshot(self):
        return WorkerSnapshot(
            camera_id=self.camera_id,
            state=self.state,
            reconnect_count=1,
            dropped_frames=2,
            frames_processed=20,
            fps=10.0,
            average_latency_ms=3.0,
            last_error="RuntimeError" if self.state is WorkerState.OFFLINE else None,
        )

    def latest_frame(self):
        return None


def make_runtime_db():
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = create_session_factory(engine)
    camera_id = uuid4()
    with session_factory() as session:
        camera = Camera(
            id=camera_id,
            name="Entry",
            source_uri_ciphertext=b"cipher",
            source_display="rtsp://camera.local/live",
            is_active=True,
        )
        session.add(camera)
        session.flush()
        session.add(
            CameraRuntimeRecord(
                camera_id=camera_id,
                desired_state="running",
                state="connecting",
                restart_required=False,
            )
        )
        session.commit()
    return engine, session_factory, camera_id


def test_reconcile_starts_requested_camera_and_persists_metrics(monkeypatch, tmp_path):
    engine, session_factory, camera_id = make_runtime_db()
    worker = FakeWorker(camera_id)
    monkeypatch.setattr(
        "app.workers.process_runner.build_camera_worker",
        lambda *args, **kwargs: worker,
    )
    manager = CameraRuntimeManager()

    reconcile_workers(
        session_factory, manager,
        Settings(environment="test", artifact_root_path=str(tmp_path), snapshot_root_path=str(tmp_path)),
    )

    assert worker.start_calls == 1
    snapshot = manager.status(str(camera_id))
    assert snapshot.state is WorkerState.ONLINE
    with session_factory() as session:
        runtime = session.get(CameraRuntimeRecord, camera_id)
        assert runtime.state == "online"
        assert runtime.frames_processed == 20
        assert runtime.dropped_frames == 2
    manager.stop_all()
    engine.dispose()


def test_reconcile_does_not_restart_offline_camera_until_explicit_request(monkeypatch, tmp_path):
    engine, session_factory, camera_id = make_runtime_db()
    offline_worker = FakeWorker(camera_id, WorkerState.OFFLINE)
    manager = CameraRuntimeManager()
    manager.register(offline_worker)
    monkeypatch.setattr(
        "app.workers.process_runner.build_camera_worker",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("unexpected rebuild")),
    )

    reconcile_workers(
        session_factory, manager,
        Settings(environment="test", artifact_root_path=str(tmp_path), snapshot_root_path=str(tmp_path)),
    )

    assert offline_worker.start_calls == 0
    with session_factory() as session:
        runtime = session.get(CameraRuntimeRecord, camera_id)
        assert runtime.state == "offline"
    manager.stop_all()
    engine.dispose()


def test_reconcile_rebuilds_worker_when_restart_flag_is_set(monkeypatch, tmp_path):
    engine, session_factory, camera_id = make_runtime_db()
    old_worker = FakeWorker(camera_id, WorkerState.ONLINE)
    new_worker = FakeWorker(camera_id)
    manager = CameraRuntimeManager()
    manager.register(old_worker)
    monkeypatch.setattr(
        "app.workers.process_runner.build_camera_worker",
        lambda *args, **kwargs: new_worker,
    )
    with session_factory() as session:
        runtime = session.get(CameraRuntimeRecord, camera_id)
        runtime.restart_required = True
        session.commit()

    reconcile_workers(
        session_factory, manager,
        Settings(environment="test", artifact_root_path=str(tmp_path), snapshot_root_path=str(tmp_path)),
    )

    assert old_worker.stop_calls == 1
    assert new_worker.start_calls == 1
    with session_factory() as session:
        runtime = session.get(CameraRuntimeRecord, camera_id)
        assert runtime.restart_required is False
        assert runtime.state == "online"
    manager.stop_all()
    engine.dispose()


def test_reconcile_stops_camera_when_desired_state_is_stopped(monkeypatch, tmp_path):
    engine, session_factory, camera_id = make_runtime_db()
    worker = FakeWorker(camera_id, WorkerState.ONLINE)
    manager = CameraRuntimeManager()
    manager.register(worker)
    with session_factory() as session:
        runtime = session.get(CameraRuntimeRecord, camera_id)
        runtime.desired_state = "stopped"
        session.commit()

    reconcile_workers(
        session_factory, manager,
        Settings(environment="test", artifact_root_path=str(tmp_path), snapshot_root_path=str(tmp_path)),
    )

    assert worker.stop_calls == 1
    assert manager.get_worker(str(camera_id)) is None
    with session_factory() as session:
        runtime = session.get(CameraRuntimeRecord, camera_id)
        assert runtime.state == "stopped"
    engine.dispose()
