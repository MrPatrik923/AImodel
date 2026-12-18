"""Camera persistence operations."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Camera


class CameraRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, *, name: str, source_uri_ciphertext: bytes, source_display: str) -> Camera:
        if not name.strip():
            raise ValueError("camera name cannot be empty")
        if not source_uri_ciphertext:
            raise ValueError("encrypted source URI cannot be empty")
        camera = Camera(
            name=name.strip(),
            source_uri_ciphertext=source_uri_ciphertext,
            source_display=source_display,
            is_active=True,
        )
        self._session.add(camera)
        self._session.flush()
        return camera

    def get(self, camera_id: UUID) -> Camera | None:
        return self._session.get(Camera, camera_id)

    def list(
        self, *, offset: int = 0, limit: int = 100, active_only: bool = False
    ) -> list[Camera]:
        _validate_pagination(offset, limit)
        statement = select(Camera).order_by(Camera.name, Camera.id)
        if active_only:
            statement = statement.where(Camera.is_active.is_(True))
        return list(self._session.scalars(statement.offset(offset).limit(limit)).all())

    def update(
        self,
        camera: Camera,
        *,
        name: str | None = None,
        source_uri_ciphertext: bytes | None = None,
        source_display: str | None = None,
        is_active: bool | None = None,
    ) -> Camera:
        if name is not None:
            if not name.strip():
                raise ValueError("camera name cannot be empty")
            camera.name = name.strip()
        if source_uri_ciphertext is not None:
            if not source_uri_ciphertext:
                raise ValueError("encrypted source URI cannot be empty")
            camera.source_uri_ciphertext = source_uri_ciphertext
        if source_display is not None:
            camera.source_display = source_display
        if is_active is not None:
            camera.is_active = is_active
        self._session.flush()
        return camera


def _validate_pagination(offset: int, limit: int) -> None:
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
