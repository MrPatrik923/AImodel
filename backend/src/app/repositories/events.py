"""Crossing-event persistence, filtering and idempotent append operations."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import CrossingEvent as CrossingEventRecord
from linecrossing.domain import CrossingDirection, CrossingEvent

from .cameras import _validate_pagination


class EventRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def append(self, event: CrossingEvent) -> tuple[CrossingEventRecord, bool]:
        existing = self._session.get(CrossingEventRecord, event.event_id)
        if existing is not None:
            return existing, False
        try:
            camera_id = UUID(event.camera_id)
            line_id = UUID(event.line_id)
        except ValueError as exc:
            raise ValueError("event camera_id and line_id must be UUID strings") from exc
        record = CrossingEventRecord(
            event_id=event.event_id,
            camera_id=camera_id,
            line_id=line_id,
            camera_session_id=event.session_id,
            track_id=event.track_id,
            direction=event.direction.value,
            crossed_at=event.crossed_at,
            confirmed_at=event.confirmed_at,
            confidence=event.confidence,
        )
        self._session.add(record)
        self._session.flush()
        return record, True

    def list(
        self,
        *,
        camera_id: UUID | None = None,
        line_id: UUID | None = None,
        direction: CrossingDirection | str | None = None,
        crossed_from: datetime | None = None,
        crossed_to: datetime | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> tuple[list[CrossingEventRecord], int]:
        _validate_pagination(offset, limit)
        if crossed_from is not None and _is_naive(crossed_from):
            raise ValueError("crossed_from must be timezone-aware")
        if crossed_to is not None and _is_naive(crossed_to):
            raise ValueError("crossed_to must be timezone-aware")
        if crossed_from is not None and crossed_to is not None and crossed_from > crossed_to:
            raise ValueError("crossed_from must not be later than crossed_to")
        filters = []
        if camera_id is not None:
            filters.append(CrossingEventRecord.camera_id == camera_id)
        if line_id is not None:
            filters.append(CrossingEventRecord.line_id == line_id)
        if direction is not None:
            value = direction.value if isinstance(direction, CrossingDirection) else direction
            if value not in {item.value for item in CrossingDirection}:
                raise ValueError("direction must be a_to_b or b_to_a")
            filters.append(CrossingEventRecord.direction == value)
        if crossed_from is not None:
            filters.append(CrossingEventRecord.crossed_at >= crossed_from)
        if crossed_to is not None:
            filters.append(CrossingEventRecord.crossed_at <= crossed_to)
        total = int(
            self._session.scalar(
                select(func.count()).select_from(CrossingEventRecord).where(*filters)
            )
            or 0
        )
        statement = (
            select(CrossingEventRecord)
            .where(*filters)
            .order_by(CrossingEventRecord.crossed_at.desc(), CrossingEventRecord.event_id.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(self._session.scalars(statement).all()), total

    def count_by_direction(
        self,
        *,
        camera_id: UUID | None = None,
        line_id: UUID | None = None,
        crossed_from: datetime | None = None,
        crossed_to: datetime | None = None,
    ) -> dict[str, int]:
        filters = []
        if camera_id is not None:
            filters.append(CrossingEventRecord.camera_id == camera_id)
        if line_id is not None:
            filters.append(CrossingEventRecord.line_id == line_id)
        if crossed_from is not None:
            filters.append(CrossingEventRecord.crossed_at >= crossed_from)
        if crossed_to is not None:
            filters.append(CrossingEventRecord.crossed_at <= crossed_to)
        rows = self._session.execute(
            select(CrossingEventRecord.direction, func.count())
            .where(*filters)
            .group_by(CrossingEventRecord.direction)
        ).all()
        return {direction: count for direction, count in rows}


def _is_naive(value: datetime) -> bool:
    return value.tzinfo is None or value.utcoffset() is None
