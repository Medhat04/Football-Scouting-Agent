"""Minutes played, derived from lineup intervals.

StatsBomb does not ship a minutes column. The only authoritative source is the
``positions`` list in ``lineups/{match_id}.json``: each entry is an interval on
the absolute match clock, and ``to: null`` means "still on the pitch at the
final whistle".

Four rules matter:

* the match ends at the last regulation ``Half End`` event (~94-97 minutes when
  stoppage time is included), never at ``90:00``;
* a penalty shootout (period 5) is not playing time and is excluded;
* tactical shifts split one appearance into several intervals, so intervals are
  merged instead of assuming ``45 + 45``;
* unused substitutes are in the squad with ``positions: []`` and must be kept
  with zero minutes, not silently dropped or counted as appearances.

A small number of 2023/24 women's lineups contain a reversed interval such as
``103:17 -> 23:18`` (24 intervals across 7 matches). They are normalised by
swapping the clocks and merging overlaps, rather than crashing the whole build
or double-counting the same minutes.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path


class MinutesError(ValueError):
    """Raised when a lineup interval cannot be interpreted safely."""


@dataclass(frozen=True)
class PlayerMatchMinutes:
    """Minutes and position exposure for one player in one match."""

    match_id: int
    team_id: int
    team_name: str
    player_id: int
    player_name: str
    seconds: int
    started: bool
    position_seconds: Mapping[int, int] = field(default_factory=dict)

    @property
    def minutes(self) -> float:
        """Playing time in minutes, rounded to two decimals."""
        return round(self.seconds / 60, 2)

    @property
    def played(self) -> bool:
        """True when the player was on the pitch for more than zero seconds."""
        return self.seconds > 0

    @property
    def position_ids(self) -> tuple[int, ...]:
        """Positions actually occupied, ordered by seconds descending."""
        return tuple(position for position, _ in sorted(self.position_seconds.items(), key=lambda item: (-item[1], item[0])))


def parse_clock(value: str | None) -> int | None:
    """Parse ``MM:SS`` (or ``HH:MM:SS``) into seconds.

    ``None`` stays ``None`` so ``to: null`` can mean "end of match". An empty
    string is treated the same way; any other malformed value fails loudly
    because a silently guessed minute would corrupt every per-90 metric.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    parts = text.split(":")
    if len(parts) not in (2, 3) or any(not part.strip().isdigit() for part in parts):
        raise MinutesError(f"invalid match clock {value!r}; expected MM:SS or HH:MM:SS")
    numbers = [int(part) for part in parts]
    if len(numbers) == 2:
        minutes, seconds = numbers
        return minutes * 60 + seconds
    hours, minutes, seconds = numbers
    return hours * 3600 + minutes * 60 + seconds


def match_end_seconds(events: Iterable[Mapping]) -> int:
    """End of regulation play according to the last ``Half End`` event.

    Extra time is included (periods 3 and 4). A penalty shootout uses period 5
    and beyond and is deliberately ignored. If a file has no ``Half End``, the
    latest event clock is used as a safe fallback instead of assuming 90:00.
    """
    regulation_ends: list[int] = []
    latest_event: int | None = None
    for event in events:
        minute = event.get("minute")
        second = event.get("second")
        if isinstance(minute, int) and isinstance(second, int):
            clock = minute * 60 + second
            latest_event = clock if latest_event is None else max(latest_event, clock)
        name = (event.get("type") or {}).get("name")
        period = event.get("period")
        if (
            name == "Half End"
            and isinstance(period, int)
            and period <= 4
            and isinstance(minute, int)
            and isinstance(second, int)
        ):
            regulation_ends.append(minute * 60 + second)

    if regulation_ends:
        return max(regulation_ends)
    if latest_event is not None:
        return latest_event
    raise MinutesError("cannot determine match end: no Half End event and no event clock")


def permanent_substitution_times(events: Iterable[Mapping]) -> dict[int, int]:
    """Clock of every outgoing substitution, by player id.

    Lineups occasionally show a player returning after being replaced (a known
    2023/24 data bug). Once a player is substituted out they cannot play again,
    so their later intervals are capped at the substitution clock.
    """
    times: dict[int, int] = {}
    for event in events:
        if (event.get("type") or {}).get("name") != "Substitution":
            continue
        substitution = event.get("substitution") or {}
        if not substitution:
            continue
        player_id = (event.get("player") or {}).get("id")
        minute = event.get("minute")
        second = event.get("second")
        if not isinstance(player_id, int) or not isinstance(minute, int) or not isinstance(second, int):
            continue
        clock = minute * 60 + second
        times[player_id] = min(clock, times.get(player_id, clock))
    return times


