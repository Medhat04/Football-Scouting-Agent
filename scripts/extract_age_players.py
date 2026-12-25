"""Build the StatsBomb player list used for age enrichment.

Reads the lineups of the two selected club pools, joins them to the match
metadata and writes ``data/processed/age_players.csv`` keyed by ``player_id``.

Usage:
  python scripts/extract_age_players.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "open-data" / "data"
OUT = ROOT / "data" / "processed"

# (competition_id, season_id) pairs that belong to each pool.
POOLS = {
    "men_club_2015_16": {("2", "27"), ("11", "27"), ("12", "27"), ("7", "27")},
    "women_club_2023_24": {("37", "281"), ("135", "281"), ("131", "281"), ("182", "281"), ("49", "107")},
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    # Match -> (pool, competition, season)
    match_index: dict[int, dict] = {}
    for path in BASE.glob("matches/*/*.json"):
        cid = path.parent.name
        sid = path.stem
        for pool, keys in POOLS.items():
            if (cid, sid) not in keys:
                continue
            for match in json.loads(path.read_text(encoding="utf-8")):
                match_index[match["match_id"]] = {
                    "pool": pool,
                    "competition_id": cid,
                    "season_id": sid,
                    "competition": match.get("competition", {}).get("competition_name"),
                    "season": match.get("season", {}).get("season_name"),
                }

    players: dict[str, dict] = {}
    for mid, meta in match_index.items():
        path = BASE / "lineups" / f"{mid}.json"
        if not path.exists():
            continue
        for team in json.loads(path.read_text(encoding="utf-8")):
            for player in team.get("lineup", []):
                pid = str(player["player_id"])
                rec = players.setdefault(
                    pid,
                    {
                        "player_id": pid,
                        "names": set(),
                        "nicknames": set(),
                        "countries": set(),
                        "teams": set(),
                        "positions": set(),
                        "pools": set(),
                        "competitions": set(),
                        "seasons": set(),
                        "matches": 0,
                    },
                )
                if player.get("player_name"):
                    rec["names"].add(player["player_name"].strip())
                if player.get("player_nickname"):
                    rec["nicknames"].add(player["player_nickname"].strip())
                if player.get("country", {}).get("name"):
                    rec["countries"].add(player["country"]["name"].strip())
                rec["teams"].add(team.get("team_name", "").strip())
                for pos in player.get("positions", []):
                    if pos.get("position"):
                        rec["positions"].add(pos["position"].strip())
                rec["pools"].add(meta["pool"])
                rec["competitions"].add(meta["competition"] or "")
                rec["seasons"].add(meta["season"] or "")
                rec["matches"] += 1

    rows = []
    for pid, rec in players.items():
        rows.append(
            {
                "player_id": pid,
                "player_name": min(rec["names"]) if rec["names"] else "",
                "all_names": " | ".join(sorted(rec["names"])),
                "all_nicknames": " | ".join(sorted(rec["nicknames"])),
                "country": min(rec["countries"]) if rec["countries"] else "",
                "teams": " | ".join(sorted(rec["teams"])),
                "positions": " | ".join(sorted(rec["positions"])),
                "pools": " | ".join(sorted(rec["pools"])),
                "competitions": " | ".join(sorted(rec["competitions"])),
                "seasons": " | ".join(sorted(rec["seasons"])),
                "match_appearances": rec["matches"],
            }
        )

    df = pd.DataFrame(rows).sort_values(["pools", "player_name"]).reset_index(drop=True)
    out_path = OUT / "age_players.csv"
    df.to_csv(out_path, index=False, encoding="utf-8-sig")
    print("matches:", len(match_index))
    print("players:", len(df))
    print(df.groupby("pools").size().to_string())
    print("saved:", out_path)


if __name__ == "__main__":
    main()
