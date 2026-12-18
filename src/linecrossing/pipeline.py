"""Orchestrate detection, tracking and geometric line-crossing evaluation."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from .crossing import CrossingEngine
from .domain import CrossingEvent, FrameSize, VirtualLine
from .interfaces import Frame, MultiObjectTracker, PersonDetector, TrackerUpdate


class VisionPipeline:
    def __init__(
        self,
        detector: PersonDetector,
        tracker: MultiObjectTracker,
        line_provider: Callable[[str], Iterable[VirtualLine]],
        crossing_engine: CrossingEngine | None = None,
    ) -> None:
        self._detector = detector
        self._tracker = tracker
        self._line_provider = line_provider
        self._crossing_engine = crossing_engine or CrossingEngine()

    @staticmethod
    def _frame_size(frame: Frame) -> FrameSize:
        shape = getattr(frame.image, "shape", None)
        if shape is None or len(shape) < 2:
            raise ValueError("frame image must expose a shape with height and width")
        return FrameSize(width=int(shape[1]), height=int(shape[0]))

    def process(self, frame: Frame) -> list[CrossingEvent]:
        frame_size = self._frame_size(frame)
        detections = tuple(self._detector.detect(frame))
        update = self._tracker.update(detections, frame.timestamp, frame_size)
        if not isinstance(update, TrackerUpdate):
            raise TypeError("tracker.update must return TrackerUpdate")

        for track_id in update.lost_track_ids:
            self._crossing_engine.on_track_lost(frame.camera_id, frame.session_id, track_id)

        lines = tuple(self._line_provider(frame.camera_id))
        if any(line.camera_id != frame.camera_id for line in lines):
            raise ValueError("line provider returned a line for a different camera")

        events: list[CrossingEvent] = []
        for observation in update.observations:
            if (
                observation.camera_id != frame.camera_id
                or observation.session_id != frame.session_id
            ):
                raise ValueError(
                    "tracker observation does not belong to the current camera session"
                )
            if (
                observation.frame_number != frame.frame_number
                or observation.timestamp != frame.timestamp
            ):
                raise ValueError(
                    "tracker observation must preserve current frame number and timestamp"
                )
            for line in lines:
                event = self._crossing_engine.process(observation, line, frame_size)
                if event is not None:
                    events.append(event)
        return events
