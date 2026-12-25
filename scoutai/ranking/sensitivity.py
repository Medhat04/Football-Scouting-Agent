"""Sensitivity helpers for the deterministic ranking.

A sensitivity run changes only the weights in ``configs/ranking/weights.yaml``
(at runtime, without rewriting the file) and compares the resulting table with
the baseline. It never re-computes player metrics.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any


def _key(row: Mapping) -> tuple[str, str, int]:
    return (str(row["pool"]), str(row["role"]), int(row["player_id"]))


def _group(row: Mapping) -> tuple[str, str]:
    return (str(row["pool"]), str(row["role"]))


def _ranks(rows: Iterable[Mapping]) -> dict[tuple[str, str, int], int]:
    return {_key(row): int(row["rank"]) for row in rows}


def mean_abs_rank_change(base: Iterable[Mapping], variant: Iterable[Mapping]) -> float:
    """Mean absolute rank change across players present in both tables."""
    before = _ranks(base)
    after = _ranks(variant)
    common = before.keys() & after.keys()
    if not common:
        return 0.0
    return sum(abs(before[key] - after[key]) for key in common) / len(common)


def top_n_overlap(
    base: Iterable[Mapping],
    variant: Iterable[Mapping],
    top_n: int = 10,
    per_group: bool = False,
) -> float | dict[tuple[str, str], float]:
    """Jaccard overlap of each group's top-N players.

    With ``per_group=False`` the average across groups is returned; otherwise
    a mapping keyed by ``(pool, role)`` is returned.
    """
    if top_n <= 0:
        raise ValueError("top_n must be positive")

    def grouped(rows: Iterable[Mapping]) -> dict[tuple[str, str], set[tuple[str, str, int]]]:
        result: defaultdict[tuple[str, str], list[tuple[tuple[str, str, int], int]]] = defaultdict(list)
        for row in rows:
            result[_group(row)].append((_key(row), int(row["rank"])))
        return {group: {key for key, rank in sorted(entries, key=lambda item: item[1])[:top_n]} for group, entries in result.items()}

    before = grouped(base)
    after = grouped(variant)
    groups = before.keys() & after.keys()
    if not groups:
        return {} if per_group else 0.0

    overlaps: dict[tuple[str, str], float] = {}
    for group in groups:
        top_before, top_after = before[group], after[group]
        union = top_before | top_after
        overlaps[group] = len(top_before & top_after) / len(union) if union else 0.0
    return overlaps if per_group else sum(overlaps.values()) / len(overlaps)


def spearman_correlation(
    base: Iterable[Mapping],
    variant: Iterable[Mapping],
    per_group: bool = False,
) -> float | None | dict[tuple[str, str], float | None]:
    """Spearman correlation of ranks, computed inside each ``(pool, role)`` group.

    Ranks already contain deterministic tie-breaks, so they are unique within a
    group. Groups with fewer than two players return ``None`` because a
    correlation is undefined for them.
    """
    before = _ranks(base)
    after = _ranks(variant)
    grouped: defaultdict[tuple[str, str], list[tuple[int, int]]] = defaultdict(list)
    for key in before.keys() & after.keys():
        grouped[_key_to_group(key)].append((before[key], after[key]))

    correlations: dict[tuple[str, str], float | None] = {}
    for group, pairs in grouped.items():
        if len(pairs) < 2:
            correlations[group] = None
            continue
        xs = [x for x, _ in pairs]
        ys = [y for _, y in pairs]
        mx = sum(xs) / len(xs)
        my = sum(ys) / len(ys)
        covariance = sum((x - mx) * (y - my) for x, y in pairs)
        variance_x = sum((x - mx) ** 2 for x in xs)
        variance_y = sum((y - my) ** 2 for y in ys)
        denominator = math.sqrt(variance_x * variance_y)
        correlations[group] = covariance / denominator if denominator else None

    if per_group:
        return correlations
    defined = [value for value in correlations.values() if value is not None]
    return sum(defined) / len(defined) if defined else None


def _key_to_group(key: tuple[str, str, int]) -> tuple[str, str]:
    return key[0], key[1]


def sensitivity_report(
    base: Iterable[Mapping],
    variant: Iterable[Mapping],
    top_n: int = 10,
) -> dict[str, Any]:
    """Summarise how far a weight change moves the ranking."""
    before = _ranks(base)
    after = _ranks(variant)
    common = before.keys() & after.keys()
    deltas = [abs(before[key] - after[key]) for key in common]
    overlaps = top_n_overlap(base, variant, top_n=top_n, per_group=True)
    assert isinstance(overlaps, dict)
    spearman = spearman_correlation(base, variant, per_group=True)
    assert isinstance(spearman, dict)
    defined = [value for value in spearman.values() if value is not None]
    return {
        "players_compared": len(common),
        "mean_abs_rank_change": round(sum(deltas) / len(deltas), 4) if deltas else 0.0,
        "max_abs_rank_change": max(deltas) if deltas else 0,
        "mean_spearman": round(sum(defined) / len(defined), 4) if defined else None,
        "top_n": top_n,
        "mean_top_n_overlap": round(sum(overlaps.values()) / len(overlaps), 4) if overlaps else 0.0,
        "top_n_overlap_by_group": {
            f"{pool}|{role}": round(value, 4) for (pool, role), value in sorted(overlaps.items())
        },
        "spearman_by_group": {
            f"{pool}|{role}": (round(value, 4) if value is not None else None)
            for (pool, role), value in sorted(spearman.items())
        },
    }
