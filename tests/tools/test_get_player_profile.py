"""get_player_profile: context, ranking attachment, unknown-age honesty."""

from __future__ import annotations

import json

import pytest
from fixtures import MEN, WOMEN

from scoutai.tools import ToolContext, ToolError, get_player_profile


def test_profile_of_ranked_player(context: ToolContext) -> None:
    result = get_player_profile(context, MEN, 1)
    assert result["tool"] == "get_player_profile"
    assert result["player_name"] == "Striker 01"
    assert result["min_minutes_met"] is True
    assert result["minutes_to_threshold"] == 0.0
    assert result["primary_role"] == "ST"
    assert result["position_seconds"] == {"23": 60000}
    assert result["age"]["age_at_season_start"] == 21
    assert result["per90"]["per90_goals"] == 0.3
    assert result["ranking"]["rank"] == 1
    assert result["ranking"]["score"] == 96.0
    assert result["ranking"]["pct_goals"] == 95.0
    assert result["warnings"] == []
    assert json.dumps(result)


def test_profile_of_unranked_near_threshold_player(context: ToolContext) -> None:
    result = get_player_profile(context, MEN, 13)
    assert result["min_minutes_met"] is False
    assert result["minutes_to_threshold"] == 150.0
    assert result["near_minutes_threshold"] is True
    assert result["ranking"] is None
    assert any("no rank or score" in warning for warning in result["warnings"])


def test_profile_of_unknown_age_player(context: ToolContext) -> None:
    result = get_player_profile(context, MEN, 10)
    assert result["age"]["age_unknown"] is True
    assert result["age"]["age_at_season_start"] is None
    assert result["age"]["age_confidence"] == "unknown"
    assert any("do not infer it" in warning for warning in result["warnings"])
    assert result["ranking"]["score"] == 60.0


def test_profile_warns_when_group_is_small(context: ToolContext) -> None:
    result = get_player_profile(context, MEN, 11)
    assert result["ranking"]["display_top_allowed"] is False
    assert any("top-N lists are suppressed" in warning for warning in result["warnings"])


def test_profile_never_crosses_pools(context: ToolContext) -> None:
    assert get_player_profile(context, WOMEN, 21)["pool"] == WOMEN
    with pytest.raises(ToolError) as error:
        get_player_profile(context, MEN, 21)
    assert error.value.code == "unknown_player"


@pytest.mark.parametrize("player_id", ["1", True, None])
def test_profile_rejects_invalid_id(context: ToolContext, player_id: object) -> None:
    with pytest.raises(ToolError) as error:
        get_player_profile(context, MEN, player_id)  # type: ignore[arg-type]
    assert error.value.code == "invalid_argument"


def test_profile_rejects_invalid_pool(context: ToolContext) -> None:
    with pytest.raises(ToolError) as error:
        get_player_profile(context, "", 1)
    assert error.value.code == "invalid_argument"


def test_profile_rejects_bad_position_seconds_json(context: ToolContext) -> None:
    context.season_rows[0]["position_seconds"] = "{broken"
    with pytest.raises(ToolError) as error:
        get_player_profile(context, MEN, 1)
    assert error.value.code == "invalid_table"
