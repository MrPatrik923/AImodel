"Stateful, debounced virtual-line crossing detection."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from .domain import (
    CrossingDirection,
    CrossingEvent,
    FrameSize,
    Point,
    TrackObservation,
    VirtualLine,
)
from .geometry import footpoint, line_to_pixels, segments_intersect, signed_distance


@dataclass(slots=True)
class _Sample:
    point: Point
    distance: float
    side: int
    timestamp: datetime
    confidence: float


@dataclass(slots=True)
class _Candidate:
    start_side: int
    target_side: int
    direction: CrossingDirection
    crossed_at: datetime
    confirmations: int
    confidence: float


@dataclass(slots=True)
class _TrackLineState:
    stable_sample: _Sample | None = None
    candidate: _Candidate | None = None
    last_processed_at: datetime | None = None
    last_event_at: datetime | None = None


class CrossingEngine:
    """Detect confirmed crossings independently for each camera/session/line/track."""

    def __init__(self) -> None:
        self._states: dict[tuple[str, UUID, str, int], _TrackLineState] = {}

    @staticmethod
    def _side(distance: float, dead_band_px: float) -> int:
        if distance > dead_band_px:
            return 1
        if distance < -dead_band_px:
            return -1
        return 0

    @staticmethod
    def _interpolate_crossing_time(
        before: _Sample, after: _Sample
    ) -> datetime:
        denominator = before.distance - after.distance
        if denominator == 0.0:
            return after.timestamp
        ratio = before.distance / denominator
        ratio = min(1.0, max(0.0, ratio))
        return before.timestamp + (after.timestamp - before.timestamp) * ratio

    def process(
        self,
        observation: TrackObservation,
        line: VirtualLine,
        frame_size: FrameSize,
    ) -> CrossingEvent | None:
        """Process one track observation and return an event only on confirmation."""
        if observation.camera_id != line.camera_id:
            raise ValueError("track observation and virtual line must belong to the same camera")

        line_start, line_end = line_to_pixels(line, frame_size)
        point = footpoint(observation.bbox)
        distance = signed_distance(point, line_start, line_end)
        side = self._side(distance, line.dead_band_px)
        key = (
            observation.camera_id,
            observation.session_id,
            line.id,
            observation.track_id,
        )
        state = self._states.setdefault(key, _TrackLineState())

        # A duplicate or out-of-order frame must not advance confirmation state.
        if (
            state.last_processed_at is not None
            and observation.timestamp <= state.last_processed_at
        ):
            return None
        state.last_processed_at = observation.timestamp

        sample = _Sample(
            point=point,
            distance=distance,
            side=side,
            timestamp=observation.timestamp,
            confidence=observation.confidence,
        )

        if side == 0:
            # Keep the closest known source-side point for accurate interpolation,
            # but ignore jitter on the opposite side while it remains inside dead band.
            stable = state.stable_sample
            if (
                state.candidate is None
                and stable is not None
                and distance * stable.side > 0.0
            ):
                sample.side = stable.side
                state.stable_sample = sample
            return None

        stable = state.stable_sample
        if stable is None:
            state.stable_sample = sample
            return None

        candidate = state.candidate
        if candidate is not None:
            if side == candidate.target_side:
                candidate.confirmations += 1
                candidate.confidence = min(candidate.confidence, observation.confidence)
                if candidate.confirmations >= line.confirmation_observations:
                    event = CrossingEvent(
                        event_id=uuid4(),
                        camera_id=observation.camera_id,
                        session_id=observation.session_id,
                        line_id=line.id,
                        track_id=observation.track_id,
                        direction=candidate.direction,
                        crossed_at=candidate.crossed_at,
                        confirmed_at=observation.timestamp,
                        confidence=candidate.confidence,
                    )
                    state.last_event_at = candidate.crossed_at
                    state.stable_sample = sample
                    state.candidate = None
                    return event
                return None

            if side == candidate.start_side:
                # The track returned to its original side before confirmation.
                state.stable_sample = sample
                state.candidate = None
            return None

        if side == stable.side:
            state.stable_sample = sample
            return None

        direction = (
            CrossingDirection.A_TO_B
            if stable.side < 0 and side > 0
            else CrossingDirection.B_TO_A
        )
        if direction not in line.enabled_directions:
            state.stable_sample = sample
            return None

        if not segments_intersect(stable.point, point, line_start, line_end):
            # The infinite supporting line may have been crossed outside the
            # configured finite segment. Rebase to the current side without event.
            state.stable_sample = sample
            return None

        crossed_at = self._interpolate_crossing_time(stable, sample)
        if state.last_event_at is not None:
            cooldown_end = state.last_event_at + timedelta(seconds=line.cooldown_seconds)
            if crossed_at < cooldown_end:
                state.stable_sample = sample
                return None

        state.candidate = _Candidate(
            start_side=stable.side,
            target_side=side,
            direction=direction,
            crossed_at=crossed_at,
            confirmations=1,
            confidence=min(stable.confidence, observation.confidence),
        )
        return None

    def on_track_lost(self, camera_id: str, session_id: UUID, track_id: int) -> None:
        """Drop all pending state for one lost track across its configured lines."""
        keys = [
            key
            for key in self._states
            if key[0] == camera_id and key[1] == session_id and key[3] == track_id
        ]
        for key in keys:
            del self._states[key]
