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

    model_config = SettingsConfigDict(
        env_prefix="LINECROSSING_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_production_secrets(self) -> Settings:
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
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
