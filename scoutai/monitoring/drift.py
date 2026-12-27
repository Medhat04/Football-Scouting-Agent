"""Deterministic drift report: pinned runtime snapshot vs current tables."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RUNTIME_DIR = PROJECT_ROOT / "data" / "runtime"
TABLES = ("player_season.csv", "ranking.csv")


def _digest_and_rows(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = sum(1 for _ in csv.DictReader(handle))
    return digest.hexdigest(), rows


def _top10_by_group(rows: list[dict[str, str]]) -> dict[tuple[str, str], list[str]]:
    groups: dict[tuple[str, str], list[tuple[float, int, str]]] = {}
    for row in rows:
        key = (row.get("pool", ""), row.get("role", ""))
        try:
            score = float(row.get("score", ""))
            player_id = int(row.get("player_id", ""))
        except ValueError:
            continue
        groups.setdefault(key, []).append((score, player_id, row.get("player_name", "")))
    top: dict[tuple[str, str], list[str]] = {}
    for key, entries in groups.items():
        entries.sort(key=lambda item: (-item[0], item[1]))
        top[key] = [name for _, _, name in entries[:10]]
    return top


def compare_with_snapshot(
    live_dir: Path = PROJECT_ROOT / "data" / "processed",
    runtime_dir: Path = RUNTIME_DIR,
) -> dict[str, Any]:
    """Compare live derived tables against the committed pinned snapshot."""
    snapshot_path = runtime_dir / "snapshot.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8")) if snapshot_path.is_file() else {}
    tables: dict[str, Any] = {}
    changed: list[str] = []

    for name in TABLES:
        live = live_dir / name
        reference = runtime_dir / name
        if not live.is_file() or not reference.is_file():
            changed.append(f"{name}: missing file")
            continue
        live_hash, live_rows = _digest_and_rows(live)
        ref_hash, ref_rows = _digest_and_rows(reference)
        same = live_hash == ref_hash
        if not same:
            changed.append(f"{name}: hash differs (live rows={live_rows}, reference rows={ref_rows})")
        expected = (snapshot.get("tables") or {}).get(name, {})
        reference_matches_manifest = bool(expected) and expected.get("sha256") == ref_hash
        if not reference_matches_manifest:
            changed.append(f"{name}: reference hash does not match snapshot.json")
        tables[name] = {
            "live_sha256": live_hash,
            "reference_sha256": ref_hash,
            "live_rows": live_rows,
            "reference_rows": ref_rows,
            "identical": same,
            "reference_matches_snapshot": reference_matches_manifest,
        }

    top10_overlap: dict[str, float] = {}
    if not changed and "ranking.csv" in tables:
        with (live_dir / "ranking.csv").open("r", encoding="utf-8", newline="") as handle:
            live_top = _top10_by_group(list(csv.DictReader(handle)))
        with (runtime_dir / "ranking.csv").open("r", encoding="utf-8", newline="") as handle:
            ref_top = _top10_by_group(list(csv.DictReader(handle)))
        for key in sorted(live_top):
            a = set(live_top.get(key, []))
            b = set(ref_top.get(key, []))
            union = a | b
            top10_overlap[f"{key[0]}/{key[1]}"] = round(len(a & b) / len(union), 4) if union else 1.0

    return {
        "status": "drift_detected" if changed else "no_drift",
        "source_commit": snapshot.get("source_commit"),
        "tables": tables,
        "changes": changed,
        "top10_jaccard": top10_overlap,
    }
