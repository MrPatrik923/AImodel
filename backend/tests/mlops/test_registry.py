import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Camera, VirtualLine
from app.db.session import create_database_engine
from app.mlops.artifacts.store import LocalArtifactStore
from app.mlops.manifests import EvaluationReport, ModelManifest
from app.mlops.registry import ModelRegistryService


def valid_manifest(sha256, version="0.1.0", artifact_path="model.bin"):
    return ModelManifest(
        model_id="rtdetrv2-person",
        architecture="RT-DETRv2",
        version=version,
        artifact_path=artifact_path,
        sha256=sha256,
        source_url="https://github.com/lyuwenyu/RT-DETR",
        code_license="Apache-2.0",
        code_license_evidence="https://github.com/lyuwenyu/RT-DETR/blob/main/LICENSE",
        weights_license="CC-BY-4.0",
        weights_license_evidence="https://example.test/weights-terms",
        dataset_versions=["coco:2017-reviewed"],
        class_map={"0": "person"},
        inference_config={"confidence_threshold": 0.3},
    )


def passed_report():
    return EvaluationReport(
        quality_gate_passed=True,
        smoke_test_passed=True,
        event_precision=0.98,
        event_recall=0.96,
        event_f1=0.97,
        direction_errors=0,
        duplicate_predictions=0,
        evaluated_video_manifest_sha256="c" * 64,
        report_sha256="d" * 64,
    )


def setup_registry(tmp_path):
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    store = LocalArtifactStore(tmp_path / "artifacts")
    source = tmp_path / "weights.bin"
    source.write_bytes(b"checkpoint")
    artifact = store.put(source, "model.bin")
    return engine, store, artifact


def test_pending_model_cannot_be_promoted_without_evaluation(tmp_path):
    engine, store, artifact = setup_registry(tmp_path)
    with Session(engine) as session:
        service = ModelRegistryService(session, store)
        model = service.register(valid_manifest(artifact.sha256))
        session.commit()
        assert model.evaluation_status == "pending"
        with pytest.raises(ValueError, match="quality gate"):
            service.promote(model.id)
    engine.dispose()


def test_passed_model_can_be_promoted(tmp_path):
    engine, store, artifact = setup_registry(tmp_path)
    with Session(engine) as session:
        service = ModelRegistryService(session, store)
        model = service.register(valid_manifest(artifact.sha256), passed_report())
        session.commit()
        active = service.promote(model.id)
        session.commit()
        assert active.is_active
        assert active.evaluation_status == "passed"
    engine.dispose()


def test_promotion_rejects_artifact_hash_mismatch(tmp_path):
    engine, store, artifact = setup_registry(tmp_path)
    with Session(engine) as session:
        service = ModelRegistryService(session, store)
        model = service.register(valid_manifest(artifact.sha256), passed_report())
        session.commit()
        artifact.path.write_bytes(b"tampered")
        with pytest.raises(ValueError, match="SHA-256"):
            service.promote(model.id)
    engine.dispose()


def test_rollback_restores_previous_eligible_version(tmp_path):
    engine, store, first_artifact = setup_registry(tmp_path)
    second_source = tmp_path / "second.bin"
    second_source.write_bytes(b"second-checkpoint")
    second_artifact = store.put(second_source, "model-v2.bin")
    with Session(engine) as session:
        service = ModelRegistryService(session, store)
        first = service.register(valid_manifest(first_artifact.sha256), passed_report())
        second = service.register(
            valid_manifest(second_artifact.sha256, version="0.2.0", artifact_path="model-v2.bin"),
            passed_report(),
        )
        session.commit()
        service.promote(first.id)
        session.commit()
        service.promote(second.id)
        session.commit()
        rolled_back = service.rollback()
        session.commit()
        assert rolled_back.id == first.id
        assert rolled_back.is_active
    engine.dispose()


def test_duplicate_model_version_is_rejected(tmp_path):
    engine, store, artifact = setup_registry(tmp_path)
    with Session(engine) as session:
        service = ModelRegistryService(session, store)
        service.register(valid_manifest(artifact.sha256))
        session.flush()
        with pytest.raises(ValueError, match="already registered"):
            service.register(valid_manifest(artifact.sha256))
    engine.dispose()
