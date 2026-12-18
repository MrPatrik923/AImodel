"""Deterministic train/validation/test assignment by source-video group."""

from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any


def split_by_group(
    items: Sequence[Mapping[str, Any]],
    *,
    group_key: str,
    ratios: Mapping[str, float],
    seed: int,
) -> dict[str, list[Mapping[str, Any]]]:
    """Split complete groups, never individual neighboring frames, across datasets."""
    required = {"train", "validation", "test"}
    if set(ratios) != required:
        raise ValueError("ratios must define exactly train, validation and test")
    if any(not math.isfinite(value) or value < 0 for value in ratios.values()):
        raise ValueError("split ratios must be finite and non-negative")
    if not math.isclose(sum(ratios.values()), 1.0, rel_tol=0.0, abs_tol=1e-9):
        raise ValueError("split ratios must sum to 1")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")

    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for item in items:
        group_value = item.get(group_key)
        if not isinstance(group_value, str) or not group_value.strip():
            raise ValueError(f"each item must have a non-empty {group_key}")
        groups[group_value].append(item)
    if len(groups) < 2:
        raise ValueError("at least two source groups are required")

    group_ids = sorted(groups)
    random.Random(seed).shuffle(group_ids)
    names = ("train", "validation", "test")
    exact_counts = {name: ratios[name] * len(group_ids) for name in names}
    counts = {name: math.floor(exact_counts[name]) for name in names}
    remainder = len(group_ids) - sum(counts.values())
    priority = sorted(names, key=lambda name: exact_counts[name] - counts[name], reverse=True)
    for name in priority[:remainder]:
        counts[name] += 1

    positive = [name for name in names if ratios[name] > 0]
    if len(group_ids) >= len(positive):
        for name in positive:
            if counts[name] == 0:
                donor = max(
                    (candidate for candidate in names if counts[candidate] > 1),
                    key=counts.get,
                )
                counts[donor] -= 1
                counts[name] += 1

    output: dict[str, list[Mapping[str, Any]]] = {name: [] for name in names}
    cursor = 0
    for name in names:
        selected = group_ids[cursor : cursor + counts[name]]
        cursor += counts[name]
        for group_id in selected:
            output[name].extend(groups[group_id])
    return output
