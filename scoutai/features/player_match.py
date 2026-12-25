"""Per-player, per-match event aggregation.

The table is deliberately one row per player in the squad, including unused
substitutes with zero minutes, so that no later join can silently turn a
bench player into an appearance. Event rows are aggregated once and joined to
the authoritative lineup minutes from :mod:`scoutai.features.minutes`.

Definitions are kept in ``docs/data_dictionary.md``. In particular:

* only periods 1-4 count (penalty shootouts are excluded);
* team-level events without a ``player`` are never attributed;
* a pass is complete when ``pass.outcome`` is absent;
* ``aerial_losses`` is the only aerial-duel signal the open data records;
* ``crosses`` is geometric, because the ``Cross`` technique tag is empty.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scoutai.features.minutes import (
    compute_player_minutes,
)
from scoutai.ingest.manifest import matches_path

PITCH_LENGTH = 120.0
PITCH_WIDTH = 80.0
BOX_X = 102.0
BOX_Y_MIN = 18.0
BOX_Y_MAX = 62.0
FINAL_THIRD_X = 80.0
PROGRESSIVE_DISTANCE = 10.0

TACKLE_WINS = frozenset({"Won", "Success In Play", "Success Out"})
SHOT_ON_TARGET = frozenset({"Goal", "Saved", "Saved Off Target", "Saved to Post"})
GK_SAVE_TYPES = frozenset({"Shot Saved", "Penalty Saved", "Save"})
GK_CLAIM_TYPES = frozenset({"Collected"})
PASS_TYPES_NOT_CROSSES = frozenset({"Corner", "Throw-in", "Goal Kick"})

# StatsBomb names most payloads after the event, lower-cased with underscores.
# ``Goal Keeper`` is the one exception: its payload key is ``goalkeeper``.
PAYLOAD_KEYS = {"Goal Keeper": "goalkeeper"}

METRIC_COLUMNS = (
    "goals",
    "own_goals",
    "shots",
    "shots_on_target",
    "xg",
    "key_passes",
    "xa",
    "passes",
    "passes_completed",
    "progressive_passes",
    "passes_final_third",
    "passes_into_box",
    "crosses",
    "crosses_completed",
    "carries",
    "progressive_carries",
    "dribbles_completed",
    "touches",
    "touches_in_box",
    "tackles",
    "tackles_won",
    "aerial_losses",
    "interceptions",
    "blocks",
    "clearances",
    "head_clearances",
    "head_passes",
    "pressures",
    "recoveries",
    "fouls_committed",
    "fouls_won",
    "gk_shot_faced",
    "gk_saves",
    "gk_goals_conceded",
    "gk_claims",
    "gk_punches",
    "gk_smothers",
    "gk_sweeper",
    "gk_penalties_conceded",
)

PLAYER_MATCH_COLUMNS = (
    "match_id",
    "pool",
    "competition_id",
    "season_id",
    "competition_name",
    "season_name",
    "match_date",
    "data_version",
    "team_id",
    "team_name",
    "is_home",
    "opponent_id",
    "opponent_name",
    "team_score",
    "opponent_score",
    "player_id",
    "player_name",
    "minutes",
    "seconds",
    "started",
    "position_seconds",
    *METRIC_COLUMNS,
)


class PlayerMatchError(ValueError):
    """Raised when match metadata or an event cannot be interpreted safely."""


@dataclass(frozen=True)
class MatchInfo:
    """The metadata needed to contextualise one in-scope match."""

    match_id: int
    pool: str
    competition_id: int
    season_id: int
    competition_name: str
    season_name: str
    match_date: str
    data_version: str
    home_team_id: int
    home_team_name: str
    away_team_id: int
    away_team_name: str
    home_score: int | None
    away_score: int | None


def _name(value: Any) -> str:
    return str((value or {}).get("name", "")) if isinstance(value, Mapping) else ""


def _player_id(event: Mapping) -> int | None:
    player = event.get("player")
    if not isinstance(player, Mapping):
        return None
    value = player.get("id")
    return int(value) if isinstance(value, int) else None


def _location(event: Mapping, key: str = "location") -> tuple[float, float] | None:
    value = event.get(key)
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        return None
    x, y = value[0], value[1]
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        return None
    return float(x), float(y)


def _in_box(point: tuple[float, float] | None) -> bool:
    if point is None:
        return False
    x, y = point
    return x >= BOX_X and BOX_Y_MIN <= y <= BOX_Y_MAX


def _wide(point: tuple[float, float]) -> bool:
    return point[1] <= BOX_Y_MIN or point[1] >= BOX_Y_MAX


def _is_complete_pass(payload: Mapping) -> bool:
    return "outcome" not in payload


def _is_cross(payload: Mapping, start: tuple[float, float], end: tuple[float, float]) -> bool:
    if _name(payload.get("type")) in PASS_TYPES_NOT_CROSSES:
        return False
    return _wide(start) and _in_box(end)


def _progressive(start: tuple[float, float], end: tuple[float, float]) -> bool:
    return end[0] - start[0] >= PROGRESSIVE_DISTANCE or _in_box(end)


def empty_metrics() -> dict[str, float | int]:
    """All metric columns at zero, so every row has the same schema."""
    metrics: dict[str, float | int] = {name: 0 for name in METRIC_COLUMNS}
    metrics["xg"] = 0.0
    metrics["xa"] = 0.0
    return metrics


def aggregate_events(events: Iterable[Mapping]) -> dict[int, dict[str, float | int]]:
    """Aggregate one match's events by player id.

    Team-level events (no ``player``) and period 5+ events (shootout) are
    ignored. Key passes and xA are resolved after the first pass because a
    shot's ``key_pass_id`` points back to an earlier pass event.
    """
    metrics_by_player: dict[int, dict[str, float | int]] = {}
    pass_owner: dict[str, int] = {}
    key_pass_shots: list[tuple[str, float]] = []

    for event in events:
        period = event.get("period")
        if isinstance(period, int) and period >= 5:
            continue
        player_id = _player_id(event)
        if player_id is None:
            continue
        event_name = _name(event.get("type"))
        payload_key = PAYLOAD_KEYS.get(event_name, event_name.lower().replace(" ", "_"))
        payload = event.get(payload_key, {})
        if not isinstance(payload, Mapping):
            payload = {}

        metrics = metrics_by_player.setdefault(player_id, empty_metrics())
        location = _location(event)
        if location is not None:
            metrics["touches"] += 1
            if _in_box(location):
                metrics["touches_in_box"] += 1

        if event_name == "Pass":
            metrics["passes"] += 1
            complete = _is_complete_pass(payload)
            if complete:
                metrics["passes_completed"] += 1
            start = location
            end = _location(payload, "end_location")
            if _name(payload.get("body_part")) == "Head":
                metrics["head_passes"] += 1
            if start is not None and end is not None:
                into_box = _in_box(end)
                if complete and into_box:
                    metrics["passes_into_box"] += 1
                if complete and end[0] >= FINAL_THIRD_X:
                    metrics["passes_final_third"] += 1
                if complete and _progressive(start, end):
                    metrics["progressive_passes"] += 1
                if _is_cross(payload, start, end):
                    metrics["crosses"] += 1
                    if complete:
                        metrics["crosses_completed"] += 1
            event_id = event.get("id")
            if isinstance(event_id, str):
                pass_owner[event_id] = player_id

        elif event_name == "Shot":
            metrics["shots"] += 1
            outcome = _name(payload.get("outcome"))
            if outcome == "Goal":
                metrics["goals"] += 1
            if outcome in SHOT_ON_TARGET:
                metrics["shots_on_target"] += 1
            xg = payload.get("statsbomb_xg")
            if isinstance(xg, (int, float)):
                metrics["xg"] += float(xg)
                key_pass_id = payload.get("key_pass_id")
                if isinstance(key_pass_id, str):
                    key_pass_shots.append((key_pass_id, float(xg)))

        elif event_name == "Carry":
            metrics["carries"] += 1
            start = location
            end = _location(payload, "end_location")
            if start is not None and end is not None and _progressive(start, end):
                metrics["progressive_carries"] += 1

        elif event_name == "Dribble":
            if _name(payload.get("outcome")) == "Complete":
                metrics["dribbles_completed"] += 1

        elif event_name == "Duel":
            duel_type = _name(payload.get("type"))
            if duel_type == "Tackle":
                metrics["tackles"] += 1
                if _name(payload.get("outcome")) in TACKLE_WINS:
                    metrics["tackles_won"] += 1
            elif duel_type == "Aerial Lost":
                metrics["aerial_losses"] += 1

        elif event_name == "Interception":
            metrics["interceptions"] += 1

        elif event_name == "Block":
            metrics["blocks"] += 1

        elif event_name == "Clearance":
            metrics["clearances"] += 1
            if _name(payload.get("body_part")) == "Head" or payload.get("head") is True:
                metrics["head_clearances"] += 1

        elif event_name == "Pressure":
            metrics["pressures"] += 1

        elif event_name == "Ball Recovery":
            metrics["recoveries"] += 1

        elif event_name == "Foul Committed":
            metrics["fouls_committed"] += 1

        elif event_name == "Foul Won":
            metrics["fouls_won"] += 1

        elif event_name == "Own Goal Against":
            metrics["own_goals"] += 1

        elif event_name == "Goal Keeper":
            gk_type = _name(payload.get("type"))
            if gk_type == "Shot Faced":
                metrics["gk_shot_faced"] += 1
            elif gk_type in GK_SAVE_TYPES:
                metrics["gk_saves"] += 1
            elif gk_type == "Goal Conceded":
                metrics["gk_goals_conceded"] += 1
            elif gk_type in GK_CLAIM_TYPES:
                metrics["gk_claims"] += 1
            elif gk_type == "Punch":
                metrics["gk_punches"] += 1
            elif gk_type == "Smother":
                metrics["gk_smothers"] += 1
            elif gk_type == "Keeper Sweeper":
                metrics["gk_sweeper"] += 1
            elif gk_type == "Penalty Conceded":
                metrics["gk_penalties_conceded"] += 1

    for key_pass_id, xg in key_pass_shots:
        owner = pass_owner.get(key_pass_id)
        if owner is None:
            continue
        metrics_by_player[owner]["key_passes"] += 1
        metrics_by_player[owner]["xa"] += xg

    return metrics_by_player


def load_match_catalog(raw_dir: str | Path, pools) -> dict[int, MatchInfo]:
    """Read the selected competition-season match files into a lightweight index."""
    base = Path(raw_dir)
    catalog: dict[int, MatchInfo] = {}
    for competition_id, season_id in sorted(pools.match_keys):
        pool_name = pools.pool_for(competition_id, season_id)
        if pool_name is None:  # pragma: no cover - guaranteed by match_keys
            raise PlayerMatchError(f"{competition_id}/{season_id} is not assigned to a pool")
        path = matches_path(base, competition_id, season_id)
        if not path.is_file():
            raise PlayerMatchError(f"missing match metadata: {path}")
        for row in json.loads(path.read_text(encoding="utf-8")):
            match_id = int(row["match_id"])
            if match_id in catalog:
                raise PlayerMatchError(f"duplicate match metadata for {match_id}")
            home = row.get("home_team") or {}
            away = row.get("away_team") or {}
            catalog[match_id] = MatchInfo(
                match_id=match_id,
                pool=pool_name,
                competition_id=competition_id,
                season_id=season_id,
                competition_name=str((row.get("competition") or {}).get("competition_name", "")),
                season_name=str((row.get("season") or {}).get("season_name", "")),
                match_date=str(row.get("match_date", "")),
                data_version=str((row.get("metadata") or {}).get("data_version", "")),
                home_team_id=int(home["home_team_id"]),
                home_team_name=str(home.get("home_team_name", "")),
                away_team_id=int(away["away_team_id"]),
                away_team_name=str(away.get("away_team_name", "")),
                home_score=row.get("home_score"),
                away_score=row.get("away_score"),
            )
    return catalog


def _opponent(match: MatchInfo, team_id: int) -> tuple[int, str, int | None]:
    if team_id == match.home_team_id:
        return match.away_team_id, match.away_team_name, match.away_score
    if team_id == match.away_team_id:
        return match.home_team_id, match.home_team_name, match.home_score
    raise PlayerMatchError(f"match {match.match_id}: team {team_id} is not home or away")


def build_player_match_rows(
    match: MatchInfo,
    lineups: Iterable[Mapping],
    events: Iterable[Mapping],
) -> list[dict]:
    """Build one row per squad member for one match."""
    lineups = list(lineups)
    events = list(events)
    minutes = compute_player_minutes(match.match_id, lineups, events)
    metrics_by_player = aggregate_events(events)

    rows: list[dict] = []
    for player_minutes in minutes:
        opponent_id, opponent_name, opponent_score = _opponent(match, player_minutes.team_id)
        team_score = match.home_score if player_minutes.team_id == match.home_team_id else match.away_score
        metrics = metrics_by_player.get(player_minutes.player_id, empty_metrics())
        row: dict = {
            "match_id": match.match_id,
            "pool": match.pool,
            "competition_id": match.competition_id,
            "season_id": match.season_id,
            "competition_name": match.competition_name,
            "season_name": match.season_name,
            "match_date": match.match_date,
            "data_version": match.data_version,
            "team_id": player_minutes.team_id,
            "team_name": player_minutes.team_name,
            "is_home": player_minutes.team_id == match.home_team_id,
            "opponent_id": opponent_id,
            "opponent_name": opponent_name,
            "team_score": team_score,
            "opponent_score": opponent_score,
            "player_id": player_minutes.player_id,
            "player_name": player_minutes.player_name,
            "minutes": player_minutes.minutes,
            "seconds": player_minutes.seconds,
            "started": player_minutes.started,
            "position_seconds": dict(player_minutes.position_seconds),
        }
        row.update(metrics)
        rows.append(row)

    return sorted(rows, key=lambda row: (row["team_id"], row["player_id"]))


def write_player_match_csv(rows: Iterable[Mapping], path: str | Path) -> int:
    """Write the player-match table atomically; return the row count."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".part")
    count = 0
    with temp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=PLAYER_MATCH_COLUMNS)
        writer.writeheader()
        for row in rows:
            serialised = dict(row)
            serialised["position_seconds"] = json.dumps(
                serialised.get("position_seconds", {}), sort_keys=True, separators=(",", ":")
            )
            writer.writerow(serialised)
            count += 1
    temp.replace(path)
    return count
