"""Validate ``data/processed/player_match.csv`` against the raw events.

This is the real-data reconciliation report required by the data contract. It
is deliberately independent of the build path: it re-counts events from the raw
JSON and compares the totals with the CSV, and it re-checks the table shape.

Usage:
    python scripts/validate_player_match.py
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from scoutai.data.pools import PROJECT_ROOT, load_pools
from scoutai.features.minutes import compute_player_minutes, match_end_seconds
from scoutai.features.player_match import METRIC_COLUMNS

DEFAULT_RAW = PROJECT_ROOT / "open-data"
DEFAULT_MANIFEST = PROJECT_ROOT / "data" / "manifest.json"
DEFAULT_CSV = PROJECT_ROOT / "data" / "processed" / "player_match.csv"
DEFAULT_OUT = PROJECT_ROOT / "data" / "processed" / "player_match_validation.json"

COUNTED_EVENTS = {
    "Shot": "shots",
    "Pass": "passes",
    "Interception": "interceptions",
    "Block": "blocks",
    "Clearance": "clearances",
    "Pressure": "pressures",
    "Ball Recovery": "recoveries",
    "Foul Committed": "fouls_committed",
    "Foul Won": "fouls_won",
    "Own Goal Against": "own_goals",
}


def manifest_ids(path: Path) -> list[int]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    ids = {int(match_id) for block in payload["scope"]["pools"].values() for match_id in block["match_ids"]}
    return sorted(ids)


def raw_counts(events) -> dict[str, int]:
    """Independent counts for the metrics that map one-to-one to an event."""
    counts: Counter[str] = Counter()
    for event in events:
        if not isinstance(event.get("period"), int) or event["period"] >= 5:
            continue
        if not event.get("player"):
            continue
        name = (event.get("type") or {}).get("name")
        metric = COUNTED_EVENTS.get(name)
        if metric:
            counts[metric] += 1
        payload = event.get(name.lower().replace(" ", "_"), {}) if name else {}
        if not isinstance(payload, dict):
            payload = {}
        if name == "Shot":
            outcome = (payload.get("outcome") or {}).get("name")
            if outcome == "Goal":
                counts["goals"] += 1
            if outcome in {"Goal", "Saved", "Saved Off Target", "Saved to Post"}:
                counts["shots_on_target"] += 1
        elif name == "Pass" and "outcome" not in payload:
            counts["passes_completed"] += 1
        elif name == "Duel":
            duel_type = (payload.get("type") or {}).get("name")
            if duel_type == "Tackle":
                counts["tackles"] += 1
                if (payload.get("outcome") or {}).get("name") in {"Won", "Success In Play", "Success Out"}:
                    counts["tackles_won"] += 1
            elif duel_type == "Aerial Lost":
                counts["aerial_losses"] += 1
    return dict(counts)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    raw_dir = args.raw_dir.resolve()
    pools = load_pools()

    with args.csv.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        columns = reader.fieldnames or []

    problems: list[str] = []
    expected_columns = set(METRIC_COLUMNS) | {
        "match_id", "pool", "competition_id", "season_id", "competition_name", "season_name",
        "match_date", "data_version", "team_id", "team_name", "is_home", "opponent_id",
        "opponent_name", "team_score", "opponent_score", "player_id", "player_name",
        "minutes", "seconds", "started", "position_seconds",
    }
    if set(columns) != expected_columns:
        problems.append(f"column drift: missing={sorted(expected_columns - set(columns))} extra={sorted(set(columns) - expected_columns)}")

    keys = Counter((row["match_id"], row["player_id"]) for row in rows)
    duplicates = sum(1 for count in keys.values() if count > 1)
    if duplicates:
        problems.append(f"{duplicates} duplicated (match_id, player_id) keys")

    teams_per_match: defaultdict[str, set[str]] = defaultdict(set)
    pool_by_match: dict[str, str] = {}
    summed = Counter()
    csv_seconds: dict[str, int] = {}
    for row in rows:
        teams_per_match[row["match_id"]].add(row["team_id"])
        previous_pool = pool_by_match.setdefault(row["match_id"], row["pool"])
        if previous_pool != row["pool"]:
            problems.append(f"match {row['match_id']} spans pools {previous_pool} and {row['pool']}")
        if row["pool"] not in pools.pools:
            problems.append(f"unknown pool {row['pool']}")
        seconds = int(row["seconds"])
        if seconds < 0:
            problems.append(f"negative seconds for {row['match_id']}/{row['player_id']}")
        if round(seconds / 60, 2) != float(row["minutes"]):
            problems.append(f"minutes drift for {row['match_id']}/{row['player_id']}")
        csv_seconds[f"{row['match_id']}:{row['player_id']}"] = seconds
        for metric in METRIC_COLUMNS:
            summed[metric] += float(row[metric])
    bad_team_counts = sum(1 for teams in teams_per_match.values() if len(teams) != 2)
    if bad_team_counts:
        problems.append(f"{bad_team_counts} matches do not have exactly two teams")

    by_match: defaultdict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_match[row["match_id"]].append(row)

    raw_totals: Counter[str] = Counter()
    checked_matches = 0
    over_eleven = 0
    for match_id in manifest_ids(args.manifest):
        key = str(match_id)
        if key not in by_match:
            problems.append(f"match {match_id} missing from the CSV")
            continue
        lineups = json.loads((raw_dir / "data" / "lineups" / f"{key}.json").read_text(encoding="utf-8"))
        events = json.loads((raw_dir / "data" / "events" / f"{key}.json").read_text(encoding="utf-8"))
        for metric, value in raw_counts(events).items():
            raw_totals[metric] += value
        for minutes_row in compute_player_minutes(int(match_id), lineups, events):
            recorded = csv_seconds.get(f"{match_id}:{minutes_row.player_id}")
            if recorded != minutes_row.seconds:
                problems.append(f"minutes mismatch for {match_id}/{minutes_row.player_id}: csv={recorded} lineup={minutes_row.seconds}")
        end = match_end_seconds(events)
        for team in lineups:
            team_seconds = sum(
                int(row["seconds"]) for row in by_match[key] if int(row["team_id"]) == int(team["team_id"])
            )
            if team_seconds > 11 * end:
                over_eleven += 1
                problems.append(f"team {team['team_id']} in {match_id} has {team_seconds}s > 11 x {end}s")
        checked_matches += 1

    mismatches = {
        metric: {"csv": summed[metric], "raw": raw_totals[metric]}
        for metric in raw_totals
        if summed[metric] != raw_totals[metric]
    }
    if mismatches:
        problems.append(f"metric totals differ from raw events: {mismatches}")

    goals = summed["goals"] + summed["own_goals"]
    score_total = 0
    for path in (raw_dir / "data" / "matches").glob("*/*.json"):
        for match in json.loads(path.read_text(encoding="utf-8")):
            if str(match["match_id"]) in by_match:
                score_total += int(match["home_score"]) + int(match["away_score"])
    if goals != score_total:
        problems.append(f"goals + own goals ({goals}) != sum of match scores ({score_total})")

    report = {
        "rows": len(rows),
        "matches": checked_matches,
        "columns": len(columns),
        "duplicate_keys": duplicates,
        "matches_without_two_teams": bad_team_counts,
        "teams_over_eleven_players": over_eleven,
        "goals_plus_own_goals": goals,
        "sum_of_match_scores": score_total,
        "metric_totals_match_raw": not mismatches,
        "metric_totals": dict(sorted(summed.items())),
        "problems": problems,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"validated {len(rows)} rows across {checked_matches} matches -> {args.out}")
    print(f"  duplicate keys              {duplicates}")
    print(f"  matches without two teams   {bad_team_counts}")
    print(f"  teams over eleven players   {over_eleven}")
    print(f"  metric totals vs raw        {'exact' if not mismatches else 'MISMATCH'}")
    print(f"  goals + own goals vs scores {goals} = {score_total}")
    if problems:
        for problem in problems[:10]:
            print(f"  ERROR: {problem}", file=sys.stderr)
        print(f"  {len(problems)} problems found", file=sys.stderr)
        return 1
    print("  status                      OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
