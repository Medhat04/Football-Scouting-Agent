"""Build ``data/processed/player_match.csv`` from the pinned raw checkout.

Usage:
    python scripts/build_player_match.py
    python scripts/build_player_match.py --match-limit 5   # smoke test
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from scoutai.data.pools import PROJECT_ROOT, load_pools
from scoutai.features.player_match import (
    PlayerMatchError,
    build_player_match_rows,
    load_match_catalog,
    write_player_match_csv,
)
from scoutai.ingest.manifest import ManifestError

DEFAULT_RAW = PROJECT_ROOT / "open-data"
DEFAULT_MANIFEST = PROJECT_ROOT / "data" / "manifest.json"
DEFAULT_OUT = PROJECT_ROOT / "data" / "processed" / "player_match.csv"


def manifest_match_ids(path: Path) -> list[int]:
    """Every in-scope match id, sorted, from the committed manifest."""
    if not path.is_file():
        raise ManifestError(f"manifest not found: {path}; run `make manifest` first")
    payload = json.loads(path.read_text(encoding="utf-8"))
    pools = payload.get("scope", {}).get("pools", {})
    ids = {int(match_id) for block in pools.values() for match_id in block.get("match_ids", [])}
    if not ids:
        raise ManifestError(f"{path}: no match ids in scope")
    return sorted(ids)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW, help="raw checkout (default: open-data/)")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="manifest path")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output CSV path")
    parser.add_argument("--match-limit", type=int, default=0, help="only build the first N matches")
    args = parser.parse_args()

    raw_dir = args.raw_dir.resolve()
    if not (raw_dir / "data" / "competitions.json").is_file():
        print(f"ERROR: no raw checkout at {raw_dir}; run `make raw-data` first", file=sys.stderr)
        return 1

    pools = load_pools()

    try:
        catalog = load_match_catalog(raw_dir, pools)
        match_ids = manifest_match_ids(args.manifest)
    except (ManifestError, PlayerMatchError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    missing = sorted(set(match_ids) - catalog.keys())
    if missing:
        print(f"ERROR: {len(missing)} manifest matches are absent from the catalog, first: {missing[:5]}", file=sys.stderr)
        return 1
    if args.match_limit:
        match_ids = match_ids[: args.match_limit]

    total_rows = 0
    total_seconds = 0
    unused = 0
    by_pool: Counter[str] = Counter()

    def rows():
        nonlocal total_rows, total_seconds, unused
        for match_id in match_ids:
            lineups = json.loads((raw_dir / "data" / "lineups" / f"{match_id}.json").read_text(encoding="utf-8"))
            events = json.loads((raw_dir / "data" / "events" / f"{match_id}.json").read_text(encoding="utf-8"))
            match_rows = build_player_match_rows(catalog[match_id], lineups, events)
            for row in match_rows:
                total_rows += 1
                total_seconds += row["seconds"]
                if row["seconds"] == 0:
                    unused += 1
                by_pool[row["pool"]] += 1
                yield row
            if total_rows % 20000 == 0:
                print(f"  ... {total_rows} rows after {match_id}", file=sys.stderr)

    written = write_player_match_csv(rows(), args.out)
    if written != total_rows:
        print(f"ERROR: wrote {written} rows but counted {total_rows}", file=sys.stderr)
        return 1

    print(f"player_match -> {args.out}")
    print(f"  matches   {len(match_ids)}")
    print(f"  rows      {total_rows} ({unused} unused substitutes with zero minutes)")
    print(f"  minutes   {total_seconds / 60:,.0f} across all players")
    for pool, count in sorted(by_pool.items()):
        print(f"  {pool:<20} rows={count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
