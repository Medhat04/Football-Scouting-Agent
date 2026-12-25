"""Small deterministic tables for tool tests; no raw data needed."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from scoutai.tools import ToolContext

ROOT = Path(__file__).resolve().parents[2]
MEN = "men_club_2015_16"
WOMEN = "women_club_2023_24"

SEASON_COLUMNS = [
    "player_id",
    "player_name",
    "pool",
    "competitions",
    "seasons",
    "team",
    "teams",
    "matches",
    "starts",
    "minutes",
    "played",
    "min_minutes_met",
    "position_seconds",
    "primary_position_id",
    "secondary_position_ids",
    "primary_role",
    "secondary_roles",
    "per90_goals",
    "per90_passes",
    "per90_xg",
    "dob",
    "age_at_season_start",
    "age_confidence",
    "age_verified",
    "data_versions",
]
RANKING_COLUMNS = [
    "pool",
    "role",
    "role_label",
    "rank",
    "player_id",
    "player_name",
    "team",
    "primary_position_id",
    "secondary_roles",
    "matches",
    "starts",
    "minutes",
    "score",
    "group_size",
    "sample_sufficient",
    "display_top_allowed",
    "pct_goals",
    "pct_xg",
    "contribution_goals",
    "contribution_xg",
    "dob",
    "age_at_season_start",
    "age_confidence",
    "age_verified",
    "data_versions",
]


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in columns})


def season_row(
    player_id: int,
    name: str,
    pool: str,
    role: str,
    minutes: float,
    *,
    team: str = "Arsenal",
    age: int | None = 25,
    goals: float = 0.4,
) -> dict:
    met = minutes >= 900
    return {
        "player_id": str(player_id),
        "player_name": name,
        "pool": pool,
        "competitions": "Premier League" if pool == MEN else "Liga F",
        "seasons": "2015/2016" if pool == MEN else "2023/2024",
        "team": team,
        "teams": team,
        "matches": str(max(1, round(minutes / 90))),
        "starts": str(max(0, round(minutes / 90) - 1)),
        "minutes": f"{minutes:.2f}",
        "played": "True",
        "min_minutes_met": str(met),
        "position_seconds": json.dumps({"23": int(minutes * 60)}),
        "primary_position_id": "23" if role == "ST" else "3",
        "secondary_position_ids": "",
        "primary_role": role,
        "secondary_roles": "",
        "per90_goals": f"{goals:.4f}",
        "per90_passes": "20.0000",
        "per90_xg": f"{goals / 2:.4f}",
        "dob": f"{1990 - (age or 0)}-01-01" if age is not None else "",
        "age_at_season_start": "" if age is None else str(age),
        "age_confidence": "unknown" if age is None else "high",
        "age_verified": "False",
        "data_versions": "1.1.0",
    }


def ranking_row(row: dict, rank: int, score: float, group_size: int, allowed: bool) -> dict:
    return {
        "pool": row["pool"],
        "role": row["primary_role"],
        "role_label": row["primary_role"],
        "rank": str(rank),
        "player_id": row["player_id"],
        "player_name": row["player_name"],
        "team": row["team"],
        "primary_position_id": row["primary_position_id"],
        "secondary_roles": row["secondary_roles"],
        "matches": row["matches"],
        "starts": row["starts"],
        "minutes": row["minutes"],
        "score": f"{score:.4f}",
        "group_size": str(group_size),
        "sample_sufficient": str(allowed).lower(),
        "display_top_allowed": str(allowed).lower(),
        "pct_goals": f"{max(0.0, 100.0 - rank * 5):.4f}",
        "pct_xg": f"{max(0.0, 95.0 - rank * 5):.4f}",
        "contribution_goals": f"{max(0.0, 50.0 - rank * 2.5):.4f}",
        "contribution_xg": f"{max(0.0, 47.5 - rank * 2.5):.4f}",
        "dob": row["dob"],
        "age_at_season_start": row["age_at_season_start"],
        "age_confidence": row["age_confidence"],
        "age_verified": row["age_verified"],
        "data_versions": row["data_versions"],
    }


def build_context(tmp_path: Path) -> ToolContext:
    seasons: list[dict] = []
    rankings: list[dict] = []

    # Ten eligible men strikers -> display_top_allowed is True.
    for i in range(1, 11):
        row = season_row(
            i,
            f"Striker {i:02d}",
            MEN,
            "ST",
            900 + i * 100,
            team="Arsenal" if i % 2 else "Chelsea",
            age=None if i == 10 else 20 + i,
            goals=0.2 + i * 0.1,
        )
        seasons.append(row)
        rankings.append(ranking_row(row, i, 100.0 - i * 4, 10, True))

    # Two men centre-backs -> small group, top-N suppressed.
    for i in (11, 12):
        row = season_row(i, f"Defender {i}", MEN, "CB", 1200 + i * 50, team="Arsenal", age=28)
        seasons.append(row)
        rankings.append(ranking_row(row, i - 10, 90.0 - (i - 10) * 5, 2, False))

    # One men striker below 900 minutes and within 200 minutes of the threshold.
    seasons.append(season_row(13, "Cameo Striker", MEN, "ST", 750.0, team="Chelsea", age=19))

    # Three women strikers -> separate pool, small group.
    for i in (21, 22, 23):
        row = season_row(i, f"Women Striker {i}", WOMEN, "ST", 1000 + i * 30, team="Liga F Club", age=24)
        seasons.append(row)
        rankings.append(ranking_row(row, i - 20, 80.0 - (i - 20) * 5, 3, False))

    season_csv = tmp_path / "player_season.csv"
    ranking_csv = tmp_path / "ranking.csv"
    write_csv(season_csv, SEASON_COLUMNS, seasons)
    write_csv(ranking_csv, RANKING_COLUMNS, rankings)

    return ToolContext.from_paths(
        season_csv=season_csv,
        ranking_csv=ranking_csv,
        pools_yaml=ROOT / "configs" / "pools.yaml",
        roles_yaml=ROOT / "configs" / "roles.yaml",
        weights_yaml=ROOT / "configs" / "ranking" / "weights.yaml",
    )
