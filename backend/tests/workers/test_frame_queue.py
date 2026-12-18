from queue import Empty

import pytest

from app.workers.frame_queue import FrameQueue


def test_frame_queue_drops_oldest_when_full_and_counts_drop():
    queue = FrameQueue(maxsize=2)
    queue.put("frame-1")
    queue.put("frame-2")
    queue.put("frame-3")

    assert queue.get_nowait() == "frame-2"
    assert queue.get_nowait() == "frame-3"
    assert queue.dropped_frames == 1
    with pytest.raises(Empty):
        queue.get_nowait()


def test_frame_queue_clear_does_not_count_intentional_cleanup_as_overflow():
    queue = FrameQueue(maxsize=4)
    queue.put(1)
    queue.put(2)

    assert queue.clear() == 2
    assert queue.qsize == 0
    assert queue.dropped_frames == 0


def test_frame_queue_rejects_zero_capacity():
    with pytest.raises(ValueError):
        FrameQueue(maxsize=0)
