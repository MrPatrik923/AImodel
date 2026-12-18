"""One-to-one event-level evaluation for virtual-line crossings."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from collections.abc import Iterable

from linecrossing.domain import CrossingEvent


@dataclass(frozen=True, slots=True)
class EventEvaluation:
    true_positives: int
    false_positives: int
    false_negatives: int
    duplicate_predictions: int
    direction_errors: int
    precision: float
    recall: float
    f1: float


def evaluate_crossing_events(
    predictions: Iterable[CrossingEvent],
    ground_truth: Iterable[CrossingEvent],
    tolerance: timedelta,
) -> EventEvaluation:
    """Match predicted events to ground truth without double-counting."""
    if not isinstance(tolerance, timedelta) or tolerance < timedelta(0):
        raise ValueError("tolerance must be a non-negative timedelta")

    predicted = tuple(predictions)
    actual = tuple(ground_truth)
    if not all(isinstance(event, CrossingEvent) for event in (*predicted, *actual)):
        raise TypeError("predictions and ground_truth must contain CrossingEvent values")

    unmatched_predictions = set(range(len(predicted)))
    resolved_ground_truth: set[int] = set()
    true_positives = 0
    direction_errors = 0

    ordered_ground_truth = sorted(
        enumerate(actual), key=lambda item: (item[1].crossed_at, item[0])
    )
    for gt_index, gt_event in ordered_ground_truth:
        candidates: list[tuple[bool, float, int]] = []
        for pred_index in unmatched_predictions:
            predicted_event = predicted[pred_index]
            if (
                predicted_event.camera_id != gt_event.camera_id
                or predicted_event.line_id != gt_event.line_id
            ):
                continue
            delta = abs(predicted_event.crossed_at - gt_event.crossed_at)
            if delta <= tolerance:
                candidates.append(
                    (
                        predicted_event.direction is not gt_event.direction,
                        delta.total_seconds(),
                        pred_index,
                    )
                )

        if not candidates:
            continue
        direction_mismatch, _, chosen_index = min(candidates)
        unmatched_predictions.remove(chosen_index)
        resolved_ground_truth.add(gt_index)
        if direction_mismatch:
            direction_errors += 1
        else:
            true_positives += 1

    false_positives = len(predicted) - true_positives
    false_negatives = len(actual) - true_positives
    duplicate_predictions = sum(
        1
        for pred_index in unmatched_predictions
        if any(
            predicted[pred_index].camera_id == actual[gt_index].camera_id
            and predicted[pred_index].line_id == actual[gt_index].line_id
            and abs(predicted[pred_index].crossed_at - actual[gt_index].crossed_at)
            <= tolerance
            for gt_index in resolved_ground_truth
        )
    )

    precision = true_positives / (true_positives + false_positives) if predicted else 0.0
    recall = true_positives / (true_positives + false_negatives) if actual else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    return EventEvaluation(
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=false_negatives,
        duplicate_predictions=duplicate_predictions,
        direction_errors=direction_errors,
        precision=precision,
        recall=recall,
        f1=f1,
    )
