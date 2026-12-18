"""Video file source with deterministic frame timestamps and safe resource cleanup."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from uuid import uuid4

from .interfaces import Frame


class VideoFileSource:
    """Read a local video as Frames; OpenCV is imported only when the source is used."""

    def __init__(
        self,
        path: str | Path,
        camera_id: str,
        *,
        start_timestamp: datetime | None = None,
        fps: float | None = None,
        capture_factory: Callable[[str], object] | None = None,
    ) -> None:
        if not isinstance(camera_id, str) or not camera_id.strip():
            raise ValueError("camera_id must be a non-empty string")

        fps_property = 5  # OpenCV CAP_PROP_FPS; used when a test factory is injected.
        if capture_factory is None:
            try:
                import cv2
            except ImportError as exc:
                raise RuntimeError(
                    "OpenCV is required for VideoFileSource; install the 'vision' extra"
                ) from exc
            capture_factory = cv2.VideoCapture
            fps_property = cv2.CAP_PROP_FPS

        self._capture = capture_factory(str(path))
        if not self._capture.isOpened():
            self._capture.release()
            raise RuntimeError(f"could not open video: {path}")

        if fps is None:
            fps = float(self._capture.get(fps_property))
        if not math.isfinite(fps) or fps <= 0:
            self._capture.release()
            raise ValueError("fps must be positive and finite")

        start = start_timestamp or datetime.now(timezone.utc)
        if start.tzinfo is None or start.utcoffset() is None:
            self._capture.release()
            raise ValueError("start_timestamp must be timezone-aware")

        self.camera_id = camera_id
        self.session_id = uuid4()
        self._start_timestamp = start
        self._fps = float(fps)
        self._frame_number = 0
        self._closed = False

    def read(self) -> Frame | None:
        if self._closed:
            return None
        success, image = self._capture.read()
        if not success or image is None:
            self.close()
            return None

        timestamp = self._start_timestamp + timedelta(seconds=self._frame_number / self._fps)
        frame = Frame(
            camera_id=self.camera_id,
            session_id=self.session_id,
            frame_number=self._frame_number,
            timestamp=timestamp,
            image=image,
        )
        self._frame_number += 1
        return frame

    def close(self) -> None:
        if not self._closed:
            self._capture.release()
            self._closed = True

    def __enter__(self) -> VideoFileSource:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
