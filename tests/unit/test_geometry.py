import pytest

from linecrossing.domain import (
    BoundingBox,
    CrossingDirection,
    FrameSize,
    Point,
    VirtualLine,
)
from linecrossing.geometry import (
    footpoint,
    line_to_pixels,
    segments_intersect,
    signed_distance,
)


def make_line(**overrides):
    values = {
        "id": "line-1",
        "camera_id": "camera-1",
        "start_normalized": Point(0.1, 0.5),
        "end_normalized": Point(0.9, 0.5),
        "enabled_directions": frozenset({CrossingDirection.A_TO_B}),
        "dead_band_px": 3.0,
        "confirmation_observations": 2,
        "cooldown_seconds": 1.0,
    }
    values.update(overrides)
    return VirtualLine(**values)


def test_footpoint_is_bottom_center_of_bounding_box():
    assert footpoint(BoundingBox(10, 20, 30, 80)) == Point(20, 80)


def test_normalized_line_scales_with_frame_size():
    line = make_line(
        start_normalized=Point(0.25, 0.5),
        end_normalized=Point(0.75, 0.5),
    )
    assert line_to_pixels(line, FrameSize(640, 480)) == (
        Point(160, 240),
        Point(480, 240),
    )


def test_signed_distance_is_positive_on_left_side_of_oriented_line():
    assert signed_distance(Point(5, 5), Point(0, 0), Point(10, 0)) == pytest.approx(5)


def test_signed_distance_is_negative_on_right_side_of_oriented_line():
    assert signed_distance(Point(5, -4), Point(0, 0), Point(10, 0)) == pytest.approx(-4)


def test_signed_distance_rejects_degenerate_line():
    with pytest.raises(ValueError):
        signed_distance(Point(1, 1), Point(2, 2), Point(2, 2))


def test_segments_intersect_when_they_cross():
    assert segments_intersect(Point(0, 0), Point(10, 10), Point(0, 10), Point(10, 0))


def test_segments_do_not_intersect_when_supporting_lines_cross_outside_segment():
    assert not segments_intersect(
        Point(-5, 0), Point(-1, 0), Point(0, -2), Point(0, 2)
    )


def test_segments_do_not_intersect_when_parallel_and_separate():
    assert not segments_intersect(
        Point(0, 0), Point(10, 0), Point(0, 1), Point(10, 1)
    )


def test_segments_intersect_when_an_endpoint_touches():
    assert segments_intersect(
        Point(0, 0), Point(5, 0), Point(5, 0), Point(5, 5)
    )
