"""Tests for the deterministic ranking engine."""

import pytest
import yaml

from scoutai.data.roles import load_roles
from scoutai.features.player_match import METRIC_COLUMNS
from scoutai.ranking.scoring import (
    RANKING_COLUMNS,
    RankingConfigError,
    load_ranking_config,
    percentile,
    rank_players,
    ranking_columns,
    write_ranking_csv,
)


@pytest.fixture(scope="module")
def config():
    return load_ranking_config(roles=load_roles())


def season_row(player_id, pool="men_club_2015_16", role="ST", minutes=1000, **per90):
    row = {
        "pool": pool,
        "primary_role": role,
        "player_id": player_id,
        "player_name": f"Player {player_id}",
        "team": f"Team {player_id}",
        "primary_position_id": 23,
        "secondary_roles": "",
        "matches": 12,
        "starts": 10,
        "minutes": minutes,
        "min_minutes_met": True,
        "dob": "1990-01-01",
        "age_at_season_start": 25,
        "age_confidence": "high",
        "age_verified": "False",
        "data_versions": "1.0.2",
    }
    for metric in METRIC_COLUMNS:
        row[f"per90_{metric}"] = 0.0
    row.update({f"per90_{name}": value for name, value in per90.items()})
    return row


def test_config_is_valid_and_age_is_not_a_metric(config):
    roles = load_roles()
    assert config.version == 1
    assert config.method == "weighted_percentile_mean"
    assert set(config.metrics_by_role) == set(roles.roles)
    for rules in config.metrics_by_role.values():
        assert rules
        assert all(rule.column.startswith("per90_") for rule in rules)
        assert all(rule.name in METRIC_COLUMNS for rule in rules)
        assert all(rule.weight == 1.0 for rule in rules)
        assert len({rule.name for rule in rules}) == len(rules)
    gk = {rule.name: rule.direction for rule in config.metrics_by_role["GK"]}
    cb = {rule.name: rule.direction for rule in config.metrics_by_role["CB"]}
    assert gk["gk_saves"] == "higher"
    assert gk["gk_goals_conceded"] == "lower"
    assert cb["aerial_losses"] == "lower"


def test_config_rejects_unknown_metric_role_and_age(tmp_path):
    path = tmp_path / "weights.yaml"
    base = {
        "version": 1,
        "method": "weighted_percentile_mean",
        "default_weight": 1.0,
        "min_group_size_for_display": 10,
        "lower_is_better": [],
        "metrics_by_role": {"ST": ["goals"]},
        "weight_overrides": {},
    }
    bad_cases = (
        {"metrics_by_role": {"ST": ["age_at_season_start"]}},
        {"metrics_by_role": {"NOPE": ["goals"]}},
        {"min_group_size_for_display": 0},
    )
    for bad in bad_cases:
        payload = dict(base)
        payload.update(bad)
        path.write_text(yaml.safe_dump(payload), encoding="utf-8")
        with pytest.raises(RankingConfigError):
            load_ranking_config(path, roles=load_roles())


def test_weight_overrides_apply_only_to_the_named_role_and_metric(config):
    variant = config.with_overrides({"ST": {"goals": 2.0}})
    assert {rule.weight for rule in variant.metrics_by_role["ST"] if rule.name == "goals"} == {2.0}
    assert {rule.weight for rule in variant.metrics_by_role["ST"] if rule.name == "xg"} == {1.0}
    assert all(rule.weight == 1.0 for rule in variant.metrics_by_role["GK"])


def test_invalid_overrides_are_rejected(config):
    with pytest.raises(RankingConfigError, match="not used by this role"):
        config.with_overrides({"ST": {"age_at_season_start": 2.0}})
    with pytest.raises(RankingConfigError, match="positive finite"):
        config.with_overrides({"ST": {"goals": "2.0"}})


def test_percentile_uses_half_credit_for_ties():
    values = [1.0, 2.0, 3.0, 4.0]
    assert percentile(values, 1.0) == pytest.approx(12.5)
    assert percentile(values, 3.0) == pytest.approx(62.5)
    assert percentile(values, 4.0) == pytest.approx(87.5)
    assert percentile([7.0], 7.0) == 50.0
    assert percentile([1.0, 1.0], 1.0) == 50.0


def test_percentile_rejects_empty_and_non_finite():
    with pytest.raises(RankingConfigError, match="without peers"):
        percentile([], 1.0)
    with pytest.raises(RankingConfigError, match="non-finite"):
        percentile([1.0, 2.0], float("nan"))


def test_ranking_is_ordered_and_scored_within_pool_and_role(config):
    rows = [
        season_row(1, goals=0.1),
        season_row(2, goals=0.9),
        season_row(3, goals=0.5),
    ]
    ranking = rank_players(rows, config, roles=load_roles())
    assert [row["player_id"] for row in ranking] == [2, 3, 1]
    assert [row["rank"] for row in ranking] == [1, 2, 3]
    assert ranking[0]["score"] > ranking[1]["score"] > ranking[2]["score"]
    assert ranking[0]["role"] == "ST"
    assert ranking[0]["pct_goals"] == pytest.approx(100 * 2.5 / 3)


