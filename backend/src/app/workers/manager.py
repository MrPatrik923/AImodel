"""Manage independent camera workers."""

from __future__ import annotations

from collections.abc import Callable
from threading import RLock

from app.workers.worker import CameraWorker, WorkerSnapshot


class CameraRuntimeManager:
    def __init__(self) -> None:
        self._workers: dict[str, CameraWorker] = {}
        self._lock = RLock()

    def register(self, worker: CameraWorker) -> None:
        with self._lock:
            if worker.camera_id in self._workers:
                raise ValueError(f"camera worker already registered: {worker.camera_id}")
            self._workers[worker.camera_id] = worker

    def get_or_create(
        self, camera_id: str, builder: Callable[[], CameraWorker]
    ) -> CameraWorker:
        with self._lock:
            worker = self._workers.get(camera_id)
            if worker is not None:
                return worker
            worker = builder()
            if worker.camera_id != camera_id:
                raise ValueError("worker camera_id does not match registration key")
            self._workers[camera_id] = worker
            return worker

    def get_worker(self, camera_id: str) -> CameraWorker | None:
        with self._lock:
            return self._workers.get(camera_id)

    def unregister(self, camera_id: str) -> None:
        with self._lock:
            worker = self._workers.pop(camera_id, None)
        if worker is not None:
            worker.stop()

    def start(self, camera_id: str) -> None:
        worker = self.get_worker(camera_id)
        if worker is None:
            raise KeyError(camera_id)
        worker.start()

    def stop(self, camera_id: str) -> bool:
        worker = self.get_worker(camera_id)
        if worker is None:
            raise KeyError(camera_id)
        return worker.stop()

    def status(self, camera_id: str) -> WorkerSnapshot:
        worker = self.get_worker(camera_id)
        if worker is None:
            raise KeyError(camera_id)
        return worker.snapshot()

    def statuses(self) -> list[WorkerSnapshot]:
        with self._lock:
            workers = list(self._workers.values())
        return [worker.snapshot() for worker in workers]

    def stop_all(self) -> None:
        with self._lock:
            workers = list(self._workers.values())
        for worker in workers:
            worker.stop()
