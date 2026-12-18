"""Initial PostgreSQL/SQLite schema."""

from __future__ import annotations

from typing import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "2ed2f4d10dc6"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cameras",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("source_uri_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("source_display", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_cameras_is_active", "cameras", ["is_active"])

    op.create_table(
        "roles",
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.PrimaryKeyConstraint("name"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("username", sa.String(length=80), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role_name", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "role_name IN ('admin', 'operator', 'viewer')", name="ck_user_role"
        ),
        sa.ForeignKeyConstraint(["role_name"], ["roles.name"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username"),
    )
    op.create_table(
        "virtual_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("x1_normalized", sa.Float(), nullable=False),
        sa.Column("y1_normalized", sa.Float(), nullable=False),
        sa.Column("x2_normalized", sa.Float(), nullable=False),
        sa.Column("y2_normalized", sa.Float(), nullable=False),
        sa.Column("enabled_directions", sa.JSON(), nullable=False),
        sa.Column("dead_band_px", sa.Float(), nullable=False),
        sa.Column("confirmation_observations", sa.Integer(), nullable=False),
        sa.Column("cooldown_seconds", sa.Float(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("confirmation_observations >= 2", name="ck_line_confirmation_minimum"),
        sa.CheckConstraint("cooldown_seconds >= 0", name="ck_line_cooldown_non_negative"),
        sa.CheckConstraint("dead_band_px >= 0", name="ck_line_dead_band_non_negative"),
        sa.CheckConstraint(
            "x1_normalized != x2_normalized OR y1_normalized != y2_normalized",
            name="ck_line_non_degenerate",
        ),
        sa.CheckConstraint(
            "x1_normalized >= 0 AND x1_normalized <= 1", name="ck_line_x1_range"
        ),
        sa.CheckConstraint(
            "x2_normalized >= 0 AND x2_normalized <= 1", name="ck_line_x2_range"
        ),
        sa.CheckConstraint(
            "y1_normalized >= 0 AND y1_normalized <= 1", name="ck_line_y1_range"
        ),
        sa.CheckConstraint(
            "y2_normalized >= 0 AND y2_normalized <= 1", name="ck_line_y2_range"
        ),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_virtual_lines_camera_active",
        "virtual_lines",
        ["camera_id", "is_active"],
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("resource_type", sa.String(length=80), nullable=False),
        sa.Column("resource_id", sa.String(length=80), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_created_at", "audit_logs", ["created_at"])

    op.create_table(
        "crossing_events",
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("line_id", sa.Uuid(), nullable=False),
        sa.Column("camera_session_id", sa.Uuid(), nullable=False),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("direction", sa.String(length=8), nullable=False),
        sa.Column("crossed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("direction IN ('a_to_b', 'b_to_a')", name="ck_event_direction"),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1", name="ck_event_confidence"
        ),
        sa.CheckConstraint("crossed_at <= confirmed_at", name="ck_event_timestamps"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["line_id"], ["virtual_lines.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("event_id"),
    )
    op.create_index("ix_events_camera_time", "crossing_events", ["camera_id", "crossed_at"])
    op.create_index("ix_events_line_time", "crossing_events", ["line_id", "crossed_at"])


def downgrade() -> None:
    op.drop_index("ix_events_line_time", table_name="crossing_events")
    op.drop_index("ix_events_camera_time", table_name="crossing_events")
    op.drop_table("crossing_events")
    op.drop_index("ix_audit_created_at", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("ix_virtual_lines_camera_active", table_name="virtual_lines")
    op.drop_table("virtual_lines")
    op.drop_table("users")
    op.drop_table("roles")
    op.drop_index("ix_cameras_is_active", table_name="cameras")
    op.drop_table("cameras")