def test_pools_and_roles_are_never_merged(config):
    rows = [
        season_row(1, pool="men_club_2015_16", role="ST", goals=0.9),
        season_row(2, pool="women_club_2023_24", role="ST", goals=0.1),
        season_row(3, pool="men_club_2015_16", role="GK", goals=99.0),
    ]
    ranking = {(row["pool"], row["role"], row["player_id"]): row for row in rank_players(rows, config, roles=load_roles())}
    assert ranking[("women_club_2023_24", "ST", 2)]["rank"] == 1
    assert ranking[("men_club_2015_16", "ST", 1)]["rank"] == 1
    assert ranking[("men_club_2015_16", "GK", 3)]["rank"] == 1


def test_lower_is_better_is_inverted(config):
    rows = [
        season_row(1, role="CB", aerial_losses=5.0),
        season_row(2, role="CB", aerial_losses=0.0),
    ]
    ranking = {row["player_id"]: row for row in rank_players(rows, config, roles=load_roles())}
    assert ranking[2]["pct_aerial_losses"] == 75.0
    assert ranking[1]["pct_aerial_losses"] == 25.0
    assert ranking[2]["rank"] == 1


def test_below_threshold_is_excluded(config):
    rows = [season_row(1, minutes=1200, goals=0.9), season_row(2, minutes=899, goals=0.9)]
    rows[1]["min_minutes_met"] = False
    assert [row["player_id"] for row in rank_players(rows, config, roles=load_roles())] == [1]
    rows[1]["minutes"] = 1200
    assert len(rank_players(rows, config, roles=load_roles(), min_minutes=900)) == 2


def test_age_is_context_only(config):
    young = season_row(1, goals=0.9)
    old = season_row(2, goals=0.9, dob="1970-01-01")
    old["age_at_season_start"] = 45
    old["age_confidence"] = "medium"
    ranking = rank_players([young, old], config, roles=load_roles())
    assert ranking[0]["score"] == ranking[1]["score"]
    assert {row["age_at_season_start"] for row in ranking} == {"25", "45"}


def test_equal_scores_are_broken_by_minutes_then_player_id(config):
    rows = [season_row(3, minutes=1000), season_row(2, minutes=1000), season_row(1, minutes=2000)]
    ranking = rank_players(rows, config, roles=load_roles())
    assert [row["player_id"] for row in ranking] == [1, 2, 3]


def test_unknown_role_or_missing_pool_raises(config):
    with pytest.raises(RankingConfigError, match="no ranking metric set"):
        rank_players([season_row(1, role="NOPE")], config, roles=load_roles())
    row = season_row(1)
    row["pool"] = ""
    with pytest.raises(RankingConfigError, match="no pool or primary_role"):
        rank_players([row], config, roles=load_roles())


def test_non_finite_metric_raises(config):
    row = season_row(1)
    row["per90_goals"] = float("inf")
    with pytest.raises(RankingConfigError, match="non-finite"):
        rank_players([row], config, roles=load_roles())


def test_ranking_csv_contains_percentiles_and_age_context(config, tmp_path):
    ranking = rank_players([season_row(1, goals=0.9)], config, roles=load_roles())
    path = tmp_path / "ranking.csv"
    assert write_ranking_csv(ranking, path, config) == 1
    import csv

    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == list(ranking_columns(config))
        written = next(reader)
    assert "pct_goals" in written
    assert written["contribution_goals"] != ""
    assert written["age_confidence"] == "high"
    assert RANKING_COLUMNS[0] == "pool"


def test_small_groups_are_ranked_but_flagged(config):
    rows = [season_row(player_id, role="CB", minutes=1000) for player_id in range(1, 4)]
    rows[0]["pool"] = "women_club_2023_24"
    ranking = rank_players(rows, config, roles=load_roles())
    small = next(row for row in ranking if row["pool"] == "women_club_2023_24")
    large = [row for row in ranking if row["pool"] == "men_club_2015_16"]
    assert small["group_size"] == 1
    assert small["sample_sufficient"] == "false"
    assert small["display_top_allowed"] == "false"
    assert small["rank"] == 1
    assert len(large) == 2
    assert all(row["display_top_allowed"] == "false" for row in large)

    sufficient = [season_row(player_id, minutes=1000) for player_id in range(10)]
    assert all(row["sample_sufficient"] == "true" for row in rank_players(sufficient, config, roles=load_roles()))


def test_contributions_add_up_to_the_score(config):
    row = rank_players([season_row(1, goals=0.9), season_row(2, goals=0.1)], config, roles=load_roles())[0]
    contribution = sum(float(row[f"contribution_{rule.name}"]) for rule in config.metrics_by_role["ST"])
    assert contribution == pytest.approx(float(row["score"]), abs=1e-3)
