"""Honest evaluation ledger for ranking v1 (no trained model)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scoutai.data.source import load_source

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def build_eval_record(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    """Collect the existing, verifiable evaluation numbers into one record."""
    processed = root / "data" / "processed"
    runtime = root / "data" / "runtime"
    source = load_source(root / "configs" / "source.yaml")
    snapshot = _load_json(runtime / "snapshot.json") or {}
    sensitivity = _load_json(processed / "ranking_sensitivity.json")
    age = _load_json(processed / "age_validation_summary.json")
    coverage = _load_json(processed / "age_coverage.json")

    return {
        "product": "scoutai",
        "ranking_model": "deterministic equal-weight within-group percentiles (no trained ML model)",
        "source_commit": source.commit,
        "source_snapshot_date": source.snapshot_date,
        "runtime_snapshot": {
            "source_commit": snapshot.get("source_commit"),
            "tables": snapshot.get("tables", {}),
        },
        "sensitivity": sensitivity,
        "age_validation": age,
        "age_coverage": coverage,
        "claims": [
            "Pools are never mixed; rankings are within (pool, primary_role).",
            "Age is filter/context only and never part of the score.",
            "Every number in an LLM-generated report must trace to deterministic tool output.",
        ],
    }


def write_eval_record(output: Path, root: Path = PROJECT_ROOT) -> dict[str, Any]:
    record = build_eval_record(root)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return record


def log_to_mlflow(record: dict[str, Any], tracking_uri: str | None = None) -> bool:
    """Optional MLflow logging of configs/evaluation; False if MLflow is absent.

    MLflow tracks configuration and evaluation runs, not a neural network.
    """
    try:
        import mlflow  # type: ignore[import-not-found]
    except ImportError:
        return False
    if tracking_uri:
        mlflow.set_tracking_uri(tracking_uri)
    with mlflow.start_run(run_name="ranking-v1-evaluation"):
        mlflow.set_tags({"source_commit": record["source_commit"], "ranking_model": record["ranking_model"]})
        for name, info in (record.get("runtime_snapshot") or {}).get("tables", {}).items():
            mlflow.log_param(f"runtime_{name}_sha256", info.get("sha256", ""))
            mlflow.log_metric(f"runtime_{name}_rows", float(info.get("rows", 0)))
        mlflow.log_dict(record, "evaluation.json")
    return True
