"""Runtime snapshot creation/verification and container-style env path loading."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scoutai.api import create_app
from scoutai.api import server as server_module
from scripts.sync_runtime import check_snapshot, make_snapshot

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RUNTIME_DIR = PROJECT_ROOT / "data" / "runtime"


def _fake_root(tmp_path: Path) -> Path:
    for folder in ("configs", "configs/ranking", "data/processed"):
        (tmp_path / folder).mkdir(parents=True, exist_ok=True)
    for name in ("source.yaml", "pools.yaml", "roles.yaml"):
        shutil.copyfile(PROJECT_ROOT / "configs" / name, tmp_path / "configs" / name)
    shutil.copyfile(PROJECT_ROOT / "configs/ranking/weights.yaml", tmp_path / "configs/ranking/weights.yaml")
    # Use the committed runtime snapshot so tests pass on a clean checkout too.
    for name in ("player_season.csv", "ranking.csv"):
        shutil.copyfile(RUNTIME_DIR / name, tmp_path / "data" / "processed" / name)
    return tmp_path


def test_make_and_check_snapshot(tmp_path: Path) -> None:
    root = _fake_root(tmp_path)
    snapshot = make_snapshot(root)
    assert check_snapshot(root) == []
    assert snapshot["tables"]["ranking.csv"]["rows"] == 2194
    assert (root / "data" / "runtime" / "snapshot.json").is_file()


def test_check_snapshot_detects_tampered_table(tmp_path: Path) -> None:
    root = _fake_root(tmp_path)
    make_snapshot(root)
    path = root / "data" / "runtime" / "ranking.csv"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    problems = check_snapshot(root)
    assert any("ranking.csv changed" in problem for problem in problems)


def test_check_snapshot_detects_changed_source_commit(tmp_path: Path) -> None:
    root = _fake_root(tmp_path)
    make_snapshot(root)
    meta = root / "data" / "runtime" / "snapshot.json"
    data = json.loads(meta.read_text(encoding="utf-8"))
    data["source_commit"] = "0" * 40
    meta.write_text(json.dumps(data), encoding="utf-8")
    assert any("source_commit" in problem for problem in check_snapshot(root))


def test_check_snapshot_detects_missing_snapshot(tmp_path: Path) -> None:
    assert check_snapshot(tmp_path)


def test_api_loads_pinned_runtime_via_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCOUTAI_SEASON_CSV", str(RUNTIME_DIR / "player_season.csv"))
    monkeypatch.setenv("SCOUTAI_RANKING_CSV", str(RUNTIME_DIR / "ranking.csv"))
    api = TestClient(create_app())
    meta = api.get("/metadata").json()
    assert Path(meta["sources"]["ranking"]) == RUNTIME_DIR / "ranking.csv"
    assert api.post("/rank", json={"pool": "men_club_2015_16", "role": "ST", "top_n": 1}).status_code == 200


def test_context_paths_fallback_when_processed_absent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCOUTAI_SEASON_CSV", raising=False)
    monkeypatch.delenv("SCOUTAI_RANKING_CSV", raising=False)
    monkeypatch.setattr(server_module, "PROJECT_ROOT", tmp_path)
    paths = server_module._context_paths()
    assert paths["ranking_csv"] == tmp_path / "data" / "runtime" / "ranking.csv"
