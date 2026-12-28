"""Print a deterministic drift report (pinned snapshot vs data/processed)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scoutai.monitoring import compare_with_snapshot

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, default=PROJECT_ROOT / "data" / "processed")
    parser.add_argument("--runtime", type=Path, default=PROJECT_ROOT / "data" / "runtime")
    parser.add_argument("--out", type=Path, help="write the report as JSON")
    args = parser.parse_args(argv)

    report = compare_with_snapshot(args.processed, args.runtime)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "no_drift" else 1


if __name__ == "__main__":
    raise SystemExit(main())
