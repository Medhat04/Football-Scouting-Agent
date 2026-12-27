"""Deterministic cited report verification."""

from __future__ import annotations

from scoutai.api import build_cited_report
from scoutai.tools import ToolContext


def test_cited_report_quotes_tool_values_only(context: ToolContext) -> None:
    result = build_cited_report(context, "men_club_2015_16", "ST", top_n=3)
    assert result["status"] == "ok"
    assert result["verification"]["ok"] is True
    assert result["verification"]["untraceable"] == []
    assert result["verification"]["checked"] > 0
    assert "Rank 1: Striker 01 (Arsenal) - score 96.0, minutes 1000.0." in result["narrative"]
    assert "at least 900 minutes" in result["narrative"]
    assert all(citation["source"] for citation in result["citations"])


def test_cited_report_refuses_small_group(context: ToolContext) -> None:
    import pytest

    from scoutai.tools import ToolError

    with pytest.raises(ToolError) as error:
        build_cited_report(context, "men_club_2015_16", "CB", top_n=3)
    assert error.value.code == "display_not_allowed"
