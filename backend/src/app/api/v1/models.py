"""Model candidate registration, promotion and rollback endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, permission_required
from app.api.schemas import ModelRegistrationRequest, ModelVersionResponse, PageResponse
from app.db.models import CameraRuntimeRecord, User
from app.mlops.artifacts.store import LocalArtifactStore
from app.mlops.registry import ModelRegistryService
from app.security.audit import record_audit

router = APIRouter(prefix="/models", tags=["model registry"])


def _service(session: Session, request: Request) -> ModelRegistryService:
    return ModelRegistryService(
        session,
        LocalArtifactStore(request.app.state.settings.artifact_root_path),
    )


@router.get("", response_model=PageResponse)
def list_models(
    request: Request,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("models:read")),
) -> PageResponse:
    try:
        records, total = _service(session, request).list(offset=offset, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return PageResponse(
        items=[ModelVersionResponse.from_record(item) for item in records],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.post("", response_model=ModelVersionResponse, status_code=status.HTTP_201_CREATED)
def register_model(
    payload: ModelRegistrationRequest,
    request: Request,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("models:write")),
) -> ModelVersionResponse:
    try:
        record = _service(session, request).register(
            payload.manifest, payload.evaluation_report
        )
        record_audit(
            session,
            actor_user_id=user.id,
            action="model.register",
            resource_type="model_version",
            resource_id=str(record.id),
            details={"model_id": record.model_id, "version": record.version, "sha256": record.sha256},
        )
        session.execute(
            update(CameraRuntimeRecord)
            .where(CameraRuntimeRecord.desired_state == "running")
            .values(restart_required=True)
        )
        session.commit()
        session.refresh(record)
        return ModelVersionResponse.from_record(record)
    except FileNotFoundError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail="Model artifact was not found") from exc
    except FileExistsError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{version_id}/activate", response_model=ModelVersionResponse)
def activate_model(
    version_id: UUID,
    request: Request,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("models:write")),
) -> ModelVersionResponse:
    service = _service(session, request)
    try:
        record = service.promote(version_id)
        record_audit(
            session,
            actor_user_id=user.id,
            action="model.activate",
            resource_type="model_version",
            resource_id=str(record.id),
            details={"model_id": record.model_id, "version": record.version},
        )
        session.execute(
            update(CameraRuntimeRecord)
            .where(CameraRuntimeRecord.desired_state == "running")
            .values(restart_required=True)
        )
        session.commit()
        session.refresh(record)
        return ModelVersionResponse.from_record(record)
    except LookupError as exc:
        session.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/rollback", response_model=ModelVersionResponse)
def rollback_model(
    request: Request,
    session: Session = Depends(get_db),
    user: User = Depends(permission_required("models:write")),
) -> ModelVersionResponse:
    service = _service(session, request)
    try:
        record = service.rollback()
        record_audit(
            session,
            actor_user_id=user.id,
            action="model.rollback",
            resource_type="model_version",
            resource_id=str(record.id),
            details={"model_id": record.model_id, "version": record.version},
        )
        session.execute(
            update(CameraRuntimeRecord)
            .where(CameraRuntimeRecord.desired_state == "running")
            .values(restart_required=True)
        )
        session.commit()
        session.refresh(record)
        return ModelVersionResponse.from_record(record)
    except LookupError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
