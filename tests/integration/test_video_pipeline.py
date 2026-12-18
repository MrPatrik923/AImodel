import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from linecrossing.cli import RunSummary, run_video
from linecrossing.domain import CrossingDirection, CrossingEvent
from linecrossing.interfaces import Frame

BASE_TIME = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)
SESSION_ID = uuid4()


def make_event():
    return CrossingEvent(
        event_id=uuid4(),
        camera_id="camera-1",
        session_id=SESSION_ID,
        line_id="line-1",
        track_id=7,
        direction=CrossingDirection.A_TO_B,
        crossed_at=BASE_TIME + timedelta(milliseconds=500),
        confirmed_at=BASE_TIME + timedelta(seconds=1),
        confidence=0.9,
    )


def make_frame(frame_number):
    return Frame(
        camera_id="camera-1",
        session_id=SESSION_ID,
        frame_number=frame_number,
        timestamp=BASE_TIME + timedelta(seconds=frame_number),
        image=object(),
    )


class FakeSource:
    def __init__(self, frames):
        self.frames = list(frames)
        self.closed = False

    def read(self):
        if not self.frames:
            return None
        return self.frames.pop(0)

    def close(self):
        self.closed = True


class FakePipeline:
    def __init__(self, event):
        self.event = event
        self.seen_frames = []

    def process(self, frame):
        self.seen_frames.append(frame.frame_number)
        if frame.frame_number == 1:
            return [self.event]
        return []


def test_offline_runner_writes_one_jsonl_event_and_returns_summary(tmp_path: Path):
    event = make_event()
    source = FakeSource([make_frame(0), make_frame(1), make_frame(2)])
    pipeline = FakePipeline(event)
    output_path = tmp_path / "events" / "crossings.jsonl"

    summary = run_video(source, pipeline, output_path)

    assert summary == RunSummary(frames_processed=3, events_written=1)
    assert pipeline.seen_frames == [0, 1, 2]
    assert source.closed
    rows = [json.loads(line) for line in output_path.read_text().splitlines()]
    assert rows == [
        {
            "event_id": str(event.event_id),
            "camera_id": "camera-1",
            "session_id": str(SESSION_ID),
            "line_id": "line-1",
            "track_id": 7,
            "direction": "a_to_b",
            "crossed_at": "2026-12-18T12:00:00.500000+00:00",
            "confirmed_at": "2026-12-18T12:00:01+00:00",
            "confidence": 0.9,
        }
    ]


def test_offline_runner_closes_source_when_pipeline_raises(tmp_path: Path):
    class FailingPipeline:
        def process(self, frame):
            raise RuntimeError("synthetic inference failure")

    source = FakeSource([make_frame(0)])
    with pytest.raises(RuntimeError, match="synthetic inference failure"):
        run_video(source, FailingPipeline(), tmp_path / "events.jsonl")
    assert source.closed


def test_offline_runner_creates_parent_directory_for_output(tmp_path: Path):
    source = FakeSource([])
    pipeline = FakePipeline(make_event())
    output_path = tmp_path / "new" / "nested" / "events.jsonl"

    summary = run_video(source, pipeline, output_path)

    assert summary.events_written == 0
    assert output_path.exists()
    assert output_path.read_text() == ""