def substitution_on_times(events: Iterable[Mapping]) -> dict[int, int]:
    """Clock at which each player came on as a substitute, by player id.

    Two 2023/24 lineups start a substitute before their substitution event
    (for example ``45:00`` instead of ``47:31``). Trimming to the event clock
    keeps the team's total on-pitch time at eleven players.
    """
    times: dict[int, int] = {}
    for event in events:
        if (event.get("type") or {}).get("name") != "Substitution":
            continue
        substitution = event.get("substitution") or {}
        player_id = (substitution.get("replacement") or {}).get("id")
        minute = event.get("minute")
        second = event.get("second")
        if not isinstance(player_id, int) or not isinstance(minute, int) or not isinstance(second, int):
            continue
        clock = minute * 60 + second
        times[player_id] = min(clock, times.get(player_id, clock))
    return times


def compute_player_minutes(
    match_id: int,
    lineups: Iterable[Mapping],
    events: Iterable[Mapping],
) -> list[PlayerMatchMinutes]:
    """Compute one :class:`PlayerMatchMinutes` row per player in the squads."""
    match_id = int(match_id)
    events = list(events)
    end_of_match = match_end_seconds(events)
    substituted_out = permanent_substitution_times(events)
    substituted_in = substitution_on_times(events)
    rows: list[PlayerMatchMinutes] = []

    for team in lineups:
        team_id = int(team["team_id"])
        team_name = str(team.get("team_name", ""))
        for player in team.get("lineup", []):
            player_id = int(player["player_id"])
            player_name = str(player.get("player_name", ""))
            positions = player.get("positions") or []
            started = any(position.get("start_reason") == "Starting XI" for position in positions)
            intervals: list[tuple[int, int, int]] = []
            in_time = substituted_in.get(player_id)
            out_time = substituted_out.get(player_id)
            for position in positions:
                start = parse_clock(position.get("from"))
                if start is None:
                    raise MinutesError(
                        f"match {match_id}, player {player_id}: interval has no start clock"
                    )
                end = parse_clock(position.get("to"))
                if end is None:
                    end = end_of_match
                # Known data bug: 24 intervals in 7 women's matches are reversed.
                # Swapping is the only interpretation that keeps the player on the
                # pitch for the rest of the match instead of rejecting the file.
                if end < start:
                    start, end = end, start
                if in_time is not None:
                    start = max(start, in_time)
                if out_time is not None:
                    if start >= out_time:
                        continue
                    end = min(end, out_time)
                start = max(0, start)
                end = min(end, end_of_match)
                if end > start:
                    intervals.append((start, end, int(position["position_id"])))

            total_seconds = 0
            position_seconds: dict[int, int] = {}
            covered_until = 0
            for start, end, position_id in sorted(intervals):
                if end <= covered_until:
                    continue
                duration = end - max(start, covered_until)
                if duration <= 0:
                    continue
                total_seconds += duration
                position_seconds[position_id] = position_seconds.get(position_id, 0) + duration
                covered_until = end

            rows.append(
                PlayerMatchMinutes(
                    match_id=match_id,
                    team_id=team_id,
                    team_name=team_name,
                    player_id=player_id,
                    player_name=player_name,
                    seconds=total_seconds,
                    started=started,
                    position_seconds=position_seconds,
                )
            )

    return sorted(rows, key=lambda row: (row.team_id, row.player_id))


def load_match_minutes(raw_dir: str | Path, match_id: int | str) -> list[PlayerMatchMinutes]:
    """Read one match's lineup and event files and return its minutes rows."""
    base = Path(raw_dir) / "data"
    match_id = int(match_id)
    lineups = json.loads((base / "lineups" / f"{match_id}.json").read_text(encoding="utf-8"))
    events = json.loads((base / "events" / f"{match_id}.json").read_text(encoding="utf-8"))
    return compute_player_minutes(match_id, lineups, events)
