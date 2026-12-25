"""CLI entrypoint over the deterministic tools."""

from __future__ import annotations

import importlib.util
import json

import pytest
from fixtures import MEN, ROOT

from scoutai.tools import ToolContext


@pytest.fixture
def run_tool_module(context: ToolContext, monkeypatch: pytest.MonkeyPatch):
    spec = importlib.util.spec_from_file_location("run_tool", ROOT / "scripts" / "run_tool.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(ToolContext, "from_paths", classmethod(lambda cls, **kwargs: context))
    return module


def test_cli_contracts(run_tool_module, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_tool_module.main(["contracts"]) == 0
    assert set(json.loads(capsys.readouterr().out)) == {
        "rank_role",
        "search_players",
        "compare_players",
        "get_player_profile",
    }


def test_cli_rank_role(run_tool_module, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_tool_module.main(["rank-role", "--pool", MEN, "--role", "ST", "--top-n", "2"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert [p["rank"] for p in result["players"]] == [1, 2]


def test_cli_error_exit_code(run_tool_module, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_tool_module.main(["get-player-profile", "--pool", MEN, "--player-id", "999"]) == 2
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "unknown_player"
