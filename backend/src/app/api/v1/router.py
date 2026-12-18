"""Versioned API router."""

from fastapi import APIRouter

from app.api.v1 import auth, cameras, events, lines, models

router = APIRouter()
router.include_router(auth.router)
router.include_router(cameras.router)
router.include_router(lines.router)
router.include_router(events.router)

router.include_router(models.router)
