"""rank_role: ordering, display gate, and pool/role isolation."""

from __future__ import annotations

import json

import pytest
from fixtures import MEN, WOMEN

from scoutai.tools import TOOL_CONTRACTS, ToolContext, ToolError, rank_role


def test_rank_role_returns_table_values_in_rank_order(context: ToolContext) -> None:
    result = rank_role(context, MEN, "ST", top_n=3)
    assert result["tool"] == "rank_role"
    assert result["pool"] == MEN
    assert result["role"] == "ST"
    assert result["group_size"] == 10
    assert result["display_top_allowed"] is True
    assert result["top_n"] == 3
    assert [p["rank"] for p in result["players"]] == [1, 2, 3]
    assert result["players"][0]["score"] == 96.0
    assert result["players"][0]["pct_goals"] == 95.0
    assert result["players"][0]["contribution_goals"] == 47.5
    assert all(p["age"]["age_at_season_start"] is not None for p in result["players"])
    assert json.dumps(result)  # everything is JSON-serialisable


def test_rank_role_default_top_n_is_ten(context: ToolContext) -> None:
    result = rank_role(context, MEN, "ST")
    assert result["top_n"] == 10
    assert len(result["players"]) == 10


def test_rank_role_age_unknown_stays_unknown(context: ToolContext) -> None:
    result = rank_role(context, MEN, "ST", top_n=10)
    last = result["players"][-1]
    assert last["player_id"] == 10
    assert last["age"]["age_unknown"] is True
    assert last["age"]["age_at_season_start"] is None
    assert last["age"]["dob"] is None
    assert last["score"] == 60.0  # age never enters the score


def test_rank_role_suppresses_small_group(context: ToolContext) -> None:
    with pytest.raises(ToolError) as error:
        rank_role(context, MEN, "CB")
    assert error.value.code == "display_not_allowed"
    assert error.value.details["group_size"] == 2

    with pytest.raises(ToolError) as other:
        rank_role(context, WOMEN, "ST")
    assert other.value.code == "display_not_allowed"


@pytest.mark.parametrize("pool,role", [("unknown_pool", "ST"), (MEN, "INVALID")])
def test_rank_role_rejects_unknown_scope(context: ToolContext, pool: str, role: str) -> None:
    with pytest.raises(ToolError) as error:
        rank_role(context, pool, role)
    assert error.value.code in {"invalid_pool", "invalid_role"}


@pytest.mark.parametrize("top_n", [0, 51, True, "5"])
def test_rank_role_rejects_bad_top_n(context: ToolContext, top_n: object) -> None:
    with pytest.raises(ToolError) as error:
        rank_role(context, MEN, "ST", top_n=top_n)  # type: ignore[arg-type]
    assert error.value.code == "invalid_argument"


def test_rank_role_rejects_empty_group(context: ToolContext) -> None:
    with pytest.raises(ToolError) as error:
        rank_role(context, MEN, "GK")
    assert error.value.code == "not_ranked"


def test_contracts_declare_all_four_tools() -> None:
    assert set(TOOL_CONTRACTS) == {"rank_role", "search_players", "compare_players", "get_player_profile"}
    for contract in TOOL_CONTRACTS.values():
        assert contract["required"]
        assert contract["refuses"]
