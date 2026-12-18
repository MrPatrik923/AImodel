"""Virtual-line persistence operations."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import VirtualLine
from linecrossing.domain import CrossingDirection

from .cameras import _validate_pagination


class VirtualLineRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self,
        *,
        camera_id: UUID,
        name: str,
        start: tuple[float, float],
        end: tuple[float, float],
        enabled_directions: list[CrossingDirection],
        dead_band_px: float,
        confirmation_observations: int,
        cooldown_seconds: float,
    ) -> VirtualLine:
        if not name.strip():
            raise ValueError("line name cannot be empty")
        if len(start) != 2 or len(end) != 2:
            raise ValueError("line endpoints must contain x and y")
        if not enabled_directions:
            raise ValueError("at least one crossing direction must be enabled")
        if start == end:
            raise ValueError("line endpoints must be different")
        line = VirtualLine(
            camera_id=camera_id,
            name=name.strip(),
            x1_normalized=float(start[0]),
            y1_normalized=float(start[1]),
            x2_normalized=float(end[0]),
            y2_normalized=float(end[1]),
            enabled_directions=[direction.value for direction in enabled_directions],
            dead_band_px=dead_band_px,
            confirmation_observations=confirmation_observations,
            cooldown_seconds=cooldown_seconds,
            is_active=True,
        )
        self._session.add(line)
        self._session.flush()
        return line

    def get(self, line_id: UUID) -> VirtualLine | None:
        return self._session.get(VirtualLine, line_id)

    def list_by_camera(
        self,
        camera_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        active_only: bool = False,
    ) -> list[VirtualLine]:
        _validate_pagination(offset, limit)
        statement = (
            select(VirtualLine)
            .where(VirtualLine.camera_id == camera_id)
            .order_by(VirtualLine.name, VirtualLine.id)
        )
        if active_only:
            statement = statement.where(VirtualLine.is_active.is_(True))
        return list(self._session.scalars(statement.offset(offset).limit(limit)).all())

    def count_by_camera(self, camera_id: UUID, *, active_only: bool = False) -> int:
        statement = select(func.count()).select_from(VirtualLine).where(
            VirtualLine.camera_id == camera_id
        )
        if active_only:
            statement = statement.where(VirtualLine.is_active.is_(True))
        return int(self._session.scalar(statement) or 0)

    def update(self, line: VirtualLine, **changes) -> VirtualLine:
        allowed = {
            "name", "start", "end", "enabled_directions", "dead_band_px",
            "confirmation_observations", "cooldown_seconds", "is_active",
        }
        unexpected = set(changes) - allowed
        if unexpected:
            raise ValueError(f"unsupported virtual line fields: {sorted(unexpected)}")
        if "name" in changes:
            value = changes["name"]
            if not isinstance(value, str) or not value.strip():
                raise ValueError("line name cannot be empty")
            line.name = value.strip()
        if "start" in changes:
            line.x1_normalized, line.y1_normalized = map(float, changes["start"])
        if "end" in changes:
            line.x2_normalized, line.y2_normalized = map(float, changes["end"])
        if "enabled_directions" in changes:
            directions = changes["enabled_directions"]
            if not directions:
                raise ValueError("at least one crossing direction must be enabled")
            line.enabled_directions = [item.value for item in directions]
        for field in ("dead_band_px", "confirmation_observations", "cooldown_seconds", "is_active"):
            if field in changes:
                setattr(line, field, changes[field])
        if line.x1_normalized == line.x2_normalized and line.y1_normalized == line.y2_normalized:
            raise ValueError("line endpoints must be different")
        self._session.flush()
        return line
