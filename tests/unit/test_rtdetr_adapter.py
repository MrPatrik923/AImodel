from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from linecrossing.detectors.rtdetrv2 import RTDETRv2Detector
from linecrossing.domain import BoundingBox
from linecrossing.interfaces import Frame


def make_frame(image=None):
    if image is None:
        image = SimpleNamespace(shape=(100, 200, 3))
    return Frame(
        camera_id="camera-1",
        session_id=uuid4(),
        frame_number=0,
        timestamp=datetime(2026, 12, 18, tzinfo=UTC),
        image=image,
    )


def test_detector_filters_non_person_and_low_confidence_detections():
    def predictor(image, width, height):
        return [
            (10, 20, 40, 80, 0.95, 0),
            (50, 20, 80, 80, 0.99, 2),
            (90, 20, 120, 80, 0.20, 0),
        ]
    detector = RTDETRv2Detector(
        predictor=predictor, person_class_id=0, confidence_threshold=0.5
    )

    detections = detector.detect(make_frame())

    assert len(detections) == 1
    assert detections[0].bbox == BoundingBox(10, 20, 40, 80)
    assert detections[0].confidence == 0.95
    assert detections[0].class_id == 0


def test_detector_clips_boxes_to_frame_and_skips_empty_boxes():
    def predictor(image, width, height):
        return [
            (-10, 5, 50, 90, 0.8, 0),
            (210, 10, 240, 40, 0.9, 0),
            (15, 15, 15, 30, 0.9, 0),
        ]
    detector = RTDETRv2Detector(predictor=predictor, person_class_id=0)

    detections = detector.detect(make_frame())

    assert len(detections) == 1
    assert detections[0].bbox == BoundingBox(0, 5, 50, 90)


def test_detector_does_not_mutate_source_frame_pixels():
    import numpy as np

    image = np.zeros((10, 20, 3), dtype=np.uint8)
    original = image.copy()
    detector = RTDETRv2Detector(
        predictor=lambda image, width, height: [], person_class_id=0
    )

    detector.detect(make_frame(image))

    assert np.array_equal(image, original)


def test_detector_rejects_invalid_prediction_rows():
    def predictor(image, width, height):
        return [(1, 2, 3, 4, 0.8)]
    detector = RTDETRv2Detector(predictor=predictor)

    with pytest.raises(ValueError, match="six values"):
        detector.detect(make_frame())
