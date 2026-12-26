"""CLI entrypoint for the agent."""

from __future__ import annotations

import importlib.util
import json

import pytest
from fixtures import MEN, ROOT

from scoutai.agent import AgentConfig
from scoutai.tools import ToolContext


@pytest.fixture
def run_agent_module(context: ToolContext, monkeypatch: pytest.MonkeyPatch):
    spec = importlib.util.spec_from_file_location("run_agent", ROOT / "scripts" / "run_agent.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(ToolContext, "from_paths", classmethod(lambda cls, **kwargs: context))
    monkeypatch.setattr(module, "load_agent_config", lambda: AgentConfig(api_key="", model="fake-model"))
    return module


def test_cli_offline(run_agent_module, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_agent_module.main(["--offline", "مين أحسن مهاجم في الرجالة؟"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "ok"
    assert result["tool"] == "rank_role"
    assert result["pool"] == MEN
    assert result["report"] is None


def test_cli_unsupported_filter_returns_exit_1(run_agent_module, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_agent_module.main(["--offline", "قيمة سوقية 2026"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "unsupported_filter"


def test_cli_missing_key_returns_exit_2(run_agent_module, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_agent_module.main(["مين أحسن مهاجم في الرجالة؟"]) == 2
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "agent_config"
