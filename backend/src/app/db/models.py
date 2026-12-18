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
