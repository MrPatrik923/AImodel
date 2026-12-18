"""Bounded frame queue that prefers fresh frames over stale backlog."""

from __future__ import annotations

from queue import Empty, Full, Queue
from threading import Lock
from typing import Generic, TypeVar

T = TypeVar("T")


class FrameQueue(Generic[T]):
    """A thread-safe bounded queue that drops the oldest frame on overflow."""

    def __init__(self, maxsize: int = 8) -> None:
        if isinstance(maxsize, bool) or not isinstance(maxsize, int) or maxsize <= 0:
            raise ValueError("maxsize must be a positive integer")
        self._queue: Queue[T] = Queue(maxsize=maxsize)
        self._lock = Lock()
        self._dropped_frames = 0

    def put(self, item: T) -> None:
        with self._lock:
            try:
                self._queue.put_nowait(item)
                return
            except Full:
                pass
            try:
                self._queue.get_nowait()
            except Empty:
                pass
            else:
                self._dropped_frames += 1
            self._queue.put_nowait(item)

    def get(self, timeout: float | None = None) -> T:
        return self._queue.get(timeout=timeout)

    def get_nowait(self) -> T:
        return self._queue.get_nowait()

    def clear(self) -> int:
        removed = 0
        with self._lock:
            while True:
                try:
                    self._queue.get_nowait()
                except Empty:
                    break
                removed += 1
        return removed

    @property
    def qsize(self) -> int:
        return self._queue.qsize()

    @property
    def dropped_frames(self) -> int:
        with self._lock:
            return self._dropped_frames
