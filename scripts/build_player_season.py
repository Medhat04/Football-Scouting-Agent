"""Build ``data/processed/player_season.csv`` from the player-match table.

Usage:
    python scripts/build_player_season.py
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

from scoutai.data.pools import PROJECT_ROOT, load_pools
from scoutai.data.roles import RoleConfigError, load_roles
from scoutai.features.player_season import (
    PlayerSeasonError,
    build_player_season_rows,
    load_player_identity,
    write_player_season_csv,
)

DEFAULT_PLAYER_MATCH = PROJECT_ROOT / "data" / "processed" / "player_match.csv"
DEFAULT_IDENTITY = PROJECT_ROOT / "data" / "processed" / "player_identity.csv"
DEFAULT_OUT = PROJECT_ROOT / "data" / "processed" / "player_season.csv"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--player-match", type=Path, default=DEFAULT_PLAYER_MATCH)
    parser.add_argument("--identity", type=Path, default=DEFAULT_IDENTITY)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--min-minutes", type=int, default=0, help="override configs/pools.yaml")
    args = parser.parse_args()

    if not args.player_match.is_file():
        print(f"ERROR: {args.player_match} not found; run `make player-match` first", file=sys.stderr)
        return 1

    pools = load_pools()
    min_minutes = args.min_minutes or pools.min_minutes

    try:
        roles = load_roles()
        identity = load_player_identity(args.identity)
    except (PlayerSeasonError, RoleConfigError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    if not identity:
        print(
            f"WARNING: no identity rows at {args.identity}; every age stays unknown",
            file=sys.stderr,
        )

    with args.player_match.open(encoding="utf-8", newline="") as handle:
        player_match_rows = list(csv.DictReader(handle))

    rows = build_player_season_rows(player_match_rows, identity, min_minutes=min_minutes, roles=roles)
    written = write_player_season_csv(rows, args.out)
    if written != len(rows):
        print(f"ERROR: wrote {written} rows but built {len(rows)}", file=sys.stderr)
        return 1

    eligible = [row for row in rows if row["min_minutes_met"]]
    played = [row for row in rows if row["played"]]
    by_pool: Counter[str] = Counter(row["pool"] for row in rows)
    eligible_by_pool: Counter[str] = Counter(row["pool"] for row in eligible)
    unknown_age = sum(1 for row in eligible if row["age_confidence"] == "unknown")

    print(f"player_season -> {args.out}")
    print(f"  min minutes  {min_minutes}")
    print(f"  players      {len(rows)} ({len(played)} played, {len(eligible)} eligible)")
    print(f"  unknown age  {unknown_age} of {len(eligible)} eligible players")
    for pool, count in sorted(by_pool.items()):
        print(f"  {pool:<20} players={count:<6} eligible={eligible_by_pool[pool]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
