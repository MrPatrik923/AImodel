import pytest

from linecrossing.evaluation.timing import summarize_latencies


def test_runtime_summary_reports_mean_p95_fps_and_total_time():
    metrics = summarize_latencies([10, 20, 30, 40, 50])

    assert metrics.frames_processed == 5
    assert metrics.total_inference_seconds == pytest.approx(0.15)
    assert metrics.average_latency_ms == pytest.approx(30.0)
    assert metrics.p95_latency_ms == pytest.approx(50.0)
    assert metrics.frames_per_second == pytest.approx(5 / 0.15)


def test_empty_latency_list_returns_zero_metrics():
    metrics = summarize_latencies([])

    assert metrics.frames_processed == 0
    assert metrics.total_inference_seconds == 0.0
    assert metrics.average_latency_ms == 0.0
    assert metrics.p95_latency_ms == 0.0
    assert metrics.frames_per_second == 0.0


def test_negative_or_non_finite_latency_is_rejected():
    with pytest.raises(ValueError, match="finite and non-negative"):
        summarize_latencies([10, -1])
    with pytest.raises(ValueError, match="finite and non-negative"):
        summarize_latencies([float("nan")])


def test_zero_duration_does_not_report_infinite_fps():
    metrics = summarize_latencies([0, 0])

    assert metrics.frames_processed == 2
    assert metrics.frames_per_second == 0.0
