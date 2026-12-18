"""Authentication and current-user endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_db
from app.api.schemas import LoginRequest, TokenResponse, UserResponse
from app.db.models import User
from app.security.auth import create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/token", response_model=TokenResponse)
def issue_token(
    payload: LoginRequest, request: Request, session: Session = Depends(get_db)
) -> TokenResponse:
    user = session.scalar(select(User).where(User.username == payload.username))
    if user is None or not user.is_active or not verify_password(
        payload.password, user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    settings = request.app.state.settings
    if settings.jwt_secret_key is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured",
        )
    token = create_access_token(
        user_id=user.id,
        username=user.username,
        role=user.role_name,
        secret=settings.jwt_secret_key.get_secret_value(),
        expires_in_seconds=settings.access_token_ttl_seconds,
        now=datetime.now(UTC),
    )
    return TokenResponse(access_token=token, expires_in=settings.access_token_ttl_seconds)


@router.get("/me", response_model=UserResponse)
def current_user(user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse(
        id=user.id,
        username=user.username,
        role=user.role_name,
        is_active=user.is_active,
    )
