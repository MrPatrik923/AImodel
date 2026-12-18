"""Add versioned datasets, model registry and training runs."""

from __future__ import annotations

from typing import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "6a9c31d4b8f2"
down_revision: str | None = "2ed2f4d10dc6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "datasets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=512), nullable=False),
        sa.Column("license_id", sa.String(length=120), nullable=False),
        sa.Column("permission_evidence", sa.String(length=2048), nullable=False),
        sa.Column("annotation_schema", sa.JSON(), nullable=False),
        sa.Column("source_video_ids", sa.JSON(), nullable=False),
        sa.Column("split_manifest", sa.JSON(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", "version", name="uq_dataset_name_version"),
    )
    op.create_table(
        "model_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.String(length=80), nullable=False),
        sa.Column("architecture", sa.String(length=120), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("artifact_path", sa.String(length=512), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("source_url", sa.String(length=2048), nullable=False),
        sa.Column("code_license", sa.String(length=120), nullable=False),
        sa.Column("code_license_evidence", sa.String(length=2048), nullable=False),
        sa.Column("weights_license", sa.String(length=120), nullable=False),
        sa.Column("weights_license_evidence", sa.String(length=2048), nullable=False),
        sa.Column("dataset_versions", sa.JSON(), nullable=False),
        sa.Column("class_map", sa.JSON(), nullable=False),
        sa.Column("inference_config", sa.JSON(), nullable=False),
        sa.Column("evaluation_report", sa.JSON(), nullable=True),
        sa.Column("evaluation_status", sa.String(length=16), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "evaluation_status IN ('pending', 'passed', 'failed')",
            name="ck_model_evaluation_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("model_id", "version", name="uq_model_id_version"),
    )
    op.create_index("ix_model_versions_active", "model_versions", ["is_active"])
    op.create_index(
        "uq_model_versions_single_active", "model_versions", ["is_active"],
        unique=True, postgresql_where=sa.text("is_active = true"),
        sqlite_where=sa.text("is_active = 1"),
    )
    op.create_table(
        "training_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.String(length=120), nullable=False),
        sa.Column("dataset_version", sa.String(length=200), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("code_revision", sa.String(length=64), nullable=False),
        sa.Column("dependency_lock_sha256", sa.String(length=64), nullable=False),
        sa.Column("best_checkpoint_path", sa.String(length=512), nullable=True),
        sa.Column("last_checkpoint_path", sa.String(length=512), nullable=True),
        sa.Column("log_path", sa.String(length=512), nullable=True),
        sa.Column("metrics", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id"),
    )


def downgrade() -> None:
    op.drop_table("training_runs")
    op.drop_index("uq_model_versions_single_active", table_name="model_versions")
    op.drop_index("ix_model_versions_active", table_name="model_versions")
    op.drop_table("model_versions")
    op.drop_table("datasets")
