"""Camera CRUD endpoints. Camera credentials are never included in responses."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, permission_required
from app.api.schemas import (
    CameraCreate,
    CameraResponse,
    CameraRuntimeStatus,
    CameraUpdate,
    PageResponse,
)
from app.db.models import Camera, User
from app.repositories.cameras import CameraRepository
from app.security.audit import record_audit
from app.security.secrets import CameraSecretCipher, mask_source_uri
from app.workers.worker import WorkerSnapshot

router = APIRouter(prefix="/cameras", tags=["cameras"])


def _get_camera_or_404(session: Session, camera_id: UUID) -> Camera:
    camera = CameraRepository(session).get(camera_id)
    if camera is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    return camera


def _cipher(request: Request) -> CameraSecretCipher:
    key = request.app.state.settings.secret_encryption_key
    if key is None:
        raise HTTPException(status_code=503, detail="Camera secret encryption is not configured")
    return CameraSecretCipher(key.get_secret_value())


@router.get("", response_model=PageResponse)
def list_cameras(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    active_only: bool = False,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("cameras:read")),
) -> PageResponse:
    repository = CameraRepository(session)
    items = repository.list(offset=offset, limit=limit, active_only=active_only)
    statement = select(func.count()).select_from(Camera)
    if active_only:
        statement = statement.where(Camera.is_active.is_(True))
    total = int(session.scalar(statement) or 0)
    return PageResponse(
        items=[CameraResponse.model_validate(camera) for camera in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.post("", response_model=CameraResponse, status_code=status.HTTP_201_CREATED)
def create_camera(
    payload: CameraCreate,
    request: Request,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("cameras:write")),
) -> CameraResponse:
    cipher = _cipher(request)
    try:
        display = mask_source_uri(payload.source_uri)
        encrypted = cipher.encrypt(payload.source_uri)
        camera = CameraRepository(session).create(
            name=payload.name,
            source_uri_ciphertext=encrypted,
            source_display=display,
        )
        record_audit(
            session,
            actor_user_id=user.id,
            action="camera.create",
            resource_type="camera",
            resource_id=str(camera.id),
            details={"name": camera.name, "source_display": camera.source_display},
        )
        session.commit()
        session.refresh(camera)
        return CameraResponse.model_validate(camera)
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="Camera name already exists") from exc
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{camera_id}", response_model=CameraResponse)
def get_camera(
    camera_id: UUID,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("cameras:read")),
) -> CameraResponse:
    return CameraResponse.model_validate(_get_camera_or_404(session, camera_id))


@router.patch("/{camera_id}", response_model=CameraResponse)
def update_camera(
    camera_id: UUID,
    payload: CameraUpdate,
    request: Request,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("cameras:write")),
) -> CameraResponse:
    camera = _get_camera_or_404(session, camera_id)
    changes = payload.model_dump(exclude_unset=True)
    encrypted_uri = None
    new_display = None
    if "source_uri" in changes:
        source_uri = changes.pop("source_uri")
        try:
            new_display = mask_source_uri(source_uri)
            encrypted_uri = _cipher(request).encrypt(source_uri)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        updated = CameraRepository(session).update(
            camera,
            source_uri_ciphertext=encrypted_uri,
            source_display=new_display,
            **changes,
        )
        record_audit(
            session,
            actor_user_id=user.id,
            action="camera.update",
            resource_type="camera",
            resource_id=str(camera.id),
            details={"changed_fields": sorted(payload.model_fields_set)},
        )
        session.commit()
        session.refresh(updated)
        if encrypted_uri is not None or changes.get("is_active") is False:
            worker = request.app.state.runtime_manager.get_worker(str(camera_id))
            if worker is not None:
                worker.stop()
        return CameraResponse.model_validate(updated)
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="Camera name already exists") from exc


@router.delete("/{camera_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_camera(
    camera_id: UUID,
    request: Request,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("cameras:write")),
) -> Response:
    camera = _get_camera_or_404(session, camera_id)
    CameraRepository(session).update(camera, is_active=False)
    record_audit(
        session,
        actor_user_id=user.id,
        action="camera.deactivate",
        resource_type="camera",
        resource_id=str(camera.id),
    )
    session.commit()
    worker = request.app.state.runtime_manager.get_worker(str(camera_id))
    if worker is not None:
        worker.stop()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{camera_id}/start", response_model=CameraRuntimeStatus)
def start_camera(
    camera_id: UUID,
    request: Request,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("cameras:write")),
) -> CameraRuntimeStatus:
    camera = _get_camera_or_404(session, camera_id)
    if not camera.is_active:
        raise HTTPException(status_code=409, detail="Camera is inactive")
    manager = request.app.state.runtime_manager
    try:
        worker = manager.get_or_create(
            str(camera_id),
            lambda: request.app.state.camera_worker_builder(camera_id),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Camera worker configuration not found") from exc
    except (RuntimeError, ValueError, OSError) as exc:
        raise HTTPException(status_code=503, detail="Camera runtime is not configured") from exc
    try:
        worker.start()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail="Camera worker is already running") from exc
    return _runtime_status(worker.snapshot())


@router.post("/{camera_id}/stop", response_model=CameraRuntimeStatus)
def stop_camera(
    camera_id: UUID,
    request: Request,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("cameras:write")),
) -> CameraRuntimeStatus:
    _get_camera_or_404(session, camera_id)
    worker = request.app.state.runtime_manager.get_worker(str(camera_id))
    if worker is None:
        raise HTTPException(status_code=409, detail="Camera worker is not running")
    worker.stop()
    return _runtime_status(worker.snapshot())


@router.get("/{camera_id}/status", response_model=CameraRuntimeStatus)
def get_camera_status(
    camera_id: UUID,
    request: Request,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("cameras:read")),
) -> CameraRuntimeStatus:
    _get_camera_or_404(session, camera_id)
    worker = request.app.state.runtime_manager.get_worker(str(camera_id))
    if worker is None:
        return CameraRuntimeStatus(camera_id=camera_id, state="stopped")
    return _runtime_status(worker.snapshot())


@router.get("/{camera_id}/snapshot")
def get_camera_snapshot(
    camera_id: UUID,
    request: Request,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("cameras:read")),
) -> Response:
    _get_camera_or_404(session, camera_id)
    worker = request.app.state.runtime_manager.get_worker(str(camera_id))
    frame = worker.latest_frame() if worker is not None else None
    if frame is None:
        raise HTTPException(status_code=503, detail="Camera preview frame is not available")
    try:
        import cv2

        success, encoded = cv2.imencode(".jpg", frame.image)
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="OpenCV preview encoding is unavailable") from exc
    if not success:
        raise HTTPException(status_code=503, detail="Camera preview encoding failed")
    return Response(
        content=encoded.tobytes(),
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


def _runtime_status(snapshot: WorkerSnapshot) -> CameraRuntimeStatus:
    return CameraRuntimeStatus(
        camera_id=UUID(snapshot.camera_id),
        state=snapshot.state.value,
        reconnect_count=snapshot.reconnect_count,
        dropped_frames=snapshot.dropped_frames,
        frames_processed=snapshot.frames_processed,
        fps=snapshot.fps,
        average_latency_ms=snapshot.average_latency_ms,
        last_error=snapshot.last_error,
    )
