from datetime import timedelta

import pytest

from linecrossing.domain import CrossingDirection
from linecrossing.evaluation.events import evaluate_crossing_events
from tests.unit._helpers import make_crossing_event


def test_event_evaluation_matches_events_one_to_one_and_counts_duplicates():
    ground_truth = [make_crossing_event(seconds=10, direction=CrossingDirection.A_TO_B)]
    predictions = [
        make_crossing_event(seconds=10.2, direction=CrossingDirection.A_TO_B),
        make_crossing_event(seconds=10.3, direction=CrossingDirection.A_TO_B),
    ]

    report = evaluate_crossing_events(predictions, ground_truth, timedelta(seconds=1))

    assert report.true_positives == 1
    assert report.false_positives == 1
    assert report.false_negatives == 0
    assert report.duplicate_predictions == 1
    assert report.direction_errors == 0
    assert report.precision == pytest.approx(0.5)
    assert report.recall == pytest.approx(1.0)
    assert report.f1 == pytest.approx(2 / 3)


def test_event_evaluation_counts_wrong_direction_as_fp_and_fn():
    ground_truth = [make_crossing_event(seconds=10, direction=CrossingDirection.A_TO_B)]
    predictions = [make_crossing_event(seconds=10, direction=CrossingDirection.B_TO_A)]

    report = evaluate_crossing_events(predictions, ground_truth, timedelta(seconds=1))

    assert report.true_positives == 0
    assert report.false_positives == 1
    assert report.false_negatives == 1
    assert report.direction_errors == 1


def test_events_outside_time_tolerance_do_not_match():
    ground_truth = [make_crossing_event(seconds=10)]
    predictions = [make_crossing_event(seconds=12)]

    report = evaluate_crossing_events(predictions, ground_truth, timedelta(seconds=1))

    assert report.true_positives == 0
    assert report.false_positives == 1
    assert report.false_negatives == 1


def test_events_from_different_cameras_or_lines_do_not_match():
    ground_truth = [make_crossing_event(seconds=10, camera_id="camera-1", line_id="line-1")]
    predictions = [make_crossing_event(seconds=10, camera_id="camera-2", line_id="line-1")]

    report = evaluate_crossing_events(predictions, ground_truth, timedelta(seconds=1))

    assert report.true_positives == 0
    assert report.false_positives == 1
    assert report.false_negatives == 1


def test_empty_event_sets_return_zero_metrics():
    report = evaluate_crossing_events([], [], timedelta(seconds=1))

    assert report.true_positives == 0
    assert report.false_positives == 0
    assert report.false_negatives == 0
    assert report.precision == 0.0
    assert report.recall == 0.0
    assert report.f1 == 0.0


def test_negative_tolerance_is_rejected():
    with pytest.raises(ValueError, match="non-negative"):
        evaluate_crossing_events([], [], timedelta(seconds=-1))
