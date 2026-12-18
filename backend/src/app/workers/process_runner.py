"""Standalone inference-worker process: reconciles DB commands with camera workers."""

from __future__ import annotations

import logging
import os
import signal
import tempfile
import time
from pathlib import Path
from threading import Event
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.db.models import CameraRuntimeRecord
from app.db.session import create_database_engine, create_session_factory
from app.workers.factory import build_camera_worker
from app.workers.manager import CameraRuntimeManager
from app.workers.worker import CameraWorker, WorkerState

logger = logging.getLogger("linecrossing.inference_worker")


def _write_snapshot(snapshot_root: str, worker: CameraWorker) -> None:
    frame = worker.latest_frame()
    if frame is None:
        return
    try:
        import cv2
        success, encoded = cv2.imencode(".jpg", frame.image)
        if not success:
            return
        target_dir = Path(snapshot_root)
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f"{worker.camera_id}.jpg"
        fd, temporary_name = tempfile.mkstemp(prefix=".snapshot-", suffix=".jpg", dir=target_dir)
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(encoded.tobytes())
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary_name, target)
        finally:
            Path(temporary_name).unlink(missing_ok=True)
    except ImportError:
        logger.warning("OpenCV snapshot encoder is not installed")
    except OSError:
        logger.exception("Could not write camera snapshot")


def reconcile_workers(
    session_factory: sessionmaker[Session],
    manager: CameraRuntimeManager,
    settings: Settings,
) -> None:
    """Apply desired camera state and persist observable worker metrics.

    OFFLINE workers are not restarted automatically after their configured reconnect
    budget is exhausted. An explicit API start command sets restart_required=true.
    """
    with session_factory() as session:
        records = list(
            session.scalars(
                select(CameraRuntimeRecord).order_by(CameraRuntimeRecord.camera_id)
            ).all()
        )
        for record in records:
            camera_id = str(record.camera_id)
            worker = manager.get_worker(camera_id)

            if record.desired_state == "stopped":
                if worker is not None:
                    manager.unregister(camera_id)
                record.state = WorkerState.STOPPED.value
                record.restart_required = False
                record.last_error = None
                continue

            if record.restart_required:
                if worker is not None:
                    manager.unregister(camera_id)
                    worker = None
                record.restart_required = False

            if worker is None:
                try:
                    worker = build_camera_worker(
                        record.camera_id,
                        session_factory=session_factory,
                        settings=settings,
                    )
                    manager.register(worker)
                    worker.start()
                    record.state = WorkerState.CONNECTING.value
                    record.last_error = None
                except Exception as exc:
                    logger.exception("Failed to start camera worker %s", camera_id)
                    record.state = WorkerState.OFFLINE.value
                    record.last_error = type(exc).__name__
                    continue
            elif worker.state is WorkerState.STOPPED:
                worker.start()

            snapshot = worker.snapshot()
            record.state = snapshot.state.value
            record.reconnect_count = snapshot.reconnect_count
            record.dropped_frames = snapshot.dropped_frames
            record.frames_processed = snapshot.frames_processed
            record.fps = snapshot.fps
            record.average_latency_ms = snapshot.average_latency_ms
            record.last_error = snapshot.last_error
            _write_snapshot(settings.snapshot_root_path, worker)

        session.commit()


def run_worker_service(settings: Settings | None = None) -> None:
    config = settings or get_settings()
    engine = create_database_engine(config.database_url)
    session_factory = create_session_factory(engine)
    manager = CameraRuntimeManager()
    stop_event = Event()

    def request_shutdown(_signum: int, _frame: object) -> None:
        stop_event.set()

    signal.signal(signal.SIGTERM, request_shutdown)
    signal.signal(signal.SIGINT, request_shutdown)
    logger.info("Inference worker started; polling interval %.2fs", config.worker_poll_seconds)

    try:
        while not stop_event.is_set():
            try:
                reconcile_workers(session_factory, manager, config)
            except Exception:
                logger.exception("Camera runtime reconciliation failed")
            stop_event.wait(config.worker_poll_seconds)
    finally:
        manager.stop_all()
        try:
            with session_factory() as session:
                for record in session.scalars(select(CameraRuntimeRecord)).all():
                    record.state = WorkerState.STOPPED.value
                session.commit()
        except Exception:
            logger.exception("Could not persist clean worker shutdown state")
        engine.dispose()
        logger.info("Inference worker stopped")


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    run_worker_service()


if __name__ == "__main__":
    main()
