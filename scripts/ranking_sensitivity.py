"""Compare the baseline ranking with weight-perturbed variants.

Usage:
    python scripts/ranking_sensitivity.py --all-weights
    python scripts/ranking_sensitivity.py --overrides '{"ST":{"goals":2.0}}'
    python scripts/ranking_sensitivity.py --overrides '{"GK":{"gk_saves":0.5}}' --top 5

``--all-weights`` runs the plan's default check: every configured metric weight
is multiplied by 0.8 and by 1.2, one metric at a time. A custom override runs a
single variant. Neither mode rewrites the config or any player metric.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from scoutai.data.roles import RoleConfigError, load_roles
from scoutai.ranking.scoring import (
    RankingConfigError,
    load_ranking_config,
    rank_players,
    write_ranking_csv,
)
from scoutai.ranking.sensitivity import sensitivity_report

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SEASON = ROOT / "data" / "processed" / "player_season.csv"
DEFAULT_OUT = ROOT / "data" / "processed" / "ranking_sensitivity.json"
DEFAULT_OVERRIDES = '{"ST":{"goals":2.0}}'
PERTURBATIONS = (0.8, 1.2)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--player-season", type=Path, default=DEFAULT_SEASON)
    parser.add_argument("--overrides", help=f'JSON object, e.g. {DEFAULT_OVERRIDES}')
    parser.add_argument("--all-weights", action="store_true", help="run 0.8x and 1.2x for every configured weight")
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--variant-out", type=Path, help="variant CSV, only with --overrides")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    if not args.player_season.is_file():
        print(f"ERROR: {args.player_season} not found; run `make player-season` first", file=sys.stderr)
        return 1
    if args.top <= 0:
        print("ERROR: --top must be positive", file=sys.stderr)
        return 1
    if args.all_weights and args.overrides is not None:
        print("ERROR: use either --all-weights or --overrides, not both", file=sys.stderr)
        return 1
    if args.all_weights and args.variant_out is not None:
        print("ERROR: --variant-out is only valid with --overrides", file=sys.stderr)
        return 1

    try:
        overrides_list = _parse_overrides(args)
    except (ValueError, TypeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    try:
        roles = load_roles()
        baseline_config = load_ranking_config(roles=roles)
    except (RoleConfigError, RankingConfigError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    with args.player_season.open(encoding="utf-8", newline="") as handle:
        player_rows = list(csv.DictReader(handle))

    baseline = rank_players(player_rows, baseline_config, roles=roles)
    runs: list[dict] = []
    try:
        for overrides in overrides_list:
            variant_config = baseline_config.with_overrides(overrides)
            variant = rank_players(player_rows, variant_config, roles=roles)
            report = sensitivity_report(baseline, variant, top_n=args.top)
            report["overrides"] = overrides
            runs.append(report)
            if args.variant_out is not None:
                write_ranking_csv(variant, args.variant_out, variant_config)
    except RankingConfigError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    if args.all_weights:
        spearmans = [run["mean_spearman"] for run in runs if run["mean_spearman"] is not None]
        payload = {
            "baseline": "configs/ranking/weights.yaml (equal weights at v1)",
            "top_n": args.top,
            "perturbations": list(PERTURBATIONS),
            "runs": runs,
            "summary": {
                "runs": len(runs),
                "mean_spearman": round(sum(spearmans) / len(spearmans), 4) if spearmans else None,
                "min_spearman": round(min(spearmans), 4) if spearmans else None,
                "mean_top_n_overlap": (
                    round(sum(run["mean_top_n_overlap"] for run in runs) / len(runs), 4) if runs else 0.0
                ),
                "max_mean_abs_rank_change": max((run["mean_abs_rank_change"] for run in runs), default=0.0),
            },
        }
    else:
        payload = runs[0]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    print(f"sensitivity -> {args.out}")
    if args.all_weights:
        summary = payload["summary"]
        print(f"  runs                  {summary['runs']}")
        print(f"  mean Spearman         {summary['mean_spearman']}")
        print(f"  min  Spearman         {summary['min_spearman']}")
        print(f"  mean top-{args.top} overlap   {summary['mean_top_n_overlap']}")
        print(f"  max mean |rank Δ|     {summary['max_mean_abs_rank_change']}")
    else:
        report = runs[0]
        print(f"  overrides             {json.dumps(report['overrides'], sort_keys=True)}")
        print(f"  players compared      {report['players_compared']}")
        print(f"  mean |rank change|    {report['mean_abs_rank_change']}")
        print(f"  max  |rank change|    {report['max_abs_rank_change']}")
        print(f"  mean Spearman         {report['mean_spearman']}")
        print(f"  mean top-{args.top} overlap   {report['mean_top_n_overlap']}")
    return 0


def _parse_overrides(args: argparse.Namespace) -> list[dict]:
    if args.all_weights:
        roles = load_ranking_config(roles=load_roles())
        return [
            {role: {rule.name: factor}}
            for role, rules in sorted(roles.metrics_by_role.items())
            for rule in rules
            for factor in PERTURBATIONS
        ]

    raw = args.overrides if args.overrides is not None else DEFAULT_OVERRIDES
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError(f"--overrides is not valid JSON: {error}") from None
    if not isinstance(parsed, dict):
        raise TypeError("--overrides must be a JSON object")
    return [parsed]


if __name__ == "__main__":
    raise SystemExit(main())
