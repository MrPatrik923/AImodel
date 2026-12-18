"""Atomic local artifact store with SHA-256 integrity verification."""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


def sha256_file(path: str | Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        while chunk := source.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class ArtifactRecord:
    key: str
    path: Path
    size_bytes: int
    sha256: str


class LocalArtifactStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        if not isinstance(key, str) or not key.strip():
            raise ValueError("artifact key cannot be empty")
        relative = PurePosixPath(key)
        if relative.is_absolute() or ".." in relative.parts or "\\" in key:
            raise ValueError("artifact key must be a safe relative path")
        destination = (self.root / Path(*relative.parts)).resolve()
        if destination != self.root and self.root not in destination.parents:
            raise ValueError("artifact path escapes the configured store")
        return destination

    def put(self, source_path: str | Path, artifact_key: str) -> ArtifactRecord:
        source = Path(source_path).expanduser().resolve(strict=True)
        if not source.is_file():
            raise ValueError("artifact source must be a regular file")
        destination = self._resolve(artifact_key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise FileExistsError(f"artifact already exists: {artifact_key}")

        fd, temporary_name = tempfile.mkstemp(prefix=".artifact-", dir=destination.parent)
        os.close(fd)
        temporary = Path(temporary_name)
        try:
            shutil.copyfile(source, temporary)
            with temporary.open("rb") as copied:
                os.fsync(copied.fileno())
            try:
                os.link(temporary, destination)
            except FileExistsError as exc:
                raise FileExistsError(f"artifact already exists: {artifact_key}") from exc
            return ArtifactRecord(
                key=artifact_key,
                path=destination,
                size_bytes=destination.stat().st_size,
                sha256=sha256_file(destination),
            )
        finally:
            temporary.unlink(missing_ok=True)

    def get(self, artifact_key: str, *, expected_sha256: str | None = None) -> Path:
        path = self._resolve(artifact_key)
        if not path.is_file():
            raise FileNotFoundError(f"artifact not found: {artifact_key}")
        if expected_sha256 is not None:
            actual = sha256_file(path)
            if actual != expected_sha256.lower():
                raise ValueError("artifact SHA-256 does not match the manifest")
        return path
