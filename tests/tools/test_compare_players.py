"""compare_players: same-pool same-role guardrails and table-only deltas."""

from __future__ import annotations

import json

import pytest
from fixtures import MEN, WOMEN

from scoutai.tools import ToolContext, ToolError, compare_players


def test_compare_two_eligible_players(context: ToolContext) -> None:
    result = compare_players(context, MEN, [1, 2])
    assert result["tool"] == "compare_players"
    assert result["role"] == "ST"
    assert result["group_size"] == 10
    assert result["display_top_allowed"] is True
    assert [p["player_id"] for p in result["players"]] == [1, 2]
    assert result["deltas"]["rank"] == -1.0
    assert result["deltas"]["score"] == 4.0
    assert result["deltas"]["minutes"] == -100.0
    assert result["deltas"]["per90_goals"] == -0.1
    assert result["deltas_basis"].startswith("first_minus_second")
    assert result["players"][0]["per90"]["per90_xg"] == 0.15
    assert json.dumps(result)


def test_compare_three_players_omits_deltas(context: ToolContext) -> None:
    result = compare_players(context, MEN, [1, 2, 3])
    assert len(result["players"]) == 3
    assert "deltas" not in result


def test_compare_small_group_warns(context: ToolContext) -> None:
    result = compare_players(context, MEN, [11, 12])
    assert result["display_top_allowed"] is False
    assert any("top-N lists are suppressed" in warning for warning in result["warnings"])


def test_compare_rejects_cross_pool(context: ToolContext) -> None:
    with pytest.raises(ToolError) as error:
        compare_players(context, MEN, [1, 21])
    assert error.value.code == "cross_pool_comparison"


def test_compare_rejects_cross_role(context: ToolContext) -> None:
    with pytest.raises(ToolError) as error:
        compare_players(context, MEN, [1, 11])
    assert error.value.code == "cross_role_comparison"


def test_compare_rejects_role_mismatch(context: ToolContext) -> None:
    with pytest.raises(ToolError) as error:
        compare_players(context, MEN, [1, 2], role="CB")
    assert error.value.code == "cross_role_comparison"


def test_compare_rejects_unranked_player(context: ToolContext) -> None:
    with pytest.raises(ToolError) as error:
        compare_players(context, MEN, [1, 13])
    assert error.value.code == "not_ranked"
    assert error.value.details["min_minutes"] == 900


def test_compare_rejects_unknown_player(context: ToolContext) -> None:
    with pytest.raises(ToolError) as error:
        compare_players(context, MEN, [1, 999])
    assert error.value.code == "unknown_player"


@pytest.mark.parametrize(
    "player_ids",
    [[1], [1, 1], [1, 2, 3, 4, 5, 6], ["1", 2], [True, 2], 12],
)
def test_compare_rejects_bad_ids(context: ToolContext, player_ids: object) -> None:
    with pytest.raises(ToolError) as error:
        compare_players(context, MEN, player_ids)  # type: ignore[arg-type]
    assert error.value.code == "invalid_argument"


def test_compare_stays_within_women_pool(context: ToolContext) -> None:
    result = compare_players(context, WOMEN, [21, 22])
    assert result["pool"] == WOMEN
    assert result["role"] == "ST"
    assert result["display_top_allowed"] is False
