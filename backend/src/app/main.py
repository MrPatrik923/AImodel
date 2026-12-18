"""FastAPI application factory and service health endpoints."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Engine

from app.api.v1.router import router as api_router
from app.config import Settings, get_settings
from app.db.session import create_database_engine, create_session_factory
from app.workers.factory import build_camera_worker
from app.workers.manager import CameraRuntimeManager


def create_app(
    settings: Settings | None = None,
    engine: Engine | None = None,
    *,
    runtime_manager: CameraRuntimeManager | None = None,
    camera_worker_builder=None,
) -> FastAPI:
    config = settings or get_settings()
    database_engine = engine or create_database_engine(config.database_url)
    owns_engine = engine is None
    camera_manager = runtime_manager
    if camera_manager is None and camera_worker_builder is not None:
        camera_manager = CameraRuntimeManager()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        if camera_manager is not None:
            camera_manager.stop_all()
        if owns_engine:
            database_engine.dispose()

    app = FastAPI(
        title=config.app_name,
        version="0.1.0",
        docs_url="/docs" if config.environment != "production" else None,
        redoc_url="/redoc" if config.environment != "production" else None,
        lifespan=lifespan,
    )
    app.state.settings = config
    app.state.engine = database_engine
    app.state.session_factory = create_session_factory(database_engine)
    app.state.runtime_manager = camera_manager
    app.state.camera_worker_builder = camera_worker_builder or (
        lambda camera_id: build_camera_worker(
            camera_id,
            session_factory=app.state.session_factory,
            settings=config,
        )
    )

    if config.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=config.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )

    app.include_router(api_router, prefix=config.api_prefix)

    @app.get(f"{config.api_prefix}/health", tags=["health"])
    def health() -> dict[str, object]:
        return {"status": "ok", "components": {"api": "ok"}}


    @app.get(f"{config.api_prefix}/readiness", tags=["health"])
    def readiness() -> dict[str, object]:
        from fastapi import HTTPException, status
        from sqlalchemy import text

        try:
            with app.state.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={"status": "not_ready", "components": {"database": "unavailable"}},
            ) from exc
        return {"status": "ready", "components": {"api": "ok", "database": "ok"}}

    return app


app = create_app()
