import pytest
from pydantic import ValidationError

from app.mlops.manifests import DatasetManifest, ModelManifest, TrainingRunManifest


def valid_model_manifest(**overrides):
    value = {
        "model_id": "rtdetrv2-person",
        "architecture": "RT-DETRv2",
        "version": "0.1.0",
        "artifact_path": "rtdetrv2-person/model.safetensors",
        "sha256": "a" * 64,
        "source_url": "https://github.com/lyuwenyu/RT-DETR",
        "code_license": "Apache-2.0",
        "code_license_evidence": "https://github.com/lyuwenyu/RT-DETR/blob/main/LICENSE",
        "weights_license": "CC-BY-4.0",
        "weights_license_evidence": "https://example.test/weights-terms",
        "dataset_versions": ["coco:2017-reviewed"],
        "class_map": {"0": "person"},
        "inference_config": {"confidence_threshold": 0.3},
    }
    value.update(overrides)
    return value


def test_model_manifest_validates_licenses_hash_and_class_map():
    manifest = ModelManifest.model_validate(valid_model_manifest())
    assert manifest.model_id == "rtdetrv2-person"
    assert manifest.person_class_id == 0


def test_model_manifest_rejects_bad_hash_missing_evidence_and_unreviewed_license():
    with pytest.raises(ValidationError):
        ModelManifest.model_validate(valid_model_manifest(sha256="not-a-sha"))
    with pytest.raises(ValidationError):
        ModelManifest.model_validate(valid_model_manifest(weights_license_evidence=""))
    with pytest.raises(ValidationError):
        ModelManifest.model_validate(valid_model_manifest(weights_license="REQUIRES_REVIEW"))


def test_dataset_manifest_requires_source_license_and_grouped_split():
    value = {
        "name": "entrance-camera",
        "version": "2026-12-18-v1",
        "source": "authorized-local-video",
        "license_id": "owner-permission",
        "permission_evidence": "approval-record-2026-12",
        "annotation_schema": {"person": "bbox"},
        "source_video_ids": ["video-a", "video-b"],
        "split_manifest": {"video-a": "train", "video-b": "validation"},
    }
    manifest = DatasetManifest.model_validate(value)
    assert set(manifest.split_manifest.values()) == {"train", "validation"}
    with pytest.raises(ValidationError):
        DatasetManifest.model_validate({**value, "permission_evidence": ""})


def test_dataset_manifest_rejects_split_leakage_or_missing_video():
    value = {
        "name": "camera",
        "version": "v1",
        "source": "local",
        "license_id": "permission",
        "permission_evidence": "approval",
        "annotation_schema": {"person": "bbox"},
        "source_video_ids": ["a", "b"],
        "split_manifest": {"a": "train", "b": "train"},
    }
    with pytest.raises(ValidationError):
        DatasetManifest.model_validate(value)


def test_training_run_manifest_requires_reproducibility_fields():
    value = {
        "run_id": "run-0001",
        "dataset_version": "entrance-camera:v1",
        "config": {"epochs": 10, "batch_size": 8},
        "seed": 42,
        "code_revision": "a" * 40,
        "dependency_lock_sha256": "b" * 64,
    }
    assert TrainingRunManifest.model_validate(value).seed == 42
    with pytest.raises(ValidationError):
        TrainingRunManifest.model_validate({**value, "dependency_lock_sha256": "bad"})
