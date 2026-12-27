"""Write the evaluation ledger; log to MLflow only when installed and asked."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scoutai.monitoring.eval import build_eval_record, log_to_mlflow, write_eval_record

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=PROJECT_ROOT / "data" / "evaluations" / "latest.json")
    parser.add_argument("--mlflow", action="store_true", help="also log to MLflow if installed")
    args = parser.parse_args(argv)

    write_eval_record(args.out)
    logged = log_to_mlflow(build_eval_record(), tracking_uri=None) if args.mlflow else False
    print(json.dumps({"written": str(args.out), "mlflow_logged": logged}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
