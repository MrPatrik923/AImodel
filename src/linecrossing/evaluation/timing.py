"""Simple runtime summaries for reproducible inference benchmarks."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RuntimeMetrics:
    frames_processed: int
    total_inference_seconds: float
    average_latency_ms: float
    p95_latency_ms: float
    frames_per_second: float


def summarize_latencies(latencies_ms: Iterable[float]) -> RuntimeMetrics:
    """Summarize per-frame inference latencies using the nearest-rank p95."""
    values: list[float] = []
    for raw_value in latencies_ms:
        if isinstance(raw_value, bool):
            raise ValueError("latency values must be finite and non-negative")
        try:
            value = float(raw_value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("latency values must be finite and non-negative") from exc
        if not math.isfinite(value) or value < 0:
            raise ValueError("latency values must be finite and non-negative")
        values.append(value)

    if not values:
        return RuntimeMetrics(0, 0.0, 0.0, 0.0, 0.0)

    total_ms = sum(values)
    average_ms = total_ms / len(values)
    ordered = sorted(values)
    p95_index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    total_seconds = total_ms / 1000.0
    fps = len(values) / total_seconds if total_seconds > 0 else 0.0
    return RuntimeMetrics(
        frames_processed=len(values),
        total_inference_seconds=total_seconds,
        average_latency_ms=average_ms,
        p95_latency_ms=ordered[p95_index],
        frames_per_second=fps,
    )
