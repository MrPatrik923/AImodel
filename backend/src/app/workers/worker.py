"""Isolated producer/consumer worker for one camera stream."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from enum import StrEnum
from queue import Empty
from threading import Event, Lock, Thread
from typing import Any, Callable, Protocol

from linecrossing.interfaces import Frame, VideoSource

from app.workers.frame_queue import FrameQueue

logger = logging.getLogger(__name__)


class Pipeline(Protocol):
    def process(self, frame: Frame) -> list[Any]: ...


class WorkerState(StrEnum):
    CONNECTING = "connecting"
    ONLINE = "online"
    DEGRADED = "degraded"
    OFFLINE = "offline"
    STOPPING = "stopping"
    STOPPED = "stopped"


@dataclass(frozen=True, slots=True)
class WorkerSnapshot:
    camera_id: str
    state: WorkerState
    reconnect_count: int
    dropped_frames: int
    frames_processed: int
    fps: float
    average_latency_ms: float
    last_error: str | None


class CameraWorker:
    """Process one camera on two threads with bounded buffering and reconnects."""

    def __init__(
        self,
        *,
        camera_id: str,
        source_factory: Callable[[], VideoSource],
        pipeline_factory: Callable[[VideoSource], Pipeline],
        event_sink: Callable[[Any], None],
        max_queue_size: int = 8,
        max_retries: int = 3,
        retry_base_seconds: float = 0.5,
        retry_max_seconds: float = 10.0,
        event_delivery_attempts: int = 3,
        queue_poll_seconds: float = 0.1,
    ) -> None:
        if not isinstance(camera_id, str) or not camera_id.strip():
            raise ValueError("camera_id must be a non-empty string")
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("max_retries must be a non-negative integer")
        if (
            isinstance(event_delivery_attempts, bool)
            or not isinstance(event_delivery_attempts, int)
            or event_delivery_attempts <= 0
        ):
            raise ValueError("event_delivery_attempts must be a positive integer")
        if (
            isinstance(max_queue_size, bool)
            or not isinstance(max_queue_size, int)
            or max_queue_size <= 0
        ):
            raise ValueError("max_queue_size must be a positive integer")
        for name, value in (
            ("retry_base_seconds", retry_base_seconds),
            ("retry_max_seconds", retry_max_seconds),
            ("queue_poll_seconds", queue_poll_seconds),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                raise ValueError(f"{name} must be a positive number")
        if retry_max_seconds < retry_base_seconds:
            raise ValueError("retry_max_seconds cannot be smaller than retry_base_seconds")

        self.camera_id = camera_id
        self._source_factory = source_factory
        self._pipeline_factory = pipeline_factory
        self._event_sink = event_sink
        self._max_retries = max_retries
        self._retry_base = float(retry_base_seconds)
        self._retry_max = float(retry_max_seconds)
        self._event_attempts = event_delivery_attempts
        self._poll_seconds = float(queue_poll_seconds)
        self._max_queue_size = max_queue_size

        self._lock = Lock()
        self._stop = Event()
        self._state = WorkerState.STOPPED
        self._thread: Thread | None = None
        self._source: VideoSource | None = None
        self._reconnect_count = 0
        self._frames_processed = 0
        self._total_latency_seconds = 0.0
        self._started_at: float | None = None
        self._last_error: str | None = None
        self._frame_queue: FrameQueue[Frame] | None = None
        self._latest_frame: Frame | None = None

    @property
    def state(self) -> WorkerState:
        with self._lock:
            return self._state

    def _set_state(self, state: WorkerState, error: Exception | None = None) -> None:
        with self._lock:
            self._state = state
            if error is not None:
                self._last_error = type(error).__name__
            elif state in {WorkerState.ONLINE, WorkerState.STOPPED}:
                self._last_error = None

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError(f"camera worker already running: {self.camera_id}")
            self._stop.clear()
            self._state = WorkerState.CONNECTING
            self._reconnect_count = 0
            self._frames_processed = 0
            self._total_latency_seconds = 0.0
            self._started_at = time.monotonic()
            self._last_error = None
            self._latest_frame = None
            self._thread = Thread(
                target=self._run,
                name=f"camera-worker-{self.camera_id}",
                daemon=True,
            )
            self._thread.start()

    def stop(self, timeout: float = 5.0) -> bool:
        with self._lock:
            thread = self._thread
            if thread is None:
                self._state = WorkerState.STOPPED
                return True
            self._state = WorkerState.STOPPING
            self._stop.set()
            source = self._source
        if source is not None:
            try:
                source.close()
            except Exception as exc:  # noqa: BLE001 - shutdown must proceed
                logger.warning(
                    "Failed to close camera source %s: %s",
                    self.camera_id,
                    type(exc).__name__,
                )
        thread.join(timeout=timeout)
        if thread.is_alive():
            return False
        self._set_state(WorkerState.STOPPED)
        return True

    def snapshot(self) -> WorkerSnapshot:
        with self._lock:
            elapsed = (
                max(0.0, time.monotonic() - self._started_at)
                if self._started_at
                else 0.0
            )
            fps = self._frames_processed / elapsed if elapsed > 0 else 0.0
            average_latency = (
                self._total_latency_seconds * 1000 / self._frames_processed
                if self._frames_processed
                else 0.0
            )
            queue = self._frame_queue
            return WorkerSnapshot(
                camera_id=self.camera_id,
                state=self._state,
                reconnect_count=self._reconnect_count,
                dropped_frames=queue.dropped_frames if queue else 0,
                frames_processed=self._frames_processed,
                fps=fps,
                average_latency_ms=average_latency,
                last_error=self._last_error,
            )

    def latest_frame(self) -> Frame | None:
        with self._lock:
            return self._latest_frame

    def _increment_reconnect(self) -> int:
        with self._lock:
            self._reconnect_count += 1
            return self._reconnect_count

    def _record_frame(self, latency: float) -> None:
        with self._lock:
            self._frames_processed += 1
            self._total_latency_seconds += latency

    def _reader_loop(
        self,
        source: VideoSource,
        frame_queue: FrameQueue[Frame],
        done: Event,
        failure: list[Exception],
    ) -> None:
        try:
            while not self._stop.is_set():
                frame = source.read()
                if frame is None:
                    raise RuntimeError("video source disconnected or reached end of stream")
                if frame.camera_id != self.camera_id:
                    raise ValueError("video source returned a frame for a different camera")
                frame_queue.put(frame)
        except Exception as exc:  # noqa: BLE001 - supervisor reports source failures
            if not self._stop.is_set():
                failure.append(exc)
        finally:
            done.set()

    def _deliver_event(self, event: Any) -> None:
        last_error: Exception | None = None
        for attempt in range(self._event_attempts):
            if self._stop.is_set():
                return
            try:
                self._event_sink(event)
                return
            except Exception as exc:  # noqa: BLE001 - database delivery can be transient
                last_error = exc
                if attempt + 1 < self._event_attempts:
                    self._stop.wait(min(0.1 * (attempt + 1), 0.5))
        assert last_error is not None
        raise RuntimeError(
            f"event delivery failed after {self._event_attempts} attempts"
        ) from last_error

    def _process_connection(self, source: VideoSource) -> None:
        pipeline = self._pipeline_factory(source)
        frame_queue: FrameQueue[Frame] = FrameQueue(self._max_queue_size)
        done = Event()
        reader_failure: list[Exception] = []
        reader = Thread(
            target=self._reader_loop,
            args=(source, frame_queue, done, reader_failure),
            name=f"camera-reader-{self.camera_id}",
            daemon=True,
        )
        with self._lock:
            self._frame_queue = frame_queue
        reader.start()
        self._set_state(WorkerState.ONLINE)

        while not self._stop.is_set():
            try:
                frame = frame_queue.get(timeout=self._poll_seconds)
            except Empty:
                if done.is_set() and frame_queue.qsize == 0:
                    if reader_failure:
                        raise RuntimeError("camera reader failed") from reader_failure[0]
                    raise RuntimeError("camera reader stopped")
                continue

            with self._lock:
                self._latest_frame = frame
            started = time.perf_counter()
            events = pipeline.process(frame)
            for event in events:
                self._deliver_event(event)
            self._record_frame(time.perf_counter() - started)

        reader.join(timeout=1.0)
        if reader.is_alive():
            raise RuntimeError("camera reader did not stop")

    def _run(self) -> None:
        retries_used = 0
        while not self._stop.is_set():
            source: VideoSource | None = None
            with self._lock:
                self._source = None
                self._frame_queue = None
            try:
                source = self._source_factory()
                with self._lock:
                    self._source = source
                self._process_connection(source)
                if self._stop.is_set():
                    break
                raise RuntimeError("camera connection ended")
            except Exception as exc:  # noqa: BLE001 - camera failures are isolated
                if self._stop.is_set():
                    break
                self._set_state(WorkerState.DEGRADED, exc)
                if source is not None:
                    try:
                        source.close()
                    except Exception:  # noqa: BLE001 - continue retrying
                        logger.debug("Camera source close failed for %s", self.camera_id)
                if retries_used >= self._max_retries:
                    self._set_state(WorkerState.OFFLINE, exc)
                    break
                retry_number = self._increment_reconnect()
                retries_used += 1
                delay = min(
                    self._retry_base * (2 ** (retry_number - 1)),
                    self._retry_max,
                )
                if self._stop.wait(delay):
                    break
            finally:
                if source is not None:
                    try:
                        source.close()
                    except Exception:  # noqa: BLE001 - cleanup must continue
                        logger.debug("Camera source close failed for %s", self.camera_id)
                with self._lock:
                    self._source = None
        if self._stop.is_set():
            self._set_state(WorkerState.STOPPED)
