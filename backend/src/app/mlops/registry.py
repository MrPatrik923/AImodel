"""Model registry with checksum verification, quality-gated activation and rollback."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ModelVersionRecord
from app.mlops.artifacts.store import LocalArtifactStore
from app.mlops.manifests import EvaluationReport, ModelManifest


class ModelRegistryService:
    def __init__(self, session: Session, artifacts: LocalArtifactStore) -> None:
        self._session = session
        self._artifacts = artifacts

    def register(
        self,
        manifest: ModelManifest,
        evaluation_report: EvaluationReport | None = None,
    ) -> ModelVersionRecord:
        manifest.person_class_id  # fail closed when no unique person class is declared
        self._artifacts.get(manifest.artifact_path, expected_sha256=manifest.sha256)
        existing = self._session.scalar(
            select(ModelVersionRecord).where(
                ModelVersionRecord.model_id == manifest.model_id,
                ModelVersionRecord.version == manifest.version,
            )
        )
        if existing is not None:
            raise ValueError("model version is already registered")
        status = (
            "pending"
            if evaluation_report is None
            else "passed"
            if evaluation_report.can_promote()
            else "failed"
        )
        record = ModelVersionRecord(
            model_id=manifest.model_id,
            architecture=manifest.architecture,
            version=manifest.version,
            artifact_path=manifest.artifact_path,
            sha256=manifest.sha256,
            source_url=str(manifest.source_url),
            code_license=manifest.code_license,
            code_license_evidence=manifest.code_license_evidence,
            weights_license=manifest.weights_license,
            weights_license_evidence=manifest.weights_license_evidence,
            dataset_versions=manifest.dataset_versions,
            class_map=manifest.class_map,
            inference_config=manifest.inference_config,
            evaluation_report=(
                evaluation_report.model_dump(mode="json") if evaluation_report else None
            ),
            evaluation_status=status,
            is_active=False,
        )
        self._session.add(record)
        self._session.flush()
        return record

    def list(self, *, offset: int = 0, limit: int = 100) -> tuple[list[ModelVersionRecord], int]:
        if offset < 0 or not 1 <= limit <= 500:
            raise ValueError("invalid pagination")
        records = list(
            self._session.scalars(
                select(ModelVersionRecord)
                .order_by(ModelVersionRecord.created_at.desc(), ModelVersionRecord.id)
                .offset(offset)
                .limit(limit)
            ).all()
        )
        from sqlalchemy import func

        total = int(self._session.scalar(select(func.count()).select_from(ModelVersionRecord)) or 0)
        return records, total

    def get(self, version_id: UUID) -> ModelVersionRecord | None:
        return self._session.get(ModelVersionRecord, version_id)

    def _ensure_promotable(self, record: ModelVersionRecord) -> None:
        if not record.code_license_evidence.strip() or not record.weights_license_evidence.strip():
            raise ValueError("license evidence is required before promotion")
        if record.weights_license.strip().lower() in {"unknown", "requires_review", "tbd"}:
            raise ValueError("weights license has not been reviewed")
        if record.evaluation_report is None:
            raise ValueError("model has no evaluation report; quality gate is not passed")
        try:
            report = EvaluationReport.model_validate(record.evaluation_report)
        except Exception as exc:
            raise ValueError("model evaluation report is invalid") from exc
        if not report.can_promote():
            raise ValueError("model event-level quality gate or smoke test has not passed")
        self._artifacts.get(record.artifact_path, expected_sha256=record.sha256)

    def promote(self, version_id: UUID) -> ModelVersionRecord:
        target = self.get(version_id)
        if target is None:
            raise LookupError("model version not found")
        self._ensure_promotable(target)
        now = datetime.now(UTC)
        active_records = list(
            self._session.scalars(
                select(ModelVersionRecord).where(ModelVersionRecord.is_active.is_(True))
            ).all()
        )
        for active in active_records:
            active.is_active = False
            active.deactivated_at = now
        # Flush deactivation before activation to respect the partial unique index
        # that permits exactly one active model version.
        self._session.flush()
        target.is_active = True
        target.evaluation_status = "passed"
        target.activated_at = now
        target.deactivated_at = None
        self._session.flush()
        return target

    def rollback(self) -> ModelVersionRecord:
        candidates = list(
            self._session.scalars(
                select(ModelVersionRecord)
                .where(
                    ModelVersionRecord.is_active.is_(False),
                    ModelVersionRecord.evaluation_status == "passed",
                    ModelVersionRecord.deactivated_at.is_not(None),
                )
                .order_by(ModelVersionRecord.deactivated_at.desc())
            ).all()
        )
        for candidate in candidates:
            try:
                self._ensure_promotable(candidate)
            except ValueError:
                continue
            return self.promote(candidate.id)
        raise LookupError("no previously active model passed rollback checks")
