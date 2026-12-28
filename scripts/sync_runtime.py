"""Create or verify the small pinned runtime snapshot used by Docker and CI.

The raw StatsBomb snapshot (6.80 GiB) is never committed. The two derived
tables the API actually reads are small (~2.5 MB), so ``data/runtime/`` holds
a pinned copy plus SHA256 hashes and the upstream commit they came from.
Run ``make runtime`` after ``make data``; CI and Docker use ``--check``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from typing import Any

from scoutai.data.source import load_source
from scoutai.tools.context import ToolContext

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RUNTIME_DIR = PROJECT_ROOT / "data" / "runtime"
SNAPSHOT_NAME = "snapshot.json"
TABLES = ("player_season.csv", "ranking.csv")


def normalized_bytes(path: Path) -> bytes:
    """Read bytes with LF endings so hashes match across Windows and Linux."""
    return path.read_bytes().replace(b"\r\n", b"\n")


def row_count(data: bytes) -> int:
    return sum(1 for _ in csv.DictReader(io.StringIO(data.decode("utf-8"), newline="")))


def describe(path: Path) -> dict[str, Any]:
    data = normalized_bytes(path)
    return {"sha256": hashlib.sha256(data).hexdigest(), "rows": row_count(data), "bytes": len(data)}


def make_snapshot(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    processed = root / "data" / "processed"
    runtime = root / "data" / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    source = load_source(root / "configs" / "source.yaml")
    files: dict[str, Any] = {}
    for name in TABLES:
        data = normalized_bytes(processed / name)
        (runtime / name).write_bytes(data)
        files[name] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "rows": row_count(data),
            "bytes": len(data),
        }
    snapshot = {
        "version": 1,
        "source_commit": source.commit,
        "source_snapshot_date": source.snapshot_date,
        "tables": files,
    }
    (runtime / SNAPSHOT_NAME).write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    return snapshot


def check_snapshot(root: Path = PROJECT_ROOT) -> list[str]:
    """Return a list of problems; empty means the runtime snapshot is valid."""
    problems: list[str] = []
    runtime = root / "data" / "runtime"
    snapshot_path = runtime / SNAPSHOT_NAME
    if not snapshot_path.is_file():
        return [f"missing runtime snapshot: {snapshot_path}"]
    try:
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    except ValueError as error:
        return [f"invalid snapshot.json: {error}"]

    source = load_source(root / "configs" / "source.yaml")
    if snapshot.get("source_commit") != source.commit:
        problems.append("runtime snapshot source_commit does not match configs/source.yaml")

    declared = snapshot.get("tables") or {}
    for name in TABLES:
        path = runtime / name
        if not path.is_file():
            problems.append(f"missing runtime table: {name}")
            continue
        expected = declared.get(name)
        if not isinstance(expected, dict):
            problems.append(f"snapshot.json has no description for {name}")
            continue
        actual = describe(path)
        if actual != expected:
            problems.append(f"runtime table {name} changed (sha256/rows/bytes do not match snapshot.json)")

    if problems:
        return problems

    try:
        ctx = ToolContext.from_paths(
            season_csv=runtime / TABLES[0],
            ranking_csv=runtime / TABLES[1],
            pools_yaml=root / "configs" / "pools.yaml",
            roles_yaml=root / "configs" / "roles.yaml",
            weights_yaml=root / "configs" / "ranking" / "weights.yaml",
        )
    except Exception as error:  # noqa: BLE001 - report any load failure as a snapshot problem
        return [f"runtime tables failed ToolContext validation: {error}"]

    for name in TABLES:
        if len(ctx.season_rows if name == TABLES[0] else ctx.ranking_rows) != declared[name]["rows"]:
            problems.append(f"row count mismatch for {name}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the committed runtime snapshot")
    parser.add_argument("--root", type=Path, default=PROJECT_ROOT, help="project root (for tests)")
    args = parser.parse_args(argv)

    if args.check:
        problems = check_snapshot(args.root)
        if problems:
            for problem in problems:
                print(f"FAIL: {problem}", file=sys.stderr)
            return 1
        snapshot = json.loads((args.root / "data" / "runtime" / SNAPSHOT_NAME).read_text(encoding="utf-8"))
        for name, info in snapshot["tables"].items():
            print(f"  {name:20s} rows={info['rows']:6d} sha256={info['sha256'][:16]}...")
        print(f"  source {snapshot['source_commit'][:12]} -> runtime snapshot OK")
        return 0

    snapshot = make_snapshot(args.root)
    print(f"Wrote data/runtime/ from {snapshot['source_commit'][:12]}")
    for name, info in snapshot["tables"].items():
        print(f"  {name:20s} rows={info['rows']:6d} sha256={info['sha256'][:16]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
