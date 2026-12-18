"""Environment-based application configuration."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Person Line Crossing API"
    environment: Literal["development", "test", "production"] = "development"
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./linecrossing.db"
    cors_origins: list[str] = Field(default_factory=list)
    secret_encryption_key: SecretStr | None = None
    jwt_secret_key: SecretStr | None = None
    access_token_ttl_seconds: int = 900
    model_checkpoint_path: str | None = None
    artifact_root_path: str = "/srv/models"
    snapshot_root_path: str = "/var/lib/linecrossing/snapshots"
    worker_poll_seconds: float = 1.0
    model_device: str | None = None
    person_class_id: int = 0
    detector_confidence_threshold: float = 0.25
    tracker_track_threshold: float = 0.5
    tracker_track_buffer: int = 30
    tracker_match_threshold: float = 0.8
    tracker_frame_rate: int = 30
    rtsp_open_timeout_ms: int = 5000
    rtsp_read_timeout_ms: int = 5000
    camera_frame_queue_size: int = 8
    camera_max_retries: int = 3
    camera_retry_base_seconds: float = 0.5
    camera_retry_max_seconds: float = 10.0
    event_delivery_attempts: int = 3

    model_config = SettingsConfigDict(
        env_prefix="LINECROSSING_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_settings(self) -> Settings:
        if self.environment == "production":
            if self.jwt_secret_key is None or not self.jwt_secret_key.get_secret_value():
                raise ValueError("LINECROSSING_JWT_SECRET_KEY is required in production")
            if (
                self.secret_encryption_key is None
                or not self.secret_encryption_key.get_secret_value()
            ):
                raise ValueError("LINECROSSING_SECRET_ENCRYPTION_KEY is required in production")
        if self.access_token_ttl_seconds < 60:
            raise ValueError("access_token_ttl_seconds must be at least 60")
        if self.person_class_id < 0:
            raise ValueError("person_class_id must be non-negative")
        if not 0 <= self.detector_confidence_threshold <= 1:
            raise ValueError("detector_confidence_threshold must be between 0 and 1")
        if not 0 <= self.tracker_track_threshold <= 1:
            raise ValueError("tracker_track_threshold must be between 0 and 1")
        if not 0 <= self.tracker_match_threshold <= 1:
            raise ValueError("tracker_match_threshold must be between 0 and 1")
        if self.tracker_track_buffer <= 0 or self.tracker_frame_rate <= 0:
            raise ValueError("tracker buffer and frame rate must be positive")
        if self.rtsp_open_timeout_ms <= 0 or self.rtsp_read_timeout_ms <= 0:
            raise ValueError("RTSP timeouts must be positive")
        if self.camera_frame_queue_size <= 0 or self.camera_max_retries < 0:
            raise ValueError("camera queue size must be positive and retries non-negative")
        if (
            self.camera_retry_base_seconds <= 0
            or self.camera_retry_max_seconds < self.camera_retry_base_seconds
        ):
            raise ValueError("camera retry interval configuration is invalid")
        if self.event_delivery_attempts <= 0:
            raise ValueError("event_delivery_attempts must be positive")
        if self.worker_poll_seconds <= 0:
            raise ValueError("worker_poll_seconds must be positive")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
