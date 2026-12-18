"""Pure geometry helpers used by the line-crossing engine."""

from __future__ import annotations

import math

from .domain import BoundingBox, FrameSize, Point, VirtualLine


def footpoint(bbox: BoundingBox) -> Point:
    """Return the bottom-center point of a person bounding box."""
    return Point((bbox.x1 + bbox.x2) / 2.0, bbox.y2)


def line_to_pixels(line: VirtualLine, size: FrameSize) -> tuple[Point, Point]:
    """Convert frame-normalized endpoints to continuous image pixel coordinates.

    Normalized x/y are multiplied by width/height (not width-1/height-1), so
    the normalized range [0, 1] describes the full image extent including its
    right and bottom boundaries.
    """
    return (
        Point(line.start_normalized.x * size.width, line.start_normalized.y * size.height),
        Point(line.end_normalized.x * size.width, line.end_normalized.y * size.height),
    )


def signed_distance(point: Point, line_start: Point, line_end: Point) -> float:
    """Return signed perpendicular distance in pixels from an oriented line.

    Positive values are on the left-hand side when looking from start to end;
    negative values are on the right-hand side.
    """
    dx = line_end.x - line_start.x
    dy = line_end.y - line_start.y
    length = math.hypot(dx, dy)
    if length == 0.0:
        raise ValueError("cannot compute distance to a zero-length line")
    return (dx * (point.y - line_start.y) - dy * (point.x - line_start.x)) / length


def _orientation(a: Point, b: Point, c: Point) -> float:
    return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)


def _on_segment(a: Point, b: Point, p: Point, epsilon: float) -> bool:
    return (
        abs(_orientation(a, b, p)) <= epsilon
        and min(a.x, b.x) - epsilon <= p.x <= max(a.x, b.x) + epsilon
        and min(a.y, b.y) - epsilon <= p.y <= max(a.y, b.y) + epsilon
    )


def segments_intersect(
    a1: Point,
    a2: Point,
    b1: Point,
    b2: Point,
    *,
    epsilon: float = 1e-9,
) -> bool:
    """Return whether two finite segments intersect, including endpoint touches."""
    if not math.isfinite(epsilon) or epsilon < 0:
        raise ValueError("epsilon must be finite and non-negative")

    if a1 == a2 and b1 == b2:
        return math.hypot(a1.x - b1.x, a1.y - b1.y) <= epsilon
    if a1 == a2:
        return _on_segment(b1, b2, a1, epsilon)
    if b1 == b2:
        return _on_segment(a1, a2, b1, epsilon)

    o1 = _orientation(a1, a2, b1)
    o2 = _orientation(a1, a2, b2)
    o3 = _orientation(b1, b2, a1)
    o4 = _orientation(b1, b2, a2)

    if ((o1 > epsilon and o2 < -epsilon) or (o1 < -epsilon and o2 > epsilon)) and (
        (o3 > epsilon and o4 < -epsilon) or (o3 < -epsilon and o4 > epsilon)
    ):
        return True

    return (
        (abs(o1) <= epsilon and _on_segment(a1, a2, b1, epsilon))
        or (abs(o2) <= epsilon and _on_segment(a1, a2, b2, epsilon))
        or (abs(o3) <= epsilon and _on_segment(b1, b2, a1, epsilon))
        or (abs(o4) <= epsilon and _on_segment(b1, b2, a2, epsilon))
    )
