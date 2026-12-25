"""Level-0 audit of the StatsBomb Open Data checkout.

Reads only the raw files (no derived data) and reports:

* what the repository contains (competitions, matches, lineups, events, 360),
* the shape and vocabulary of each file type,
* which competition-seasons belong to each configured pool,
* integrity problems (event files without match metadata, missing files).

Writes ``data/processed/raw_audit.json`` for the record and exits non-zero if a
pool match is missing its events or lineups, so CI cannot ingest a broken pool.

Usage:
    python scripts/audit_raw_data.py
    python scripts/audit_raw_data.py --events-sample 200
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from scoutai.data.pools import PROJECT_ROOT, load_pools

BASE = PROJECT_ROOT / "open-data" / "data"
DEFAULT_OUT = PROJECT_ROOT / "data" / "processed" / "raw_audit.json"


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def dir_size_bytes(folder: Path) -> int:
    return sum(path.stat().st_size for path in folder.rglob("*") if path.is_file())


def load_match_index() -> dict[str, tuple[str, str, dict]]:
    """Map match_id -> (competition_id, season_id, match_row)."""
    index: dict[str, tuple[str, str, dict]] = {}
    for path in sorted((BASE / "matches").glob("*/*.json")):
        for match in json.loads(path.read_text(encoding="utf-8")):
            match_id = str(match["match_id"])
            if match_id in index:
                fail(f"duplicate match_id {match_id} in matches metadata")
            index[match_id] = (path.parent.name, path.stem, match)
    return index


def lineup_stats() -> dict:
    entries = played = 0
    per_team: list[int] = []
    positions: Counter = Counter()
    start_reasons: Counter = Counter()
    end_reasons: Counter = Counter()
    cards: Counter = Counter()
    multi_interval = 0

    for path in (BASE / "lineups").glob("*.json"):
        for team in json.loads(path.read_text(encoding="utf-8")):
            per_team.append(len(team["lineup"]))
            for player in team["lineup"]:
                entries += 1
                intervals = player.get("positions", [])
                if intervals:
                    played += 1
                if len(intervals) > 1:
                    multi_interval += 1
                for interval in intervals:
                    positions[f"{interval['position_id']:02d} {interval['position']}"] += 1
                    if interval.get("start_reason"):
                        start_reasons[interval["start_reason"]] += 1
                    if interval.get("end_reason"):
                        end_reasons[interval["end_reason"]] += 1
                for card in player.get("cards", []):
                    cards[card.get("card_type", "unknown")] += 1

    per_team.sort()
    return {
        "files": len(list((BASE / "lineups").glob("*.json"))),
        "entries": entries,
        "played": played,
        "unused": entries - played,
        "unused_pct": round(100 * (entries - played) / entries, 2),
        "players_with_multiple_intervals": multi_interval,
        "per_team": {
            "min": per_team[0],
            "median": per_team[len(per_team) // 2],
            "max": per_team[-1],
            "histogram": dict(sorted(Counter(per_team).items())),
        },
        "positions": dict(sorted(positions.items())),
        "start_reasons": dict(start_reasons.most_common()),
        "end_reasons": dict(end_reasons.most_common()),
        "cards": dict(cards.most_common()),
    }


def event_sample(match_ids: list[str], sample_size: int) -> dict:
    rng = random.Random(0)
    if sample_size <= 0:
        chosen = sorted(match_ids)
    else:
        chosen = sorted(rng.sample(sorted(match_ids), min(sample_size, len(match_ids))))
    types: Counter = Counter()
    periods: Counter = Counter()
    fields: Counter = Counter()
    per_match: list[int] = []
    no_location = no_player = no_position = 0
    total = 0

    for index, match_id in enumerate(chosen, start=1):
        events = json.loads((BASE / "events" / f"{match_id}.json").read_text(encoding="utf-8"))
        per_match.append(len(events))
        for event in events:
            total += 1
            types[event["type"]["name"]] += 1
            periods[str(event["period"])] += 1
            no_location += "location" not in event
            no_player += "player" not in event
            no_position += "position" not in event
            for key in event:
                fields[key] += 1
        if len(chosen) > 200 and index % 250 == 0:
            print(f"  scanned {index}/{len(chosen)} event files", file=sys.stderr)

    return {
        "sampled_matches": len(chosen),
        "sampled_events": total,
        "events_per_match": {
            "min": min(per_match),
            "median": sorted(per_match)[len(per_match) // 2],
            "max": max(per_match),
        },
        "types": dict(types.most_common()),
        "periods": dict(sorted(periods.items(), key=lambda kv: int(kv[0]))),
        "field_coverage_pct": {key: round(100 * value / total, 2) for key, value in fields.most_common()},
        "missing_location_pct": round(100 * no_location / total, 2),
        "missing_player_pct": round(100 * no_player / total, 2),
        "missing_position_pct": round(100 * no_position / total, 2),
    }


def pool_stats(pools, index, event_ids, lineup_ids, three_ids) -> dict:
    stats: dict[str, dict] = {}
    for pool in pools.pools.values():
        matches = [
            (match_id, match)
            for match_id, (competition_id, season_id, match) in index.items()
            if (int(competition_id), int(season_id)) in pool.keys
        ]
        teams: Counter = Counter()
        players: set[int] = set()
        entries = played_entries = 0
        goals = 0
        dates: list[str] = []
        for match_id, match in matches:
            teams[match["home_team"]["home_team_name"]] += 1
            teams[match["away_team"]["away_team_name"]] += 1
            goals += match["home_score"] + match["away_score"]
            dates.append(match["match_date"])

        for match_id, _ in matches:
            for team in json.loads((BASE / "lineups" / f"{match_id}.json").read_text(encoding="utf-8")):
                for player in team["lineup"]:
                    players.add(player["player_id"])
                    entries += 1
                    if player.get("positions"):
                        played_entries += 1

        ids = [match_id for match_id, _ in matches]
        stats[pool.name] = {
            "label": pool.label,
            "gender": pool.gender,
            "competitions": [
                {
                    "competition_id": competition.competition_id,
                    "season_id": competition.season_id,
                    "competition_name": competition.competition_name,
                    "season_name": competition.season_name,
                    "matches": sum(
                        1 for mid, (cid, sid, _) in index.items()
                        if (int(cid), int(sid)) == competition.key
                    ),
                }
                for competition in pool.competitions
            ],
            "matches": len(matches),
            "teams": len(teams),
            "matches_per_team": dict(sorted(Counter(teams.values()).items())),
            "players_in_lineups": len(players),
            "lineup_entries": entries,
            "played_entries": played_entries,
            "unused_entries": entries - played_entries,
            "goals": goals,
            "date_range": [min(dates), max(dates)] if dates else None,
            "with_events": sum(1 for match_id in ids if match_id in event_ids),
            "with_lineups": sum(1 for match_id in ids if match_id in lineup_ids),
            "with_360": sum(1 for match_id in ids if match_id in three_ids),
        }
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--events-sample",
        type=int,
        default=40,
        help="pool matches to scan for event vocabulary; 0 scans every pool match (slow, ~13 GB)",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="JSON report path")
    args = parser.parse_args()

    if not (BASE / "competitions.json").is_file():
        fail(f"StatsBomb open data not found at {BASE}; clone it into open-data/ first")

    pools = load_pools()
    competitions = json.loads((BASE / "competitions.json").read_text(encoding="utf-8"))
    index = load_match_index()

    event_ids = {path.stem for path in (BASE / "events").glob("*.json")}
    lineup_ids = {path.stem for path in (BASE / "lineups").glob("*.json")}
    three_ids = {path.stem for path in (BASE / "three-sixty").glob("*.json")}
    match_ids = set(index)

    orphan_events = sorted(event_ids - match_ids, key=int)
    orphan_lineups = sorted(lineup_ids - match_ids, key=int)
    missing_events = sorted(match_ids - event_ids, key=int)
    missing_lineups = sorted(match_ids - lineup_ids, key=int)

    pool_matches = [
        match_id
        for match_id, (competition_id, season_id, _) in index.items()
        if (int(competition_id), int(season_id)) in pools.match_keys
    ]
    sample = event_sample(pool_matches, args.events_sample)

    report = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": {
            "path": str(BASE),
            "competitions_file": "competitions.json",
            "sizes_gib": {
                "events": round(dir_size_bytes(BASE / "events") / 1024**3, 2),
                "three-sixty": round(dir_size_bytes(BASE / "three-sixty") / 1024**3, 2),
                "lineups": round(dir_size_bytes(BASE / "lineups") / 1024**3, 2),
                "matches": round(dir_size_bytes(BASE / "matches") / 1024**3, 2),
            },
        },
        "competitions": {
            "rows": len(competitions),
            "competition_ids": len({c["competition_id"] for c in competitions}),
            "competition_seasons": len({(c["competition_id"], c["season_id"]) for c in competitions}),
            "genders": dict(Counter(c["competition_gender"] for c in competitions)),
            "youth": dict(Counter(str(c["competition_youth"]).lower() for c in competitions)),
            "international": dict(Counter(str(c["competition_international"]).lower() for c in competitions)),
            "countries": len({c["country_name"] for c in competitions}),
        },
        "matches": {
            "rows": len(index),
            "status": dict(Counter(match.get("match_status") for _, _, match in index.values())),
            "data_version": dict(Counter(match.get("metadata", {}).get("data_version") for _, _, match in index.values())),
            "shot_fidelity": dict(
                Counter(match.get("metadata", {}).get("shot_fidelity_version") for _, _, match in index.values())
            ),
            "xy_fidelity": dict(
                Counter(match.get("metadata", {}).get("xy_fidelity_version") for _, _, match in index.values())
            ),
            "missing_referee": sum(1 for _, _, match in index.values() if not match.get("referee")),
        },
        "lineups": lineup_stats(),
        "events": {
            "files": len(event_ids),
            "scope": "all pool matches" if args.events_sample <= 0 else "random pool sample",
            **sample,
        },
        "three_sixty": {
            "files": len(three_ids),
            "matches_without_metadata": len(three_ids - match_ids),
            "by_competition_season": dict(
                sorted(Counter(f"{index[mid][0]}/{index[mid][1]}" for mid in three_ids if mid in index).items())
            ),
            "pool_matches_covered": sum(1 for mid in pool_matches if mid in three_ids),
        },
        "integrity": {
            "orphan_event_files": len(orphan_events),
            "orphan_lineup_files": len(orphan_lineups),
            "orphan_examples": orphan_events[:8],
            "orphan_id_min": orphan_events[0] if orphan_events else None,
            "orphan_id_max": orphan_events[-1] if orphan_events else None,
            "matches_without_events": len(missing_events),
            "matches_without_lineups": len(missing_lineups),
        },
        "pools": pool_stats(pools, index, event_ids, lineup_ids, three_ids),
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"StatsBomb level-0 audit -> {args.out}")
    print(f"  competitions       {report['competitions']}")
    print(f"  matches            {report['matches']['rows']}")
    print(f"  lineups            entries={report['lineups']['entries']} unused={report['lineups']['unused_pct']}%")
    print(f"  events             files={report['events']['files']} sampled={sample['sampled_matches']}")
    print(f"  three-sixty        files={report['three_sixty']['files']} pool_coverage={report['three_sixty']['pool_matches_covered']}")
    print(f"  orphan event files {len(orphan_events)}")
    for name, stats in report["pools"].items():
        print(
            f"  {name:<20} matches={stats['matches']} teams={stats['teams']} "
            f"players={stats['players_in_lineups']} events={stats['with_events']} "
            f"lineups={stats['with_lineups']} 360={stats['with_360']}"
        )

    broken = [
        f"{name}: {stats['matches'] - stats['with_events']} matches without events"
        for name, stats in report["pools"].items()
        if stats["matches"] != stats["with_events"]
    ] + [
        f"{name}: {stats['matches'] - stats['with_lineups']} matches without lineups"
        for name, stats in report["pools"].items()
        if stats["matches"] != stats["with_lineups"]
    ]
    if broken:
        for problem in broken:
            print(f"ERROR: {problem}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
