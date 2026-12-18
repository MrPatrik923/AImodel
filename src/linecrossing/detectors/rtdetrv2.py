"""RT-DETRv2 person detector adapter with local-only checkpoint loading."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

from linecrossing.domain import BoundingBox, Detection
from linecrossing.interfaces import Frame

PredictionRow = Sequence[float | int]
Predictor = Callable[[Any, int, int], Iterable[PredictionRow]]


class RTDETRv2Detector:
    """Adapt RT-DETRv2 output rows to the common Detection type.

    Each prediction row contains x1, y1, x2, y2, confidence and class_id.
    Coordinates are in the original frame's pixel space.
    """

    def __init__(
        self,
        predictor: Predictor,
        *,
        person_class_id: int = 0,
        confidence_threshold: float = 0.25,
    ) -> None:
        if isinstance(person_class_id, bool) or not isinstance(person_class_id, int):
            raise ValueError("person_class_id must be an integer")
        if person_class_id < 0:
            raise ValueError("person_class_id must be non-negative")
        if (
            isinstance(confidence_threshold, bool)
            or not isinstance(confidence_threshold, (int, float))
            or not math.isfinite(confidence_threshold)
            or not 0 <= confidence_threshold <= 1
        ):
            raise ValueError("confidence_threshold must be between 0 and 1")
        self._predictor = predictor
        self.person_class_id = person_class_id
        self.confidence_threshold = float(confidence_threshold)

    @classmethod
    def from_pretrained(
        cls,
        checkpoint_path: str | Path,
        *,
        device: str | None = None,
        person_class_id: int | None = None,
        confidence_threshold: float = 0.25,
    ) -> RTDETRv2Detector:
        """Load a local Hugging Face checkpoint; network downloads are disabled."""
        path = Path(checkpoint_path).expanduser().resolve()
        if not path.is_dir():
            raise FileNotFoundError(f"local RT-DETRv2 checkpoint directory not found: {path}")

        try:
            import numpy as np
            import torch
            from transformers import RTDetrImageProcessor, RTDetrV2ForObjectDetection
        except ImportError as exc:
            raise RuntimeError(
                "RT-DETRv2 inference requires the detection extra "
                "(PyTorch, Transformers and NumPy)"
            ) from exc

        processor = RTDetrImageProcessor.from_pretrained(str(path), local_files_only=True)
        model = RTDetrV2ForObjectDetection.from_pretrained(
            str(path), local_files_only=True
        )
        chosen_device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        model.to(chosen_device)
        model.eval()

        if person_class_id is None:
            labels = getattr(model.config, "id2label", {}) or {}
            person_labels = [
                int(label_id)
                for label_id, label_name in labels.items()
                if str(label_name).strip().lower() == "person"
            ]
            if not person_labels:
                raise ValueError(
                    "checkpoint label map has no person class; provide person_class_id"
                )
            resolved_person_id = person_labels[0]
        else:
            resolved_person_id = person_class_id

        def predict(image: Any, width: int, height: int) -> Iterable[PredictionRow]:
            source = np.asarray(image)
            if source.ndim != 3 or source.shape[2] < 3:
                raise ValueError("RT-DETRv2 expects a color frame with at least 3 channels")
            # OpenCV frames are BGR; the image processor expects RGB.
            rgb = np.ascontiguousarray(source[:, :, :3][:, :, ::-1])
            inputs = processor(images=rgb, return_tensors="pt")
            inputs = {key: value.to(chosen_device) for key, value in inputs.items()}
            with torch.inference_mode():
                outputs = model(**inputs)
            target_sizes = torch.tensor([[height, width]], device=chosen_device)
            results = processor.post_process_object_detection(
                outputs,
                target_sizes=target_sizes,
                threshold=0.0,
            )
            result = results[0]
            rows: list[PredictionRow] = []
            for box, score, label_id in zip(
                result["boxes"], result["scores"], result["labels"], strict=True
            ):
                coordinates = box.detach().cpu().tolist()
                rows.append(
                    (
                        coordinates[0],
                        coordinates[1],
                        coordinates[2],
                        coordinates[3],
                        float(score.detach().cpu().item()),
                        int(label_id.detach().cpu().item()),
                    )
                )
            return rows

        return cls(
            predict,
            person_class_id=resolved_person_id,
            confidence_threshold=confidence_threshold,
        )

    @staticmethod
    def _frame_dimensions(frame: Frame) -> tuple[int, int]:
        shape = getattr(frame.image, "shape", None)
        if shape is None or len(shape) < 2:
            raise ValueError("frame image must expose a shape with height and width")
        height, width = int(shape[0]), int(shape[1])
        if height <= 0 or width <= 0:
            raise ValueError("frame image dimensions must be positive")
        return width, height

    def detect(self, frame: Frame) -> list[Detection]:
        width, height = self._frame_dimensions(frame)
        output: list[Detection] = []
        for row in self._predictor(frame.image, width, height):
            if len(row) != 6:
                raise ValueError("each RT-DETRv2 prediction row must contain six values")
            try:
                numbers = tuple(float(value) for value in row)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("prediction rows must contain numeric values") from exc
            if not all(math.isfinite(value) for value in numbers):
                raise ValueError("prediction rows must contain finite values")
            if not numbers[5].is_integer():
                raise ValueError("prediction class_id must be an integer")

            class_id = int(numbers[5])
            confidence = numbers[4]
            if not 0.0 <= confidence <= 1.0:
                raise ValueError("prediction confidence must be between 0 and 1")
            if class_id != self.person_class_id or confidence < self.confidence_threshold:
                continue

            left = min(float(width), max(0.0, numbers[0]))
            top = min(float(height), max(0.0, numbers[1]))
            right = min(float(width), max(0.0, numbers[2]))
            bottom = min(float(height), max(0.0, numbers[3]))
            if right <= left or bottom <= top:
                continue
            output.append(
                Detection(
                    bbox=BoundingBox(left, top, right, bottom),
                    confidence=confidence,
                    class_id=class_id,
                )
            )
        return output
