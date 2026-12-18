import pytest

from app.mlops.artifacts.store import LocalArtifactStore, sha256_file


def test_artifact_store_copies_checkpoint_and_checksums(tmp_path):
    source = tmp_path / "source.bin"
    source.write_bytes(b"checkpoint-data")
    store = LocalArtifactStore(tmp_path / "artifacts")
    record = store.put(source, "models/rtdetrv2/model.bin")
    restored = store.get("models/rtdetrv2/model.bin", expected_sha256=record.sha256)
    assert restored.read_bytes() == b"checkpoint-data"
    assert sha256_file(restored) == record.sha256


def test_artifact_store_rejects_path_traversal_and_checksum_mismatch(tmp_path):
    source = tmp_path / "source.bin"
    source.write_bytes(b"data")
    store = LocalArtifactStore(tmp_path / "artifacts")
    with pytest.raises(ValueError):
        store.put(source, "../escape.bin")
    record = store.put(source, "model.bin")
    with pytest.raises(ValueError):
        store.get("model.bin", expected_sha256="0" * 64)


def test_artifact_store_does_not_overwrite_existing_files(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    store = LocalArtifactStore(tmp_path / "artifacts")
    store.put(first, "model.bin")
    with pytest.raises(FileExistsError):
        store.put(second, "model.bin")
    assert store.get("model.bin").read_bytes() == b"first"
