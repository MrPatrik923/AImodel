"""Build a camera worker from encrypted source configuration and active model."""

from __future__ import annotations

import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from linecrossing.domain import CrossingDirection, Point, VirtualLine
from linecrossing.interfaces import VideoSource

from app.config import Settings
from app.db.models import Camera, ModelVersionRecord
from app.repositories.events import EventRepository
from app.repositories.lines import VirtualLineRepository
from app.security.secrets import CameraSecretCipher
from app.workers.worker import CameraWorker
from app.mlops.artifacts.store import LocalArtifactStore


def _resolve_model_directory(
    store: LocalArtifactStore, artifact_path: str, expected_sha256: str
) -> Path:
    """Verify and safely extract a packaged Hugging Face checkpoint ZIP."""
    archive = store.get(artifact_path, expected_sha256=expected_sha256)
    target = Path(tempfile.gettempdir()) / "linecrossing-model-cache" / expected_sha256
    if (target / "config.json").is_file() and (target / "preprocessor_config.json").is_file():
        return target

    extraction_root = target.parent
    extraction_root.mkdir(parents=True, exist_ok=True)
    temporary = extraction_root / f".{expected_sha256}.tmp"
    if temporary.exists():
        import shutil
        shutil.rmtree(temporary)
    temporary.mkdir()
    try:
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                relative = PurePosixPath(member.filename)
                if relative.is_absolute() or ".." in relative.parts:
                    raise ValueError("model bundle contains an unsafe archive path")
                destination = (temporary / Path(*relative.parts)).resolve()
                if destination != temporary and temporary not in destination.parents:
                    raise ValueError("model bundle entry escapes the extraction directory")
                if member.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(member) as source, destination.open("wb") as output:
                    while chunk := source.read(1024 * 1024):
                        output.write(chunk)
        checkpoint_dir = temporary
        if not (checkpoint_dir / "config.json").is_file():
            candidates = list(checkpoint_dir.rglob("config.json"))
            if len(candidates) != 1:
                raise ValueError("model bundle must contain exactly one Hugging Face config.json")
            checkpoint_dir = candidates[0].parent
        if not (checkpoint_dir / "preprocessor_config.json").is_file():
            raise ValueError("model bundle is missing preprocessor_config.json")
        if target.exists():
            import shutil
            shutil.rmtree(target)
        checkpoint_dir.rename(target)
        if temporary.exists():
            import shutil
            shutil.rmtree(temporary)
        return target
    except Exception:
        import shutil
        shutil.rmtree(temporary, ignore_errors=True)
        raise


def build_camera_worker(
    camera_id: UUID,
    *,
    session_factory: sessionmaker[Session],
    settings: Settings,
) -> CameraWorker:
    """Create one RTSP worker; the heavy model loads lazily in its worker thread."""
    if settings.secret_encryption_key is None:
        raise RuntimeError("camera secret encryption is not configured")

    with session_factory() as session:
        camera = session.get(Camera, camera_id)
        if camera is None:
            raise LookupError("camera not found")
        if not camera.is_active:
            raise RuntimeError("camera is inactive")
        encrypted_uri = bytes(camera.source_uri_ciphertext)

    cipher = CameraSecretCipher(settings.secret_encryption_key.get_secret_value())
    source_uri = cipher.decrypt(encrypted_uri)
    camera_id_text = str(camera_id)
    detector_holder: list[object] = []

    def source_factory() -> VideoSource:
        from linecrossing.video import RTSPVideoSource

        return RTSPVideoSource(
            source_uri,
            camera_id_text,
            open_timeout_ms=settings.rtsp_open_timeout_ms,
            read_timeout_ms=settings.rtsp_read_timeout_ms,
        )

    def line_provider(_camera_id: str) -> list[VirtualLine]:
        with session_factory() as session:
            records = VirtualLineRepository(session).list_by_camera(
                camera_id, offset=0, limit=500, active_only=True
            )
            return [
                VirtualLine(
                    id=str(record.id),
                    camera_id=camera_id_text,
                    start_normalized=Point(record.x1_normalized, record.y1_normalized),
                    end_normalized=Point(record.x2_normalized, record.y2_normalized),
                    enabled_directions=frozenset(
                        CrossingDirection(value) for value in record.enabled_directions
                    ),
                    dead_band_px=record.dead_band_px,
                    confirmation_observations=record.confirmation_observations,
                    cooldown_seconds=record.cooldown_seconds,
                )
                for record in records
            ]

    def pipeline_factory(source: VideoSource):
        from linecrossing.detectors.rtdetrv2 import RTDETRv2Detector
        from linecrossing.pipeline import VisionPipeline
        from linecrossing.trackers.bytetrack import ByteTrackAdapter

        with session_factory() as session:
            active_model = session.scalar(
                select(ModelVersionRecord).where(ModelVersionRecord.is_active.is_(True))
            )
            if active_model is not None:
                model_signature = (active_model.id, active_model.sha256)
                model_directory = _resolve_model_directory(
                    LocalArtifactStore(settings.artifact_root_path),
                    active_model.artifact_path,
                    active_model.sha256,
                )
                person_ids = [
                    int(label_id)
                    for label_id, label_name in active_model.class_map.items()
                    if str(label_name).strip().lower() == "person"
                ]
                if len(person_ids) != 1:
                    raise RuntimeError("active model manifest must define exactly one person class")
                person_class_id = person_ids[0]
                confidence_threshold = float(
                    active_model.inference_config.get(
                        "confidence_threshold", settings.detector_confidence_threshold
                    )
                )
                device = active_model.inference_config.get("device", settings.model_device)
            else:
                model_signature = ("fallback", settings.model_checkpoint_path)
                model_directory = (
                    Path(settings.model_checkpoint_path)
                    if settings.model_checkpoint_path
                    else None
                )
                person_class_id = settings.person_class_id
                confidence_threshold = settings.detector_confidence_threshold
                device = settings.model_device

        if model_directory is None:
            raise RuntimeError("no active model is registered and no fallback checkpoint is configured")
        if not detector_holder or detector_holder[0][0] != model_signature:
            detector = RTDETRv2Detector.from_pretrained(
                model_directory,
                device=str(device) if device else None,
                person_class_id=person_class_id,
                confidence_threshold=confidence_threshold,
            )
            detector_holder[:] = [(model_signature, detector)]
        tracker = ByteTrackAdapter.from_official(
            camera_id_text,
            source.session_id,  # type: ignore[attr-defined]
            track_thresh=settings.tracker_track_threshold,
            track_buffer=settings.tracker_track_buffer,
            match_thresh=settings.tracker_match_threshold,
            frame_rate=settings.tracker_frame_rate,
        )
        return VisionPipeline(detector_holder[0][1], tracker, line_provider)

    def event_sink(event) -> None:
        with session_factory() as session:
            EventRepository(session).append(event)
            session.commit()

    return CameraWorker(
        camera_id=camera_id_text,
        source_factory=source_factory,
        pipeline_factory=pipeline_factory,
        event_sink=event_sink,
        max_queue_size=settings.camera_frame_queue_size,
        max_retries=settings.camera_max_retries,
        retry_base_seconds=settings.camera_retry_base_seconds,
        retry_max_seconds=settings.camera_retry_max_seconds,
        event_delivery_attempts=settings.event_delivery_attempts,
    )
