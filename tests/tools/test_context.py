"""Loading and strict validation of the tool context."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from fixtures import MEN, RANKING_COLUMNS, SEASON_COLUMNS, write_csv

from scoutai.tools import ToolContext, ToolError, as_bool, as_float, as_int


def test_context_loads_frozen_configs(context: ToolContext) -> None:
    assert context.min_minutes == 900
    assert context.min_group_size_for_display == 10
    assert set(context.sources) == {"player_season", "ranking", "pools", "roles", "weights"}
    assert len(context.season_rows_for(MEN)) == 13
    assert len(context.ranking_rows_for(MEN, "ST")) == 10
    assert len(context.ranking_by_key()) == 15


def test_missing_source_reports_missing_source(tmp_path: Path, context: ToolContext) -> None:
    with pytest.raises(ToolError) as error:
        ToolContext.from_paths(season_csv=tmp_path / "nope.csv", ranking_csv=context.sources["ranking"])
    assert error.value.code == "missing_source"


def test_missing_column_reports_invalid_table(tmp_path: Path, context: ToolContext) -> None:
    bad = tmp_path / "player_season.csv"
    write_csv(bad, ["player_id", "pool"], [{"player_id": "1", "pool": MEN}])
    with pytest.raises(ToolError) as error:
        ToolContext.from_paths(season_csv=bad, ranking_csv=context.sources["ranking"])
    assert error.value.code == "invalid_table"


def test_duplicate_season_key_reports_invalid_table(tmp_path: Path, context: ToolContext) -> None:
    bad = tmp_path / "player_season.csv"
    row = dict(context.season_rows[0])
    write_csv(bad, SEASON_COLUMNS, [row, row])
    with pytest.raises(ToolError) as error:
        ToolContext.from_paths(season_csv=bad, ranking_csv=context.sources["ranking"])
    assert error.value.code == "invalid_table"
    assert "duplicate player_season" in error.value.message


def test_duplicate_ranking_key_reports_invalid_table(tmp_path: Path, context: ToolContext) -> None:
    bad = tmp_path / "ranking.csv"
    row = dict(context.ranking_rows[0])
    write_csv(bad, RANKING_COLUMNS, [row, row])
    with pytest.raises(ToolError) as error:
        ToolContext.from_paths(season_csv=context.sources["player_season"], ranking_csv=bad)
    assert error.value.code == "invalid_table"
    assert "duplicate ranking" in error.value.message


def test_ranking_by_key_rejects_duplicates(context: ToolContext) -> None:
    broken = replace(context, ranking_rows=[context.ranking_rows[0], context.ranking_rows[0]])
    with pytest.raises(ToolError) as error:
        broken.ranking_by_key()
    assert error.value.code == "invalid_table"


def test_invalid_near_minutes_band(context: ToolContext) -> None:
    with pytest.raises(ToolError) as error:
        ToolContext.from_paths(
            season_csv=context.sources["player_season"],
            ranking_csv=context.sources["ranking"],
            near_minutes_band=-1,
        )
    assert error.value.code == "invalid_argument"


@pytest.mark.parametrize("value", ["abc", "nan", "inf", True])
def test_as_float_rejects_bad_cells(value: object) -> None:
    with pytest.raises(ToolError) as error:
        as_float(value)
    assert error.value.code == "invalid_table"


def test_as_int_and_bool_parse_variants() -> None:
    assert as_int(None) is None
    assert as_int("") is None
    assert as_int("42") == 42
    assert as_bool("true") is True
    assert as_bool("False") is False
    assert as_bool(None) is None
    with pytest.raises(ToolError):
        as_int(True)
    with pytest.raises(ToolError):
        as_bool("maybe")


def test_tool_error_serialises() -> None:
    error = ToolError("invalid_pool", "bad pool", {"pool": "nope"})
    assert error.to_dict() == {
        "error": {"code": "invalid_pool", "message": "bad pool", "details": {"pool": "nope"}}
    }
