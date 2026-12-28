"""Monitoring: metrics, drift report and evaluation ledger."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scoutai.api import create_app
from scoutai.monitoring import RequestMetrics, build_eval_record, compare_with_snapshot
from scoutai.monitoring.eval import log_to_mlflow, write_eval_record
from scoutai.monitoring.metrics import percentile
from scoutai.tools import ToolContext

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RUNTIME_DIR = PROJECT_ROOT / "data" / "runtime"


def test_percentile_empty_and_values() -> None:
    assert percentile([], 95) is None
    assert percentile([10.0, 20.0, 30.0], 50) == 20.0
    assert percentile([10.0, 20.0, 30.0], 95) == 30.0


def test_request_metrics_counts_and_separates_llm() -> None:
    metrics = RequestMetrics(max_samples=3)
    for value in (10.0, 20.0, 30.0, 40.0):
        metrics.record("/rank", 200, value)
    metrics.record("/ask", 502, 5000.0, deterministic=False)
    metrics.record("/rank", 400, 5.0)
    snap = metrics.snapshot()
    assert snap["requests_total"] == 6
    assert snap["errors_total"] == 2
    assert snap["by_path"]["/rank"] == 5
    assert snap["deterministic_latency_ms"]["count"] == 3
    assert snap["deterministic_latency_ms"]["p95"] == 40.0
    assert snap["llm_latency_ms"]["p95"] == 5000.0
    assert snap["targets"]["deterministic_p95_ms"] == 300


def test_metrics_endpoint_tracks_requests(context: ToolContext) -> None:
    api = TestClient(create_app(context=context))
    assert api.get("/health").json()["status"] == "ok"
    assert api.post("/players", json={"pool": "unknown"}).status_code == 400
    result = api.get("/metrics").json()
    assert result["requests_total"] == 2
    assert result["errors_total"] == 1
    assert result["by_path"]["/health"] == 1
    assert result["by_status"]["400"] == 1
    assert api.get("/metrics").json()["by_path"]["/metrics"] == 1


def test_drift_report_no_drift_on_committed_snapshot(tmp_path: Path) -> None:
    live = tmp_path / "live"
    live.mkdir()
    for name in ("player_season.csv", "ranking.csv"):
        (live / name).write_bytes((RUNTIME_DIR / name).read_bytes())
    report = compare_with_snapshot(live, RUNTIME_DIR)
    assert report["status"] == "no_drift"
    assert report["source_commit"] == "4b73468fc5b0f1950f9f66fada70ad3a4f9327cb"
    assert report["changes"] == []
    assert report["top10_jaccard"]["men_club_2015_16/ST"] == 1.0


def test_drift_report_detects_change(tmp_path: Path) -> None:
    live = tmp_path / "live"
    live.mkdir()
    for name in ("player_season.csv", "ranking.csv"):
        (live / name).write_bytes((RUNTIME_DIR / name).read_bytes())
    (live / "ranking.csv").write_text((RUNTIME_DIR / "ranking.csv").read_text(encoding="utf-8") + "\n", encoding="utf-8")
    report = compare_with_snapshot(live, RUNTIME_DIR)
    assert report["status"] == "drift_detected"
    assert any("ranking.csv" in change for change in report["changes"])


def test_eval_record_is_honest_and_written(tmp_path: Path) -> None:
    record = build_eval_record()
    assert "no trained ML model" in record["ranking_model"]
    assert record["source_commit"].startswith("4b73468")
    assert record["runtime_snapshot"]["tables"]["ranking.csv"]["rows"] == 2194
    out = tmp_path / "eval.json"
    assert write_eval_record(out)["source_commit"] == record["source_commit"]
    assert json.loads(out.read_text(encoding="utf-8"))["claims"]


def test_log_to_mlflow_without_package_returns_false(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "mlflow", None)
    assert log_to_mlflow(build_eval_record()) is False


def test_log_to_mlflow_with_fake_package(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, object]] = []

    class FakeRun:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    fake = types.SimpleNamespace(
        set_tracking_uri=lambda uri: calls.append(("uri", uri)),
        start_run=lambda **kwargs: FakeRun(),
        set_tags=lambda tags: calls.append(("tags", tags)),
        log_param=lambda key, value: calls.append(("param", key)),
        log_metric=lambda key, value: calls.append(("metric", key)),
        log_dict=lambda record, name: calls.append(("dict", name)),
    )
    monkeypatch.setitem(sys.modules, "mlflow", fake)
    assert log_to_mlflow(build_eval_record(), tracking_uri="file:///tmp/mlruns") is True
    assert ("uri", "file:///tmp/mlruns") in calls
    assert ("dict", "evaluation.json") in calls
