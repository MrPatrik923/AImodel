from datetime import datetime, timedelta, timezone
from uuid import uuid4

from linecrossing.domain import CrossingDirection, CrossingEvent

BASE_TIME = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)


def make_crossing_event(
    seconds=0,
    direction=CrossingDirection.A_TO_B,
    camera_id="camera-1",
    line_id="line-1",
):
    crossed_at = BASE_TIME + timedelta(seconds=seconds)
    return CrossingEvent(
        event_id=uuid4(),
        camera_id=camera_id,
        session_id=uuid4(),
        line_id=line_id,
        track_id=7,
        direction=direction,
        crossed_at=crossed_at,
        confirmed_at=crossed_at + timedelta(milliseconds=100),
        confidence=0.9,
    )
