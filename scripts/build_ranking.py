"""Build ``data/processed/ranking.csv`` from the player-season table.

Usage:
    python scripts/build_ranking.py
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

from scoutai.data.roles import RoleConfigError, load_roles
from scoutai.ranking.scoring import (
    RankingConfigError,
    load_ranking_config,
    rank_players,
    write_ranking_csv,
)

DEFAULT_SEASON = Path(__file__).resolve().parents[1] / "data" / "processed" / "player_season.csv"
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "data" / "processed" / "ranking.csv"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--player-season", type=Path, default=DEFAULT_SEASON)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    if not args.player_season.is_file():
        print(f"ERROR: {args.player_season} not found; run `make player-season` first", file=sys.stderr)
        return 1

    try:
        roles = load_roles()
        config = load_ranking_config(roles=roles)
    except (RoleConfigError, RankingConfigError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    with args.player_season.open(encoding="utf-8", newline="") as handle:
        player_rows = list(csv.DictReader(handle))

    try:
        ranking = rank_players(player_rows, config, roles=roles)
    except RankingConfigError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    written = write_ranking_csv(ranking, args.out, config)
    if written != len(ranking):
        print(f"ERROR: wrote {written} rows but built {len(ranking)}", file=sys.stderr)
        return 1

    counts: Counter[tuple[str, str]] = Counter((row["pool"], row["role"]) for row in ranking)
    print(f"ranking -> {args.out}")
    print(f"  method       {config.method} (equal weights at baseline)")
    print(f"  players      {len(ranking)} eligible across {len(counts)} pool/role groups")
    for (pool, role), count in sorted(counts.items()):
        best = next(row for row in ranking if row["pool"] == pool and row["role"] == role and row["rank"] == 1)
        if best["display_top_allowed"] == "false":
            print(f"  {pool:<20} {role:<3} n={count:<4} top suppressed (n < {config.min_group_size_for_display})")
        else:
            print(f"  {pool:<20} {role:<3} n={count:<4} best={best['player_name']} ({best['score']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
