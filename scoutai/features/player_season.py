"""Season and pool aggregation: one row per player per pool.

The grain is ``(player_id, pool)``, not per competition-season: a player who
appears in more than one competition of the same pool gets one ranking row,
because the pool is the population every comparison is made inside. The
competitions and teams the player actually appeared for are kept as context.

Per-90 metrics use total minutes from :mod:`scoutai.features.player_match`.
A player below ``min_minutes`` is kept but flagged, never silently dropped and
never ranked. Age is a left join from ``player_identity.csv``; a missing row
stays ``unknown`` and is never guessed.

Roles are not part of this module yet. ``position_seconds`` is the raw material
that ``configs/roles.yaml`` will map to roles in the ranking step.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from scoutai.data.roles import RoleSet
from scoutai.features.player_match import METRIC_COLUMNS

PER90_COLUMNS = tuple(f"per90_{metric}" for metric in METRIC_COLUMNS)

PLAYER_SEASON_COLUMNS = (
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
    *PER90_COLUMNS,
    "dob",
    "age_at_season_start",
    "age_confidence",
    "age_verified",
    "data_versions",
)

SECONDARY_ROLE_SHARE = 0.15


class PlayerSeasonError(ValueError):
    """Raised when player-match rows or the identity table cannot be joined."""


def _as_int(value: Any) -> int:
    if value is None or value == "":
        return 0
    return int(float(value))


def _as_number(value: Any) -> float:
    if value is None or value == "":
        return 0.0
    return float(value)


def load_player_identity(path: str | Path | None) -> dict[int, dict]:
    """Load accepted age rows keyed by ``player_id``.

    The CSV is written with a UTF-8 BOM for spreadsheet users, so it is read
    with ``utf-8-sig``. A duplicated player id is a hard error: two identities
    for one player would make the age join arbitrary.
    """
    if path is None:
        return {}
    path = Path(path)
    if not path.is_file():
        return {}
    identity: dict[int, dict] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            player_id = int(row["player_id"])
            if player_id in identity:
                raise PlayerSeasonError(f"duplicate player_id {player_id} in {path}")
            identity[player_id] = row
    return identity


def _round_minutes(seconds: int) -> float:
    return round(seconds / 60, 2)


def _join_ordered(values: Mapping[str, int]) -> str:
    ordered = sorted(values.items(), key=lambda item: (-item[1], item[0]))
    return " | ".join(name for name, _ in ordered if name)


def _aggregate_position_seconds(rows: Iterable[Mapping]) -> dict[int, int]:
    totals: defaultdict[int, int] = defaultdict(int)
    for row in rows:
        raw = row.get("position_seconds") or "{}"
        try:
            positions = json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError as error:  # pragma: no cover - corrupt input
            raise PlayerSeasonError(f"invalid position_seconds: {raw!r}") from error
        for position_id, seconds in (positions or {}).items():
            totals[int(position_id)] += int(seconds)
    return dict(totals)


def build_player_season_rows(
    player_match_rows: Iterable[Mapping],
    identity: Mapping[int, Mapping] | None = None,
    min_minutes: int = 900,
    roles: RoleSet | None = None,
) -> list[dict]:
    """Aggregate player-match rows into one row per player per pool."""
    identity = identity or {}
    grouped: defaultdict[tuple[str, int], list[Mapping]] = defaultdict(list)
    names: defaultdict[tuple[str, int], list[tuple[float, str]]] = defaultdict(list)

    for row in player_match_rows:
        key = (str(row["pool"]), int(row["player_id"]))
        grouped[key].append(row)
        names[key].append((_as_number(row.get("minutes")), str(row.get("player_name", ""))))

    output: list[dict] = []
    for (pool, player_id), rows in grouped.items():
        seconds = sum(_as_int(row.get("seconds")) for row in rows)
        minutes = _round_minutes(seconds)
        appearances = sum(1 for row in rows if _as_int(row.get("seconds")) > 0)
        starts = sum(1 for row in rows if str(row.get("started", "")).lower() == "true")

        team_seconds: defaultdict[str, int] = defaultdict(int)
        competition_seconds: defaultdict[str, int] = defaultdict(int)
        season_seconds: defaultdict[str, int] = defaultdict(int)
        data_versions: set[str] = set()
        metric_totals: defaultdict[str, float] = defaultdict(float)

        for row in rows:
            row_seconds = _as_int(row.get("seconds"))
            team_seconds[str(row.get("team_name", ""))] += row_seconds
            competition_seconds[str(row.get("competition_name", ""))] += row_seconds
            season_seconds[str(row.get("season_name", ""))] += row_seconds
            version = str(row.get("data_version", "")).strip()
            if version:
                data_versions.add(version)
            for metric in METRIC_COLUMNS:
                metric_totals[metric] += _as_number(row.get(metric))

        best_name = max(names[(pool, player_id)], key=lambda item: (item[0], item[1]))[1] if rows else ""
        positions = _aggregate_position_seconds(rows)
        ordered_positions = sorted(positions.items(), key=lambda item: (-item[1], item[0]))
        primary_position = ordered_positions[0][0] if ordered_positions else ""
        secondary = [
            position_id
            for position_id, position_seconds in ordered_positions[1:]
            if seconds > 0 and position_seconds / seconds >= SECONDARY_ROLE_SHARE
        ]
        primary_role = roles.role_for_position(primary_position) if roles is not None and primary_position else ""
        secondary_roles = (
            " | ".join(roles.roles_for_position_ids(secondary)) if roles is not None else ""
        )

        identity_row = identity.get(player_id, {})
        age_confidence = str(identity_row.get("confidence", "")).strip() or "unknown"
        age_verified = str(identity_row.get("verified", "")).strip() or "False"
        age_value = str(identity_row.get("age_at_season_start", "")).strip()

        record: dict = {
            "player_id": player_id,
            "player_name": best_name,
            "pool": pool,
            "competitions": _join_ordered(competition_seconds),
            "seasons": _join_ordered(season_seconds),
            "team": _join_ordered(team_seconds).split(" | ")[0] if team_seconds else "",
            "teams": _join_ordered(team_seconds),
            "matches": appearances,
            "starts": starts,
            "minutes": minutes,
            "played": appearances > 0,
            "min_minutes_met": minutes >= min_minutes,
            "position_seconds": json.dumps(dict(sorted(positions.items())), separators=(",", ":")),
            "primary_position_id": primary_position,
            "secondary_position_ids": " | ".join(str(position_id) for position_id in secondary),
            "primary_role": primary_role,
            "secondary_roles": secondary_roles,
            "dob": str(identity_row.get("dob", "")).strip(),
            "age_at_season_start": age_value,
            "age_confidence": age_confidence,
            "age_verified": age_verified,
            "data_versions": " | ".join(sorted(data_versions)),
        }
        for metric in METRIC_COLUMNS:
            value = metric_totals[metric] * 90 * 60 / seconds if seconds > 0 else 0.0
            record[f"per90_{metric}"] = round(value, 4)
        output.append(record)

    return sorted(output, key=lambda row: (row["pool"], -row["minutes"], row["player_id"]))


def write_player_season_csv(rows: Iterable[Mapping], path: str | Path) -> int:
    """Write the player-season table atomically; return the row count."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".part")
    count = 0
    with temp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=PLAYER_SEASON_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in PLAYER_SEASON_COLUMNS})
            count += 1
    temp.replace(path)
    return count
