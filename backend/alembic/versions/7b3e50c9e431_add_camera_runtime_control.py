"""Persist desired camera state for the external inference worker."""

from __future__ import annotations

from typing import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "7b3e50c9e431"
down_revision: str | None = "6a9c31d4b8f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "camera_runtime",
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("desired_state", sa.String(length=16), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("reconnect_count", sa.Integer(), nullable=False),
        sa.Column("dropped_frames", sa.Integer(), nullable=False),
        sa.Column("frames_processed", sa.Integer(), nullable=False),
        sa.Column("fps", sa.Float(), nullable=False),
        sa.Column("average_latency_ms", sa.Float(), nullable=False),
        sa.Column("last_error", sa.String(length=120), nullable=True),
        sa.Column("restart_required", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("camera_id"),
        sa.CheckConstraint("desired_state IN ('running', 'stopped')", name="ck_camera_runtime_desired_state"),
        sa.CheckConstraint(
            "state IN ('connecting', 'online', 'degraded', 'offline', 'stopping', 'stopped')",
            name="ck_camera_runtime_state",
        ),
    )
    op.create_index("ix_camera_runtime_state", "camera_runtime", ["state", "desired_state"])


def downgrade() -> None:
    op.drop_index("ix_camera_runtime_state", table_name="camera_runtime")
    op.drop_table("camera_runtime")
