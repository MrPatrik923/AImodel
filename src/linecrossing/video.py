"""Video file source with deterministic frame timestamps and safe resource cleanup."""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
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

        start = start_timestamp or datetime.now(UTC)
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


class RTSPVideoSource:
    """Read RTSP/RTSPS frames with bounded backend timeouts.

    Reconnection belongs to the per-camera worker so every new connection
    receives a fresh camera session UUID.
    """

    def __init__(
        self,
        uri: str,
        camera_id: str,
        *,
        open_timeout_ms: int = 5000,
        read_timeout_ms: int = 5000,
        capture_factory: Callable[[str, int, int], object] | None = None,
        timestamp_factory: Callable[[], datetime] | None = None,
    ) -> None:
        from urllib.parse import urlsplit

        try:
            parsed = urlsplit(uri)
            parsed.port
        except (TypeError, ValueError) as exc:
            raise ValueError("RTSP URI is invalid") from exc
        if parsed.scheme.lower() not in {"rtsp", "rtsps"} or not parsed.hostname:
            raise ValueError("RTSP source must use rtsp or rtsps and include a host")
        if (
            isinstance(open_timeout_ms, bool)
            or not isinstance(open_timeout_ms, int)
            or open_timeout_ms <= 0
        ):
            raise ValueError("open_timeout_ms must be a positive integer")
        if (
            isinstance(read_timeout_ms, bool)
            or not isinstance(read_timeout_ms, int)
            or read_timeout_ms <= 0
        ):
            raise ValueError("read_timeout_ms must be a positive integer")
        if not isinstance(camera_id, str) or not camera_id.strip():
            raise ValueError("camera_id must be a non-empty string")

        self._cv2 = None
        if capture_factory is None:
            try:
                import cv2
            except ImportError as exc:
                raise RuntimeError(
                    "OpenCV is required for RTSPVideoSource; install the 'vision' extra"
                ) from exc
            self._cv2 = cv2

            def create_capture(source_uri: str, open_timeout: int, read_timeout: int):
                params = [
                    cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                    open_timeout,
                    cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                    read_timeout,
                ]
                return cv2.VideoCapture(source_uri, cv2.CAP_FFMPEG, params)

            capture_factory = create_capture

        self._capture = capture_factory(uri, open_timeout_ms, read_timeout_ms)
        if not self._capture.isOpened():
            self._capture.release()
            raise RuntimeError("could not open RTSP stream")
        if self._cv2 is not None:
            self._capture.set(self._cv2.CAP_PROP_BUFFERSIZE, 1)

        self.camera_id = camera_id
        self.session_id = uuid4()
        self._frame_number = 0
        self._closed = False
        if timestamp_factory is None:
            def create_timestamp() -> datetime:
                return datetime.now(UTC)
            timestamp_factory = create_timestamp
        self._timestamp_factory = timestamp_factory

    def read(self) -> Frame | None:
        if self._closed:
            return None
        success, image = self._capture.read()
        if not success or image is None:
            return None
        timestamp = self._timestamp_factory()
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("RTSP frame timestamp must be timezone-aware")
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

    def __enter__(self) -> RTSPVideoSource:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
