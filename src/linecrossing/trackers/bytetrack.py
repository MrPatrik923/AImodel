"""Adapter for the official FoundationVision ByteTrack tracker interface."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from datetime import datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID

from linecrossing.domain import BoundingBox, Detection, FrameSize, TrackObservation
from linecrossing.interfaces import TrackerUpdate


class ByteTrackAdapter:
    """Wrap BYTETracker and return project-owned track records.

    Detector boxes are supplied in original-frame pixel coordinates. The input
    and source image sizes are set to the same (height, width), giving ByteTrack
    a unit scale factor.
    """

    def __init__(
        self,
        tracker: Any,
        camera_id: str,
        session_id: UUID,
        *,
        tracker_factory: Callable[[], Any] | None = None,
    ) -> None:
        if not isinstance(camera_id, str) or not camera_id.strip():
            raise ValueError("camera_id must be a non-empty string")
        if not isinstance(session_id, UUID):
            raise ValueError("session_id must be a UUID")
        if tracker is None:
            raise ValueError("tracker instance is required")
        self._tracker = tracker
        self.camera_id = camera_id
        self.session_id = session_id
        self._tracker_factory = tracker_factory
        self._frame_number = 0
        self._last_timestamp: datetime | None = None
        self._active_track_ids: set[int] = set()

    @classmethod
    def from_official(
        cls,
        camera_id: str,
        session_id: UUID,
        *,
        track_thresh: float = 0.5,
        track_buffer: int = 30,
        match_thresh: float = 0.8,
        mot20: bool = False,
        frame_rate: int = 30,
    ) -> ByteTrackAdapter:
        """Create an adapter around FoundationVision's BYTETracker class.

        Install the official ByteTrack repository and its dependencies separately.
        """
        try:
            from yolox.tracker.byte_tracker import BYTETracker
        except ImportError as exc:
            raise RuntimeError(
                "official ByteTrack is not installed; install FoundationVision/ByteTrack"
            ) from exc

        if not math.isfinite(track_thresh) or not 0.0 <= track_thresh <= 1.0:
            raise ValueError("track_thresh must be between 0 and 1")
        if not math.isfinite(match_thresh) or not 0.0 <= match_thresh <= 1.0:
            raise ValueError("match_thresh must be between 0 and 1")
        if isinstance(track_buffer, bool) or not isinstance(track_buffer, int) or track_buffer <= 0:
            raise ValueError("track_buffer must be a positive integer")
        if isinstance(frame_rate, bool) or not isinstance(frame_rate, int) or frame_rate <= 0:
            raise ValueError("frame_rate must be a positive integer")

        args = SimpleNamespace(
            track_thresh=float(track_thresh),
            track_buffer=track_buffer,
            match_thresh=float(match_thresh),
            mot20=bool(mot20),
        )
        def factory() -> Any:
            return BYTETracker(args, frame_rate=frame_rate)

        return cls(factory(), camera_id, session_id, tracker_factory=factory)

    @property
    def frame_number(self) -> int:
        return self._frame_number

    @staticmethod
    def _validate_timestamp(timestamp: datetime) -> None:
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("timestamp must be timezone-aware")

    @staticmethod
    def _track_fields(track: Any) -> tuple[int, Sequence[float], float]:
        try:
            track_id = int(track.track_id)
            bbox = track.tlbr
            confidence = float(track.score)
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError("ByteTrack outputs must expose track_id, tlbr and score") from exc
        if track_id < 0:
            raise ValueError("ByteTrack track_id must be non-negative")
        if len(bbox) != 4:
            raise ValueError("ByteTrack tlbr must contain four coordinates")
        return track_id, bbox, confidence

    def update(
        self,
        detections: Sequence[Detection],
        timestamp: datetime,
        frame_size: FrameSize,
    ) -> TrackerUpdate:
        self._validate_timestamp(timestamp)
        if self._last_timestamp is not None and timestamp <= self._last_timestamp:
            raise ValueError("timestamps must be strictly increasing")
        if not isinstance(frame_size, FrameSize):
            raise ValueError("frame_size must be a FrameSize")

        try:
            import numpy as np
        except ImportError as exc:
            raise RuntimeError("ByteTrack adapter requires NumPy") from exc

        rows = [
            [
                detection.bbox.x1,
                detection.bbox.y1,
                detection.bbox.x2,
                detection.bbox.y2,
                detection.confidence,
            ]
            for detection in detections
        ]
        detection_array = np.asarray(rows, dtype=np.float32).reshape((-1, 5))
        image_info = (frame_size.height, frame_size.width)
        tracks = self._tracker.update(detection_array, image_info, image_info)

        observations: list[TrackObservation] = []
        current_track_ids: set[int] = set()
        for track in tracks:
            track_id, raw_bbox, confidence = self._track_fields(track)
            if track_id in current_track_ids:
                raise ValueError(f"ByteTrack returned duplicate track id {track_id}")
            bbox_values = tuple(float(value) for value in raw_bbox)
            if not all(math.isfinite(value) for value in (*bbox_values, confidence)):
                raise ValueError("ByteTrack outputs must be finite")
            bbox = BoundingBox(*bbox_values)
            observations.append(
                TrackObservation(
                    camera_id=self.camera_id,
                    session_id=self.session_id,
                    track_id=track_id,
                    frame_number=self._frame_number,
                    timestamp=timestamp,
                    bbox=bbox,
                    confidence=confidence,
                )
            )
            current_track_ids.add(track_id)

        # A track absent from the current active output cannot confirm a pending
        # crossing. The engine is reset for it and re-establishes the side on return.
        lost_track_ids = tuple(sorted(self._active_track_ids - current_track_ids))
        self._active_track_ids = current_track_ids
        self._last_timestamp = timestamp
        self._frame_number += 1
        return TrackerUpdate(tuple(observations), lost_track_ids)

    def reset(self) -> None:
        """Reset tracker state before processing a new camera session."""
        if self._tracker_factory is not None:
            self._tracker = self._tracker_factory()
        else:
            reset = getattr(self._tracker, "reset", None)
            if not callable(reset):
                raise RuntimeError(
                    "this ByteTrack instance cannot be reset; create a new adapter"
                )
            reset()
        self._frame_number = 0
        self._last_timestamp = None
        self._active_track_ids.clear()
