"""One-time user and role bootstrap helpers."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Role, User
from app.security.auth import hash_password

DEFAULT_ROLES = {
    "admin": "Full system administration",
    "operator": "Manage cameras and virtual lines",
    "viewer": "Read-only access to cameras and events",
}


def ensure_roles(session: Session) -> None:
    for role_name, description in DEFAULT_ROLES.items():
        if session.get(Role, role_name) is None:
            session.add(Role(name=role_name, description=description))
    session.flush()


def create_initial_admin(session: Session, *, username: str, password: str) -> User:
    existing_users = int(session.scalar(select(func.count()).select_from(User)) or 0)
    if existing_users:
        raise RuntimeError("initial administrator can only be created before any users exist")
    normalized_username = username.strip()
    if not normalized_username or len(normalized_username) > 80:
        raise ValueError("username must contain between 1 and 80 characters")
    ensure_roles(session)
    user = User(
        username=normalized_username,
        password_hash=hash_password(password),
        role_name="admin",
        is_active=True,
    )
    session.add(user)
    session.flush()
    return user
