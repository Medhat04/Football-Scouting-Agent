"""Tests for ranking sensitivity helpers."""

import pytest

from scoutai.ranking.sensitivity import (
    mean_abs_rank_change,
    sensitivity_report,
    spearman_correlation,
    top_n_overlap,
)


def row(player_id, rank, pool="men_club_2015_16", role="ST"):
    return {"pool": pool, "role": role, "player_id": player_id, "rank": rank}


def test_mean_abs_rank_change_only_uses_common_players():
    base = [row(1, 1), row(2, 2), row(3, 3)]
    variant = [row(1, 3), row(2, 2), row(4, 1)]
    assert mean_abs_rank_change(base, variant) == pytest.approx(1.0)
    assert mean_abs_rank_change(base, []) == 0.0


def test_top_n_overlap_is_group_local():
    base = [row(1, 1), row(2, 2), row(3, 3), row(4, 1, pool="women_club_2023_24")]
    variant = [row(2, 1), row(1, 2), row(3, 3), row(4, 1, pool="women_club_2023_24")]
    overlaps = top_n_overlap(base, variant, top_n=2, per_group=True)
    assert set(overlaps) == {("men_club_2015_16", "ST"), ("women_club_2023_24", "ST")}
    assert overlaps[("men_club_2015_16", "ST")] == 1.0
    assert overlaps[("women_club_2023_24", "ST")] == 1.0
    assert top_n_overlap(base, variant, top_n=2) == pytest.approx(1.0)
    with pytest.raises(ValueError, match="top_n must be positive"):
        top_n_overlap(base, variant, top_n=0)


def test_sensitivity_report_summarises_changes():
    base = [row(1, 1), row(2, 2), row(3, 3)]
    variant = [row(1, 2), row(2, 1), row(3, 3)]
    report = sensitivity_report(base, variant, top_n=2)
    assert report["players_compared"] == 3
    assert report["mean_abs_rank_change"] == pytest.approx(round(2 / 3, 4))
    assert report["max_abs_rank_change"] == 1
    assert report["top_n_overlap_by_group"] == {"men_club_2015_16|ST": 1.0}


def test_empty_comparison_is_safe():
    report = sensitivity_report([], [], top_n=10)
    assert report["players_compared"] == 0
    assert report["mean_abs_rank_change"] == 0.0
    assert report["mean_top_n_overlap"] == 0.0
    assert report["mean_spearman"] is None
    assert report["spearman_by_group"] == {}


def test_spearman_is_group_local_and_handles_tiny_groups():
    base = [row(1, 1), row(2, 2), row(3, 3), row(4, 1, pool="women_club_2023_24")]
    reversed_rows = [row(1, 3), row(2, 2), row(3, 1), row(4, 1, pool="women_club_2023_24")]
    per_group = spearman_correlation(base, reversed_rows, per_group=True)
    assert per_group[("men_club_2015_16", "ST")] == pytest.approx(-1.0)
    assert per_group[("women_club_2023_24", "ST")] is None
    assert spearman_correlation(base, reversed_rows) == pytest.approx(-1.0)
    assert spearman_correlation([], []) is None
