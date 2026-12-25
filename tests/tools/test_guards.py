"""Direct tests of the guardrails that tools must never bypass."""

from __future__ import annotations

import pytest
from fixtures import MEN, WOMEN

from scoutai.tools import (
    ToolContext,
    ToolError,
    age_context,
    minutes_threshold_context,
    require_display_allowed,
    require_pool,
    require_ranked,
    require_role,
    require_same_pool,
    require_same_role,
)


def test_require_pool_and_role(context: ToolContext) -> None:
    assert require_pool(context, f" {MEN} ") == MEN
    assert require_role(context, "ST") == "ST"
    with pytest.raises(ToolError) as error:
        require_pool(context, None)
    assert error.value.code == "invalid_argument"


def test_require_same_pool_rejects_mixed_rows() -> None:
    rows = [{"pool": MEN}, {"pool": WOMEN}]
    with pytest.raises(ToolError) as error:
        require_same_pool(rows, MEN)
    assert error.value.code == "cross_pool_comparison"


def test_require_same_role_rejects_mixed_and_empty() -> None:
    with pytest.raises(ToolError) as error:
        require_same_role([{"primary_role": "ST"}, {"primary_role": "CB"}])
    assert error.value.code == "cross_role_comparison"
    with pytest.raises(ToolError):
        require_same_role([{"primary_role": ""}])


def test_require_ranked_allows_unknown_flag_or_true() -> None:
    require_ranked([{"player_id": "1", "min_minutes_met": "True"}], 900)
    require_ranked([{"player_id": "1", "min_minutes_met": ""}], 900)


def test_require_display_allowed_empty_group_is_noop() -> None:
    require_display_allowed([], 10)


def test_minutes_threshold_and_age_context(context: ToolContext) -> None:
    row = context.season_rows[12]  # 750 minutes, age 19
    threshold = minutes_threshold_context(context, row)
    assert threshold == {
        "min_minutes_met": False,
        "minutes_to_threshold": 150.0,
        "near_minutes_threshold": True,
    }
    assert age_context(context.season_rows[9])["age_unknown"] is True
