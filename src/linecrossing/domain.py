"""Validated domain types for video-based line-crossing detection."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


def _finite_number(name: str, value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")


def _non_empty_text(name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")


def _aware_datetime(name: str, value: datetime) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")


def _confidence(value: float) -> None:
    _finite_number("confidence", value)
    if not 0.0 <= value <= 1.0:
        raise ValueError("confidence must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class FrameSize:
    width: int
    height: int

    def __post_init__(self) -> None:
        for name, value in (("width", self.width), ("height", self.height)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")


@dataclass(frozen=True, slots=True)
class Point:
    x: float
    y: float

    def __post_init__(self) -> None:
        _finite_number("x", self.x)
        _finite_number("y", self.y)


@dataclass(frozen=True, slots=True)
class BoundingBox:
    x1: float
    y1: float
    x2: float
    y2: float

    def __post_init__(self) -> None:
        for name, value in (("x1", self.x1), ("y1", self.y1), ("x2", self.x2), ("y2", self.y2)):
            _finite_number(name, value)
        if self.x2 <= self.x1 or self.y2 <= self.y1:
            raise ValueError("bounding box must have positive width and height")


@dataclass(frozen=True, slots=True)
class Detection:
    bbox: BoundingBox
    confidence: float
    class_id: int

    def __post_init__(self) -> None:
        if not isinstance(self.bbox, BoundingBox):
            raise ValueError("bbox must be a BoundingBox")
        _confidence(self.confidence)
        if (
            isinstance(self.class_id, bool)
            or not isinstance(self.class_id, int)
            or self.class_id < 0
        ):
            raise ValueError("class_id must be a non-negative integer")


class CrossingDirection(StrEnum):
    A_TO_B = "a_to_b"
    B_TO_A = "b_to_a"


@dataclass(frozen=True, slots=True)
class VirtualLine:
    id: str
    camera_id: str
    start_normalized: Point
    end_normalized: Point
    enabled_directions: frozenset[CrossingDirection]
    dead_band_px: float
    confirmation_observations: int
    cooldown_seconds: float

    def __post_init__(self) -> None:
        _non_empty_text("id", self.id)
        _non_empty_text("camera_id", self.camera_id)
        if (
            not isinstance(self.start_normalized, Point)
            or not isinstance(self.end_normalized, Point)
        ):
            raise ValueError("line endpoints must be Point instances")
        for name, point in (
            ("start_normalized", self.start_normalized),
            ("end_normalized", self.end_normalized),
        ):
            if not 0.0 <= point.x <= 1.0 or not 0.0 <= point.y <= 1.0:
                raise ValueError(f"{name} coordinates must be within [0, 1]")
        if self.start_normalized == self.end_normalized:
            raise ValueError("virtual line endpoints must be different")
        directions = frozenset(self.enabled_directions)
        if not directions or not all(isinstance(item, CrossingDirection) for item in directions):
            raise ValueError("enabled_directions must contain at least one CrossingDirection")
        object.__setattr__(self, "enabled_directions", directions)
        _finite_number("dead_band_px", self.dead_band_px)
        if self.dead_band_px < 0:
            raise ValueError("dead_band_px cannot be negative")
        if (
            isinstance(self.confirmation_observations, bool)
            or not isinstance(self.confirmation_observations, int)
            or self.confirmation_observations < 2
        ):
            raise ValueError("confirmation_observations must be an integer of at least 2")
        _finite_number("cooldown_seconds", self.cooldown_seconds)
        if self.cooldown_seconds < 0:
            raise ValueError("cooldown_seconds cannot be negative")


@dataclass(frozen=True, slots=True)
class TrackObservation:
    camera_id: str
    session_id: UUID
    track_id: int
    frame_number: int
    timestamp: datetime
    bbox: BoundingBox
    confidence: float

    def __post_init__(self) -> None:
        _non_empty_text("camera_id", self.camera_id)
        if not isinstance(self.session_id, UUID):
            raise ValueError("session_id must be a UUID")
        if (
            isinstance(self.track_id, bool)
            or not isinstance(self.track_id, int)
            or self.track_id < 0
        ):
            raise ValueError("track_id must be a non-negative integer")
        if (
            isinstance(self.frame_number, bool)
            or not isinstance(self.frame_number, int)
            or self.frame_number < 0
        ):
            raise ValueError("frame_number must be a non-negative integer")
        _aware_datetime("timestamp", self.timestamp)
        if not isinstance(self.bbox, BoundingBox):
            raise ValueError("bbox must be a BoundingBox")
        _confidence(self.confidence)


@dataclass(frozen=True, slots=True)
class CrossingEvent:
    event_id: UUID
    camera_id: str
    session_id: UUID
    line_id: str
    track_id: int
    direction: CrossingDirection
    crossed_at: datetime
    confirmed_at: datetime
    confidence: float

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, UUID) or not isinstance(self.session_id, UUID):
            raise ValueError("event_id and session_id must be UUID instances")
        _non_empty_text("camera_id", self.camera_id)
        _non_empty_text("line_id", self.line_id)
        if (
            isinstance(self.track_id, bool)
            or not isinstance(self.track_id, int)
            or self.track_id < 0
        ):
            raise ValueError("track_id must be a non-negative integer")
        if not isinstance(self.direction, CrossingDirection):
            raise ValueError("direction must be a CrossingDirection")
        _aware_datetime("crossed_at", self.crossed_at)
        _aware_datetime("confirmed_at", self.confirmed_at)
        if self.confirmed_at < self.crossed_at:
            raise ValueError("confirmed_at cannot be earlier than crossed_at")
        _confidence(self.confidence)
