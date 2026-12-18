"""Offline video runner and command-line entry point."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .domain import CrossingDirection, CrossingEvent, Point, VirtualLine
from .interfaces import VideoSource


@dataclass(frozen=True, slots=True)
class RunSummary:
    frames_processed: int
    events_written: int


def _event_payload(event: CrossingEvent) -> dict[str, Any]:
    return {
        "event_id": str(event.event_id),
        "camera_id": event.camera_id,
        "session_id": str(event.session_id),
        "line_id": event.line_id,
        "track_id": event.track_id,
        "direction": event.direction.value,
        "crossed_at": event.crossed_at.isoformat(),
        "confirmed_at": event.confirmed_at.isoformat(),
        "confidence": event.confidence,
    }


def run_video(source: VideoSource, pipeline: Any, output_path: str | Path) -> RunSummary:
    """Process a source to EOF and persist every emitted crossing as one JSONL row."""
    path = Path(output_path).expanduser()
    frames_processed = 0
    events_written = 0
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as output_file:
            while True:
                frame = source.read()
                if frame is None:
                    break
                frames_processed += 1
                events = pipeline.process(frame)
                for event in events:
                    output_file.write(
                        json.dumps(_event_payload(event), ensure_ascii=False, allow_nan=False)
                        + "\n"
                    )
                    events_written += 1
    finally:
        source.close()
    return RunSummary(frames_processed, events_written)


def _build_line(camera_id: str, data: dict[str, Any]) -> VirtualLine:
    try:
        start = Point(float(data["start_normalized"][0]), float(data["start_normalized"][1]))
        end = Point(float(data["end_normalized"][0]), float(data["end_normalized"][1]))
        directions = frozenset(CrossingDirection(value) for value in data["enabled_directions"])
        return VirtualLine(
            id=str(data["line_id"]),
            camera_id=camera_id,
            start_normalized=start,
            end_normalized=end,
            enabled_directions=directions,
            dead_band_px=float(data.get("dead_band_px", 3.0)),
            confirmation_observations=int(data.get("confirmation_observations", 2)),
            cooldown_seconds=float(data.get("cooldown_seconds", 1.0)),
        )
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise ValueError(f"invalid virtual line configuration: {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="line-crossing",
        description="Count people crossing a configured virtual line in a local video file.",
    )
    parser.add_argument("--video", required=True, help="Path to a local video file")
    parser.add_argument("--camera-id", required=True, help="Camera identifier for this source")
    parser.add_argument("--config", required=True, help="Path to a JSON line configuration")
    parser.add_argument("--model", required=True, help="Local RT-DETRv2 checkpoint directory")
    parser.add_argument("--output", required=True, help="Output path for JSONL crossing events")
    parser.add_argument("--device", default=None, help="PyTorch device, e.g. cpu or cuda")
    parser.add_argument("--frame-rate", type=int, default=30, help="ByteTrack frame-rate setting")
    args = parser.parse_args(argv)

    try:
        config_path = Path(args.config).expanduser()
        config = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("top-level config must be a JSON object")
        line_data = config.get("line")
        if not isinstance(line_data, dict):
            raise ValueError("config must contain a line object")
        line = _build_line(args.camera_id, line_data)

        from .detectors.rtdetrv2 import RTDETRv2Detector
        from .pipeline import VisionPipeline
        from .trackers.bytetrack import ByteTrackAdapter
        from .video import VideoFileSource

        detector_config = config.get("detector", {})
        tracker_config = config.get("tracker", {})
        detector = RTDETRv2Detector.from_pretrained(
            args.model,
            device=args.device,
            person_class_id=detector_config.get("person_class_id"),
            confidence_threshold=float(detector_config.get("confidence_threshold", 0.25)),
        )
        source = VideoFileSource(args.video, args.camera_id)
        try:
            tracker = ByteTrackAdapter.from_official(
                args.camera_id,
                source.session_id,
                track_thresh=float(tracker_config.get("track_thresh", 0.5)),
                track_buffer=int(tracker_config.get("track_buffer", 30)),
                match_thresh=float(tracker_config.get("match_thresh", 0.8)),
                mot20=bool(tracker_config.get("mot20", False)),
                frame_rate=args.frame_rate,
            )
            pipeline = VisionPipeline(
                detector,
                tracker,
                lambda camera_id: [line] if camera_id == line.camera_id else [],
            )
            summary = run_video(source, pipeline, args.output)
        except Exception:
            source.close()
            raise
    except (OSError, RuntimeError, ValueError, TypeError, json.JSONDecodeError) as exc:
        parser.exit(2, f"{parser.prog}: error: {exc}\n")

    print(json.dumps(asdict(summary), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
