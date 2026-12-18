"""Contracts shared by the video source, detector, tracker and pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from collections.abc import Sequence
from typing import Any, Protocol
from uuid import UUID

from .domain import Detection, FrameSize, TrackObservation


@dataclass(frozen=True, slots=True)
class Frame:
    camera_id: str
    session_id: UUID
    frame_number: int
    timestamp: datetime
    image: Any

    def __post_init__(self) -> None:
        if not isinstance(self.camera_id, str) or not self.camera_id.strip():
            raise ValueError("camera_id must be a non-empty string")
        if not isinstance(self.session_id, UUID):
            raise ValueError("session_id must be a UUID")
        if (
            isinstance(self.frame_number, bool)
            or not isinstance(self.frame_number, int)
            or self.frame_number < 0
        ):
            raise ValueError("frame_number must be a non-negative integer")
        if (
            not isinstance(self.timestamp, datetime)
            or self.timestamp.tzinfo is None
            or self.timestamp.utcoffset() is None
        ):
            raise ValueError("timestamp must be timezone-aware")
        if self.image is None:
            raise ValueError("image cannot be None")


@dataclass(frozen=True, slots=True)
class TrackerUpdate:
    observations: tuple[TrackObservation, ...]
    lost_track_ids: tuple[int, ...]

    def __post_init__(self) -> None:
        observations = tuple(self.observations)
        lost_track_ids = tuple(self.lost_track_ids)
        if not all(isinstance(item, TrackObservation) for item in observations):
            raise ValueError("observations must contain TrackObservation instances")
        if any(
            isinstance(track_id, bool) or not isinstance(track_id, int) or track_id < 0
            for track_id in lost_track_ids
        ):
            raise ValueError("lost_track_ids must contain non-negative integers")
        if len(set(lost_track_ids)) != len(lost_track_ids):
            raise ValueError("lost_track_ids cannot contain duplicates")
        active_ids = {item.track_id for item in observations}
        if active_ids.intersection(lost_track_ids):
            raise ValueError("a track cannot be both active and lost in one update")
        object.__setattr__(self, "observations", observations)
        object.__setattr__(self, "lost_track_ids", lost_track_ids)


class VideoSource(Protocol):
    def read(self) -> Frame | None: ...

    def close(self) -> None: ...


class PersonDetector(Protocol):
    def detect(self, frame: Frame) -> Sequence[Detection]: ...


class MultiObjectTracker(Protocol):
    def update(
        self, detections: Sequence[Detection], timestamp: datetime, frame_size: FrameSize
    ) -> TrackerUpdate: ...

    def reset(self) -> None: ...
