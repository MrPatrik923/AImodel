"""Reproducible RT-DETRv2 fine-tuning on authorized COCO-format person annotations."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.mlops.manifests import DatasetManifest, TrainingRunManifest


class TrainingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: str = Field(min_length=1, max_length=120)
    initial_checkpoint: Path
    dataset_manifest: Path
    train_annotations: Path
    train_images: Path
    validation_annotations: Path
    validation_images: Path
    output_root: Path
    dependency_file: Path
    num_train_epochs: float = Field(default=20, gt=0, le=500)
    batch_size: int = Field(default=8, ge=1, le=256)
    learning_rate: float = Field(default=0.00005, gt=0, le=1)
    weight_decay: float = Field(default=0.0001, ge=0, le=1)
    warmup_ratio: float = Field(default=0.05, ge=0, lt=1)
    seed: int = Field(default=42, ge=0, le=2**32 - 1)
    device: str | None = None

    @model_validator(mode="after")
    def validate_paths(self) -> TrainingConfig:
        for name in (
            "initial_checkpoint", "dataset_manifest", "train_annotations",
            "train_images", "validation_annotations", "validation_images", "dependency_file",
        ):
            if not getattr(self, name).exists():
                raise ValueError(f"{name} does not exist: {getattr(self, name)}")
        if not self.initial_checkpoint.is_dir():
            raise ValueError("initial_checkpoint must be a local directory")
        if not self.train_annotations.is_file() or not self.validation_annotations.is_file():
            raise ValueError("train and validation annotations must be files")
        if not self.train_images.is_dir() or not self.validation_images.is_dir():
            raise ValueError("train and validation image paths must be directories")
        return self


@dataclass(frozen=True, slots=True)
class CocoRecord:
    image_path: Path
    image_id: int
    annotations: tuple[dict[str, Any], ...]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _load_coco_records(
    annotation_path: Path,
    image_root: Path,
    dataset_manifest: DatasetManifest,
    expected_split: str,
) -> list[CocoRecord]:
    data = json.loads(annotation_path.read_text(encoding="utf-8"))
    categories = {
        int(category["id"]): str(category["name"]).strip().lower()
        for category in data.get("categories", [])
    }
    person_categories = {category_id for category_id, name in categories.items() if name == "person"}
    if len(person_categories) != 1:
        raise ValueError("COCO annotations must define exactly one person category")
    source_splits = dataset_manifest.split_manifest
    source_video_ids = set(dataset_manifest.source_video_ids)

    annotations_by_image: dict[int, list[dict[str, Any]]] = {}
    for annotation in data.get("annotations", []):
        category_id = int(annotation["category_id"])
        if category_id not in person_categories:
            continue
        bbox = annotation.get("bbox")
        if not isinstance(bbox, list) or len(bbox) != 4:
            raise ValueError("each person annotation must contain COCO xywh bbox")
        if any(not isinstance(value, (int, float)) for value in bbox):
            raise ValueError("bbox values must be numeric")
        x, y, width, height = (float(value) for value in bbox)
        if width <= 0 or height <= 0:
            raise ValueError("person bbox width and height must be positive")
        image_id = int(annotation["image_id"])
        annotations_by_image.setdefault(image_id, []).append(
            {
                "image_id": image_id,
                "category_id": 0,
                "bbox": [x, y, width, height],
                "area": float(annotation.get("area", width * height)),
                "iscrowd": int(annotation.get("iscrowd", 0)),
                "segmentation": annotation.get("segmentation", []),
            }
        )

    records: list[CocoRecord] = []
    for image in data.get("images", []):
        image_id = int(image["id"])
        source_video_id = image.get("source_video_id", image.get("video_id"))
        if source_video_id is None:
            raise ValueError(
                "every COCO image must include source_video_id or video_id to prevent split leakage"
            )
        source_video_id = str(source_video_id)
        if source_video_id not in source_video_ids:
            raise ValueError(f"video {source_video_id!r} is missing from dataset manifest")
        if source_splits[source_video_id] != expected_split:
            raise ValueError(
                f"video {source_video_id!r} is assigned to {source_splits[source_video_id]!r}, "
                f"not {expected_split!r}"
            )

        relative = PurePosixPath(str(image["file_name"]))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("COCO image file_name must be a safe relative path")
        image_path = (image_root / Path(*relative.parts)).resolve()
        resolved_root = image_root.resolve()
        if image_path != resolved_root and resolved_root not in image_path.parents:
            raise ValueError("COCO image path escapes the configured image directory")
        if not image_path.is_file():
            raise FileNotFoundError(f"COCO image not found: {image_path}")
        records.append(
            CocoRecord(
                image_path=image_path,
                image_id=image_id,
                annotations=tuple(annotations_by_image.get(image_id, [])),
            )
        )
    if not records:
        raise ValueError(f"{expected_split} dataset contains no images")
    return records


class CocoPersonDataset:
    def __init__(self, records: list[CocoRecord], processor: Any) -> None:
        self.records = records
        self.processor = processor

    def __len__(self) -> int:
        return len(self.records)

    def __getitem__(self, index: int) -> dict[str, Any]:
        from PIL import Image

        record = self.records[index]
        with Image.open(record.image_path) as source:
            image = source.convert("RGB")
        target = {
            "image_id": record.image_id,
            "annotations": [dict(annotation) for annotation in record.annotations],
        }
        encoded = self.processor(images=image, annotations=target, return_tensors="pt")
        return {
            "pixel_values": encoded["pixel_values"][0],
            "labels": encoded["labels"][0],
        }


def collate_person_batch(examples: list[dict[str, Any]]) -> dict[str, Any]:
    import torch

    return {
        "pixel_values": torch.stack([example["pixel_values"] for example in examples]),
        "labels": [example["labels"] for example in examples],
    }


def run_training(config: TrainingConfig) -> dict[str, Any]:
    """Fine-tune a local RT-DETRv2 checkpoint; do not activate the output automatically."""
    import torch
    from transformers import (
        AutoImageProcessor,
        AutoModelForObjectDetection,
        Trainer,
        TrainingArguments,
        set_seed,
    )
    from transformers.trainer_utils import get_last_checkpoint

    dataset_manifest = DatasetManifest.model_validate_json(
        config.dataset_manifest.read_text(encoding="utf-8")
    )
    train_records = _load_coco_records(
        config.train_annotations, config.train_images, dataset_manifest, "train"
    )
    validation_records = _load_coco_records(
        config.validation_annotations, config.validation_images, dataset_manifest, "validation"
    )
    processor = AutoImageProcessor.from_pretrained(
        str(config.initial_checkpoint), local_files_only=True
    )
    model = AutoModelForObjectDetection.from_pretrained(
        str(config.initial_checkpoint),
        local_files_only=True,
        num_labels=1,
        id2label={0: "person"},
        label2id={"person": 0},
        ignore_mismatched_sizes=True,
    )
    model.config.id2label = {0: "person"}
    model.config.label2id = {"person": 0}
    set_seed(config.seed)

    train_dataset = CocoPersonDataset(train_records, processor)
    validation_dataset = CocoPersonDataset(validation_records, processor)
    run_directory = config.output_root / config.run_id
    run_directory.mkdir(parents=True, exist_ok=False)
    checkpoints_directory = run_directory / "checkpoints"

    training_arguments = TrainingArguments(
        output_dir=str(checkpoints_directory),
        num_train_epochs=config.num_train_epochs,
        per_device_train_batch_size=config.batch_size,
        per_device_eval_batch_size=config.batch_size,
        learning_rate=config.learning_rate,
        weight_decay=config.weight_decay,
        warmup_ratio=config.warmup_ratio,
        eval_strategy="epoch",
        save_strategy="epoch",
        logging_strategy="steps",
        logging_steps=25,
        save_total_limit=3,
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        remove_unused_columns=False,
        report_to=[],
        seed=config.seed,
        data_seed=config.seed,
        fp16=bool(config.device != "cpu" and torch.cuda.is_available()),
        use_cpu=config.device == "cpu",
        dataloader_num_workers=2,
    )
    trainer = Trainer(
        model=model,
        args=training_arguments,
        train_dataset=train_dataset,
        eval_dataset=validation_dataset,
        data_collator=collate_person_batch,
        processing_class=processor,
    )
    train_result = trainer.train()
    evaluation = trainer.evaluate()
    best_directory = run_directory / "best"
    last_directory = run_directory / "last"
    trainer.save_model(str(best_directory))
    processor.save_pretrained(str(best_directory))
    last_checkpoint = get_last_checkpoint(str(checkpoints_directory))
    if last_checkpoint:
        shutil.copytree(last_checkpoint, last_directory, dirs_exist_ok=True)
    else:
        trainer.save_model(str(last_directory))
        processor.save_pretrained(str(last_directory))

    try:
        code_revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=Path.cwd(), text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError("training must run from a Git checkout with a committed revision") from exc
    dependency_hash = _sha256_file(config.dependency_file)
    manifest = TrainingRunManifest(
        run_id=config.run_id,
        dataset_version=f"{dataset_manifest.name}:{dataset_manifest.version}",
        config=config.model_dump(mode="json"),
        seed=config.seed,
        code_revision=code_revision,
        dependency_lock_sha256=dependency_hash,
    )
    run_metadata = {
        **manifest.model_dump(mode="json"),
        "best_checkpoint_path": str(best_directory),
        "last_checkpoint_path": str(last_directory),
        "train_metrics": train_result.metrics,
        "evaluation_metrics": evaluation,
        "torch_version": torch.__version__,
    }
    (run_directory / "training-run.json").write_text(
        json.dumps(run_metadata, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )
    trainer.save_state()
    return run_metadata
