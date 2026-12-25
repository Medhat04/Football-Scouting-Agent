"""search_players: pool isolation, eligibility warnings, age context."""

from __future__ import annotations

import json

import pytest
from fixtures import MEN

from scoutai.tools import ToolContext, ToolError, search_players


def test_search_by_name_is_case_insensitive(context: ToolContext) -> None:
    result = search_players(context, MEN, name="striker 03")
    assert result["total_matches"] == 1
    assert result["players"][0]["player_id"] == 3
    assert result["players"][0]["ranking"]["rank"] == 3
    assert result["warnings"] == []
    assert json.dumps(result)


def test_search_by_team(context: ToolContext) -> None:
    result = search_players(context, MEN, team="chelsea", limit=50)
    assert result["total_matches"] == 6  # 5 eligible + 1 cameo
    assert all("Chelsea" in row["team"] for row in result["players"])
    assert any(row["player_id"] == 13 and row["ranking"] is None for row in result["players"])


def test_search_by_secondary_role(context: ToolContext) -> None:
    context.season_rows[0]["secondary_roles"] = "CB | W"
    result = search_players(context, MEN, role="CB", limit=50)
    ids = {row["player_id"] for row in result["players"]}
    assert {1, 11, 12}.issubset(ids)


def test_search_surfaces_below_threshold_with_warnings(context: ToolContext) -> None:
    result = search_players(context, MEN, name="Cameo")
    player = result["players"][0]
    assert player["min_minutes_met"] is False
    assert player["near_minutes_threshold"] is True
    assert player["minutes_to_threshold"] == 150.0
    assert player["ranking"] is None
    assert any("not ranked" in warning for warning in result["warnings"])
    assert any("200 minutes" in warning for warning in result["warnings"])


def test_search_age_filter_excludes_unknown_ages(context: ToolContext) -> None:
    result = search_players(context, MEN, age_min=25, limit=50)
    assert all(row["age"]["age_at_season_start"] >= 25 for row in result["players"])
    assert any("unknown age were excluded" in warning for warning in result["warnings"])
    assert all(not row["age"]["age_unknown"] for row in result["players"])


def test_search_warns_on_unknown_age_without_age_filter(context: ToolContext) -> None:
    result = search_players(context, MEN, name="Striker 10")
    assert result["players"][0]["age"]["age_unknown"] is True
    assert any("do not infer it" in warning for warning in result["warnings"])


@pytest.mark.parametrize(
    "kwargs",
    [
        {"age_min": 30, "age_max": 20},
        {"age_min": -1},
        {"age_max": 101},
        {"limit": 0},
        {"limit": 101},
        {"limit": True},
        {"role": "NOPE"},
        {"pool": "other"},
    ],
)
def test_search_rejects_invalid_arguments(context: ToolContext, kwargs: dict) -> None:
    with pytest.raises(ToolError) as error:
        search_players(context, kwargs.pop("pool", MEN), **kwargs)
    assert error.value.code in {"invalid_argument", "invalid_role", "invalid_pool"}


def test_search_limit_caps_output(context: ToolContext) -> None:
    result = search_players(context, MEN, limit=2)
    assert result["total_matches"] == 13
    assert result["returned"] == 2
