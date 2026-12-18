"""SQLAlchemy persistence models for cameras, lines, events and access control."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Uuid,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import UTCDateTime


def utc_now() -> datetime:
    return datetime.now(UTC)


class Camera(Base):
    __tablename__ = "cameras"
    __table_args__ = (Index("ix_cameras_is_active", "is_active"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    source_uri_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    source_display: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utc_now, onupdate=utc_now, nullable=False
    )
    lines: Mapped[list[VirtualLine]] = relationship(
        back_populates="camera", cascade="all, delete-orphan", passive_deletes=True
    )
    events: Mapped[list[CrossingEvent]] = relationship(back_populates="camera")


class VirtualLine(Base):
    __tablename__ = "virtual_lines"
    __table_args__ = (
        CheckConstraint("x1_normalized >= 0 AND x1_normalized <= 1", name="ck_line_x1_range"),
        CheckConstraint("y1_normalized >= 0 AND y1_normalized <= 1", name="ck_line_y1_range"),
        CheckConstraint("x2_normalized >= 0 AND x2_normalized <= 1", name="ck_line_x2_range"),
        CheckConstraint("y2_normalized >= 0 AND y2_normalized <= 1", name="ck_line_y2_range"),
        CheckConstraint(
            "x1_normalized != x2_normalized OR y1_normalized != y2_normalized",
            name="ck_line_non_degenerate",
        ),
        CheckConstraint("dead_band_px >= 0", name="ck_line_dead_band_non_negative"),
        CheckConstraint("confirmation_observations >= 2", name="ck_line_confirmation_minimum"),
        CheckConstraint("cooldown_seconds >= 0", name="ck_line_cooldown_non_negative"),
        Index("ix_virtual_lines_camera_active", "camera_id", "is_active"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    camera_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    x1_normalized: Mapped[float] = mapped_column(Float, nullable=False)
    y1_normalized: Mapped[float] = mapped_column(Float, nullable=False)
    x2_normalized: Mapped[float] = mapped_column(Float, nullable=False)
    y2_normalized: Mapped[float] = mapped_column(Float, nullable=False)
    enabled_directions: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    dead_band_px: Mapped[float] = mapped_column(Float, default=3.0, nullable=False)
    confirmation_observations: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    cooldown_seconds: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utc_now, onupdate=utc_now, nullable=False
    )
    camera: Mapped[Camera] = relationship(back_populates="lines")
    events: Mapped[list[CrossingEvent]] = relationship(back_populates="line")


class CrossingEvent(Base):
    __tablename__ = "crossing_events"
    __table_args__ = (
        CheckConstraint("direction IN ('a_to_b', 'b_to_a')", name="ck_event_direction"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_event_confidence"),
        CheckConstraint("crossed_at <= confirmed_at", name="ck_event_timestamps"),
        Index("ix_events_camera_time", "camera_id", "crossed_at"),
        Index("ix_events_line_time", "line_id", "crossed_at"),
    )

    event_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    camera_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    line_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("virtual_lines.id", ondelete="CASCADE"), nullable=False
    )
    camera_session_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    track_id: Mapped[int] = mapped_column(Integer, nullable=False)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    crossed_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    camera: Mapped[Camera] = relationship(back_populates="events")
    line: Mapped[VirtualLine] = relationship(back_populates="events")


class Role(Base):
    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(String(32), primary_key=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    users: Mapped[list[User]] = relationship(back_populates="role")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role_name IN ('admin', 'operator', 'viewer')", name="ck_user_role"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_name: Mapped[str] = mapped_column(
        String(32), ForeignKey("roles.name", ondelete="RESTRICT"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    role: Mapped[Role] = relationship(back_populates="users")
    audit_entries: Mapped[list[AuditLog]] = relationship(back_populates="actor")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_created_at", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    details: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    actor: Mapped[User | None] = relationship(back_populates="audit_entries")


class DatasetVersionRecord(Base):
    __tablename__ = "datasets"
    __table_args__ = (
        UniqueConstraint("name", "version", name="uq_dataset_name_version"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(512), nullable=False)
    license_id: Mapped[str] = mapped_column(String(120), nullable=False)
    permission_evidence: Mapped[str] = mapped_column(String(2048), nullable=False)
    annotation_schema: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    source_video_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    split_manifest: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)


class ModelVersionRecord(Base):
    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("model_id", "version", name="uq_model_id_version"),
        CheckConstraint("evaluation_status IN ('pending', 'passed', 'failed')", name="ck_model_evaluation_status"),
        Index("ix_model_versions_active", "is_active"),
        Index(
            "uq_model_versions_single_active", "is_active", unique=True,
            postgresql_where=text("is_active = true"),
            sqlite_where=text("is_active = 1"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    model_id: Mapped[str] = mapped_column(String(80), nullable=False)
    architecture: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    code_license: Mapped[str] = mapped_column(String(120), nullable=False)
    code_license_evidence: Mapped[str] = mapped_column(String(2048), nullable=False)
    weights_license: Mapped[str] = mapped_column(String(120), nullable=False)
    weights_license_evidence: Mapped[str] = mapped_column(String(2048), nullable=False)
    dataset_versions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    class_map: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    inference_config: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    evaluation_report: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    evaluation_status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    activated_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class TrainingRunRecord(Base):
    __tablename__ = "training_runs"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    run_id: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(200), nullable=False)
    config: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    code_revision: Mapped[str] = mapped_column(String(64), nullable=False)
    dependency_lock_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    best_checkpoint_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    last_checkpoint_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    log_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    metrics: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="created", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class CameraRuntimeRecord(Base):
    __tablename__ = "camera_runtime"

    camera_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cameras.id", ondelete="CASCADE"),
        primary_key=True,
    )
    desired_state: Mapped[str] = mapped_column(String(16), default="stopped", nullable=False)
    state: Mapped[str] = mapped_column(String(16), default="stopped", nullable=False)
    reconnect_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    dropped_frames: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    frames_processed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fps: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    average_latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(120), nullable=True)
    restart_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utc_now, onupdate=utc_now, nullable=False
    )
