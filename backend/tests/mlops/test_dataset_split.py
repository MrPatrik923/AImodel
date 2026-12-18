import pytest

from app.mlops.datasets.split import split_by_group


def test_group_split_is_deterministic_and_has_no_source_video_leakage():
    items = [
        {"frame_id": f"{video}-{frame}", "source_video": video}
        for video in [f"video-{index}" for index in range(10)]
        for frame in range(5)
    ]
    ratios = {"train": 0.7, "validation": 0.2, "test": 0.1}
    first = split_by_group(items, group_key="source_video", ratios=ratios, seed=42)
    second = split_by_group(items, group_key="source_video", ratios=ratios, seed=42)
    assert first == second
    groups = {
        name: {item["source_video"] for item in rows}
        for name, rows in first.items()
    }
    assert groups["train"].isdisjoint(groups["validation"])
    assert groups["train"].isdisjoint(groups["test"])
    assert groups["validation"].isdisjoint(groups["test"])
    assert sum(len(rows) for rows in first.values()) == len(items)


def test_group_split_rejects_missing_group_and_invalid_ratios():
    with pytest.raises(ValueError):
        split_by_group(
            [{"frame": 1}],
            group_key="source_video",
            ratios={"train": 0.8, "validation": 0.1, "test": 0.1},
            seed=1,
        )
    with pytest.raises(ValueError):
        split_by_group(
            [{"source_video": "a"}, {"source_video": "b"}],
            group_key="source_video",
            ratios={"train": 0.7, "validation": 0.2, "test": 0.2},
            seed=1,
        )
