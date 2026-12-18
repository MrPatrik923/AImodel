"""Virtual-line CRUD endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, permission_required
from app.api.schemas import LineCreate, LineResponse, LineUpdate, PageResponse
from app.db.models import User
from app.repositories.cameras import CameraRepository
from app.repositories.lines import VirtualLineRepository
from app.security.audit import record_audit

router = APIRouter(prefix="/cameras/{camera_id}/lines", tags=["virtual lines"])


def _line_response(line) -> LineResponse:
    return LineResponse(
        id=line.id,
        camera_id=line.camera_id,
        name=line.name,
        start_normalized=(line.x1_normalized, line.y1_normalized),
        end_normalized=(line.x2_normalized, line.y2_normalized),
        enabled_directions=line.enabled_directions,
        dead_band_px=line.dead_band_px,
        confirmation_observations=line.confirmation_observations,
        cooldown_seconds=line.cooldown_seconds,
        is_active=line.is_active,
        created_at=line.created_at,
        updated_at=line.updated_at,
    )


def _ensure_camera(session: Session, camera_id: UUID) -> None:
    if CameraRepository(session).get(camera_id) is None:
        raise HTTPException(status_code=404, detail="Camera not found")


@router.get("", response_model=PageResponse)
def list_lines(
    camera_id: UUID,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    active_only: bool = False,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("lines:read")),
) -> PageResponse:
    _ensure_camera(session, camera_id)
    repository = VirtualLineRepository(session)
    items = repository.list_by_camera(
        camera_id, offset=offset, limit=limit, active_only=active_only
    )
    total = repository.count_by_camera(camera_id, active_only=active_only)
    return PageResponse(
        items=[_line_response(line) for line in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.post("", response_model=LineResponse, status_code=status.HTTP_201_CREATED)
def create_line(
    camera_id: UUID,
    payload: LineCreate,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("lines:write")),
) -> LineResponse:
    _ensure_camera(session, camera_id)
    try:
        line = VirtualLineRepository(session).create(
            camera_id=camera_id,
            name=payload.name,
            start=payload.start_normalized,
            end=payload.end_normalized,
            enabled_directions=payload.enabled_directions,
            dead_band_px=payload.dead_band_px,
            confirmation_observations=payload.confirmation_observations,
            cooldown_seconds=payload.cooldown_seconds,
        )
        record_audit(
            session,
            actor_user_id=user.id,
            action="line.create",
            resource_type="virtual_line",
            resource_id=str(line.id),
            details={"camera_id": str(camera_id), "name": line.name},
        )
        session.commit()
        session.refresh(line)
        return _line_response(line)
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=404, detail="Camera not found") from exc


@router.patch("/{line_id}", response_model=LineResponse)
def update_line(
    camera_id: UUID,
    line_id: UUID,
    payload: LineUpdate,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("lines:write")),
) -> LineResponse:
    _ensure_camera(session, camera_id)
    repository = VirtualLineRepository(session)
    line = repository.get(line_id)
    if line is None or line.camera_id != camera_id:
        raise HTTPException(status_code=404, detail="Virtual line not found")
    changes = payload.model_dump(exclude_unset=True)
    if "start_normalized" in changes:
        changes["start"] = changes.pop("start_normalized")
    if "end_normalized" in changes:
        changes["end"] = changes.pop("end_normalized")
    try:
        if "start" in changes and "end" not in changes:
            changes["end"] = (line.x2_normalized, line.y2_normalized)
        elif "end" in changes and "start" not in changes:
            changes["start"] = (line.x1_normalized, line.y1_normalized)
        updated = repository.update(line, **changes)
        record_audit(
            session,
            actor_user_id=user.id,
            action="line.update",
            resource_type="virtual_line",
            resource_id=str(line.id),
            details={"changed_fields": sorted(payload.model_fields_set)},
        )
        session.commit()
        session.refresh(updated)
        return _line_response(updated)
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
