"""Validated Pydantic request and response schemas."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from linecrossing.domain import CrossingDirection

Name = Annotated[str, Field(min_length=1, max_length=120)]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=12, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserResponse(BaseModel):
    id: UUID
    username: str
    role: str
    is_active: bool


class CameraCreate(BaseModel):
    name: Name
    source_uri: str = Field(min_length=1, max_length=2048)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return value.strip()


class CameraUpdate(BaseModel):
    name: Name | None = None
    source_uri: str | None = Field(default=None, min_length=1, max_length=2048)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def strip_optional_name(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class CameraResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    source_display: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PageResponse(BaseModel):
    items: list
    total: int
    offset: int
    limit: int


class LineCreate(BaseModel):
    name: Name
    start_normalized: tuple[float, float]
    end_normalized: tuple[float, float]
    enabled_directions: list[CrossingDirection] = Field(min_length=1)
    dead_band_px: float = Field(default=3.0, ge=0, le=200)
    confirmation_observations: int = Field(default=2, ge=2, le=30)
    cooldown_seconds: float = Field(default=1.0, ge=0, le=3600)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return value.strip()

    @field_validator("start_normalized", "end_normalized")
    @classmethod
    def normalized_point(cls, value: tuple[float, float]) -> tuple[float, float]:
        if not all(math.isfinite(item) and 0 <= item <= 1 for item in value):
            raise ValueError("line coordinates must be finite values within [0, 1]")
        return value

    @model_validator(mode="after")
    def validate_line(self) -> LineCreate:
        if self.start_normalized == self.end_normalized:
            raise ValueError("line endpoints must be different")
        if len(set(self.enabled_directions)) != len(self.enabled_directions):
            raise ValueError("enabled_directions must not contain duplicates")
        return self


class LineUpdate(BaseModel):
    name: Name | None = None
    start_normalized: tuple[float, float] | None = None
    end_normalized: tuple[float, float] | None = None
    enabled_directions: list[CrossingDirection] | None = Field(default=None, min_length=1)
    dead_band_px: float | None = Field(default=None, ge=0, le=200)
    confirmation_observations: int | None = Field(default=None, ge=2, le=30)
    cooldown_seconds: float | None = Field(default=None, ge=0, le=3600)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("start_normalized", "end_normalized")
    @classmethod
    def normalized_point(
        cls, value: tuple[float, float] | None
    ) -> tuple[float, float] | None:
        if value is not None and not all(math.isfinite(item) and 0 <= item <= 1 for item in value):
            raise ValueError("line coordinates must be finite values within [0, 1]")
        return value

    @model_validator(mode="after")
    def validate_line(self) -> LineUpdate:
        if (
            self.start_normalized is not None
            and self.end_normalized is not None
            and self.start_normalized == self.end_normalized
        ):
            raise ValueError("line endpoints must be different")
        if self.enabled_directions is not None and len(set(self.enabled_directions)) != len(
            self.enabled_directions
        ):
            raise ValueError("enabled_directions must not contain duplicates")
        return self


class LineResponse(BaseModel):
    id: UUID
    camera_id: UUID
    name: str
    start_normalized: tuple[float, float]
    end_normalized: tuple[float, float]
    enabled_directions: list[CrossingDirection]
    dead_band_px: float
    confirmation_observations: int
    cooldown_seconds: float
    is_active: bool
    created_at: datetime
    updated_at: datetime


class EventResponse(BaseModel):
    event_id: UUID
    camera_id: UUID
    line_id: UUID
    camera_session_id: UUID
    track_id: int
    direction: CrossingDirection
    crossed_at: datetime
    confirmed_at: datetime
    confidence: float


class DirectionStats(BaseModel):
    a_to_b: int = 0
    b_to_a: int = 0
    total: int = 0


class CameraRuntimeStatus(BaseModel):
    camera_id: UUID
    state: str
    reconnect_count: int = 0
    dropped_frames: int = 0
    frames_processed: int = 0
    fps: float = 0.0
    average_latency_ms: float = 0.0
    last_error: str | None = None


from app.mlops.manifests import EvaluationReport, ModelManifest


class ModelRegistrationRequest(BaseModel):
    manifest: ModelManifest
    evaluation_report: EvaluationReport | None = None


class ModelVersionResponse(BaseModel):
    version_id: UUID
    model_id: str
    architecture: str
    version: str
    artifact_path: str
    sha256: str
    code_license: str
    weights_license: str
    dataset_versions: list[str]
    evaluation_status: str
    is_active: bool
    created_at: datetime
    activated_at: datetime | None

    @classmethod
    def from_record(cls, record) -> ModelVersionResponse:
        return cls(
            version_id=record.id,
            model_id=record.model_id,
            architecture=record.architecture,
            version=record.version,
            artifact_path=record.artifact_path,
            sha256=record.sha256,
            code_license=record.code_license,
            weights_license=record.weights_license,
            dataset_versions=record.dataset_versions,
            evaluation_status=record.evaluation_status,
            is_active=record.is_active,
            created_at=record.created_at,
            activated_at=record.activated_at,
        )
