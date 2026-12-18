"""Role and permission policy for API authorization."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import HTTPException, status

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "admin": frozenset({"*"}),
    "operator": frozenset(
        {
            "cameras:read", "cameras:write", "lines:read", "lines:write",
            "events:read", "stats:read", "runtime:read", "models:read",
        }
    ),
    "viewer": frozenset(
        {"cameras:read", "lines:read", "events:read", "stats:read", "runtime:read", "models:read"}
    ),
}


def has_permission(role_name: str, permission: str) -> bool:
    permissions = ROLE_PERMISSIONS.get(role_name, frozenset())
    return permission in permissions or "*" in permissions


def require_permission(permission: str) -> Callable:
    def checker(user):
        if not has_permission(user.role_name, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return user

    return checker
