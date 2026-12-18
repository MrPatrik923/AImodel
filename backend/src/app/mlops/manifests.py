"""Validated dataset, model and training-run manifests."""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
REVISION_RE = re.compile(r"^[0-9a-f]{40,64}$")


def _non_empty(value: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError("value cannot be empty")
    return normalized


def _sha256(value: str) -> str:
    if not SHA256_RE.fullmatch(value.lower()):
        raise ValueError("must be a 64-character SHA-256 hex digest")
    return value.lower()


class ModelManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    model_id: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")
    architecture: str = Field(min_length=1, max_length=120)
    version: str = Field(min_length=1, max_length=64)
    artifact_path: str = Field(min_length=1, max_length=512)
    sha256: str
    source_url: HttpUrl
    code_license: str = Field(min_length=1, max_length=120)
    code_license_evidence: str = Field(min_length=1, max_length=2048)
    weights_license: str = Field(min_length=1, max_length=120)
    weights_license_evidence: str = Field(min_length=1, max_length=2048)
    dataset_versions: list[str] = Field(default_factory=list)
    class_map: dict[str, str]
    inference_config: dict[str, object]

    @field_validator("sha256")
    @classmethod
    def validate_hash(cls, value: str) -> str:
        return _sha256(value)

    @field_validator("artifact_path")
    @classmethod
    def validate_artifact_path(cls, value: str) -> str:
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ValueError("artifact_path must be a relative path inside the artifact store")
        return value

    @field_validator(
        "architecture", "code_license", "code_license_evidence", "weights_license",
        "weights_license_evidence",
    )
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        return _non_empty(value)

    @field_validator("weights_license")
    @classmethod
    def reject_unreviewed_weights_license(cls, value: str) -> str:
        if value.strip().lower() in {"requires_review", "unknown", "not reviewed", "tbd"}:
            raise ValueError("weights license must be reviewed before model registration")
        return value

    @field_validator("dataset_versions")
    @classmethod
    def validate_dataset_versions(cls, values: list[str]) -> list[str]:
        cleaned = [_non_empty(value) for value in values]
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("dataset_versions must not contain duplicates")
        return cleaned

    @property
    def person_class_id(self) -> int:
        matches = [
            int(key) for key, value in self.class_map.items()
            if value.strip().lower() == "person"
        ]
        if len(matches) != 1:
            raise ValueError("class_map must contain exactly one person class")
        return matches[0]


class DatasetManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1, max_length=120)
    version: str = Field(min_length=1, max_length=64)
    source: str = Field(min_length=1, max_length=512)
    license_id: str = Field(min_length=1, max_length=120)
    permission_evidence: str = Field(min_length=1, max_length=2048)
    annotation_schema: dict[str, object]
    source_video_ids: list[str] = Field(min_length=1)
    split_manifest: dict[str, Literal["train", "validation", "test"]]
    sha256: str | None = None

    @field_validator("name", "version", "source", "license_id", "permission_evidence")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        return _non_empty(value)

    @field_validator("sha256")
    @classmethod
    def validate_hash(cls, value: str | None) -> str | None:
        return _sha256(value) if value is not None else None

    @model_validator(mode="after")
    def validate_source_splits(self) -> DatasetManifest:
        if len(set(self.source_video_ids)) != len(self.source_video_ids):
            raise ValueError("source_video_ids must be unique")
        if set(self.split_manifest) != set(self.source_video_ids):
            raise ValueError("split_manifest must assign every source video exactly once")
        if len(set(self.split_manifest.values())) < 2:
            raise ValueError("at least two dataset splits are required")
        return self


class TrainingRunManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: str = Field(min_length=1, max_length=120)
    dataset_version: str = Field(min_length=1, max_length=160)
    config: dict[str, object]
    seed: int = Field(ge=0, le=2**32 - 1)
    code_revision: str
    dependency_lock_sha256: str

    @field_validator("code_revision")
    @classmethod
    def validate_revision(cls, value: str) -> str:
        if not REVISION_RE.fullmatch(value.lower()):
            raise ValueError("code_revision must be a 40- or 64-character git SHA")
        return value.lower()

    @field_validator("dependency_lock_sha256")
    @classmethod
    def validate_lock_hash(cls, value: str) -> str:
        return _sha256(value)


class EvaluationReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    quality_gate_passed: bool
    smoke_test_passed: bool
    event_precision: float = Field(ge=0, le=1)
    event_recall: float = Field(ge=0, le=1)
    event_f1: float = Field(ge=0, le=1)
    direction_errors: int = Field(ge=0)
    duplicate_predictions: int = Field(ge=0)
    evaluated_video_manifest_sha256: str
    report_sha256: str

    @field_validator("evaluated_video_manifest_sha256", "report_sha256")
    @classmethod
    def validate_hash(cls, value: str) -> str:
        return _sha256(value)

    def can_promote(self) -> bool:
        return self.quality_gate_passed and self.smoke_test_passed
