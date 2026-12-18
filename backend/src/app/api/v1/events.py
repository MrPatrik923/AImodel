"""Crossing-event journal and aggregate counters."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, permission_required
from app.api.schemas import DirectionStats, EventResponse, PageResponse
from app.db.models import User
from app.repositories.events import EventRepository
from linecrossing.domain import CrossingDirection

router = APIRouter(tags=["crossing events"])


@router.get("/events", response_model=PageResponse)
def list_events(
    camera_id: UUID | None = None,
    line_id: UUID | None = None,
    direction: CrossingDirection | None = None,
    crossed_from: datetime | None = None,
    crossed_to: datetime | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("events:read")),
) -> PageResponse:
    try:
        records, total = EventRepository(session).list(
            camera_id=camera_id,
            line_id=line_id,
            direction=direction,
            crossed_from=crossed_from,
            crossed_to=crossed_to,
            offset=offset,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    items = [
        EventResponse(
            event_id=record.event_id,
            camera_id=record.camera_id,
            line_id=record.line_id,
            camera_session_id=record.camera_session_id,
            track_id=record.track_id,
            direction=record.direction,
            crossed_at=record.crossed_at,
            confirmed_at=record.confirmed_at,
            confidence=record.confidence,
        )
        for record in records
    ]
    return PageResponse(items=items, total=total, offset=offset, limit=limit)


@router.get("/stats/crossings", response_model=DirectionStats)
def crossing_stats(
    camera_id: UUID | None = None,
    line_id: UUID | None = None,
    crossed_from: datetime | None = None,
    crossed_to: datetime | None = None,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("stats:read")),
) -> DirectionStats:
    try:
        counts = EventRepository(session).count_by_direction(
            camera_id=camera_id,
            line_id=line_id,
            crossed_from=crossed_from,
            crossed_to=crossed_to,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    a_to_b = counts.get(CrossingDirection.A_TO_B.value, 0)
    b_to_a = counts.get(CrossingDirection.B_TO_A.value, 0)
    return DirectionStats(a_to_b=a_to_b, b_to_a=b_to_a, total=a_to_b + b_to_a)
