"""Feature construction: minutes, event aggregation and per-90 metrics."""

from scoutai.features.minutes import (
    MinutesError,
    PlayerMatchMinutes,
    compute_player_minutes,
    load_match_minutes,
    match_end_seconds,
    parse_clock,
    permanent_substitution_times,
    substitution_on_times,
)
from scoutai.features.player_match import (
    METRIC_COLUMNS,
    PLAYER_MATCH_COLUMNS,
    MatchInfo,
    PlayerMatchError,
    aggregate_events,
    build_player_match_rows,
    empty_metrics,
    load_match_catalog,
    write_player_match_csv,
)
from scoutai.features.player_season import (
    PER90_COLUMNS,
    PLAYER_SEASON_COLUMNS,
    PlayerSeasonError,
    build_player_season_rows,
    load_player_identity,
    write_player_season_csv,
)

__all__ = [
    "METRIC_COLUMNS",
    "PER90_COLUMNS",
    "PLAYER_MATCH_COLUMNS",
    "PLAYER_SEASON_COLUMNS",
    "MatchInfo",
    "MinutesError",
    "PlayerMatchError",
    "PlayerMatchMinutes",
    "PlayerSeasonError",
    "aggregate_events",
    "build_player_match_rows",
    "build_player_season_rows",
    "compute_player_minutes",
    "empty_metrics",
    "load_match_catalog",
    "load_match_minutes",
    "load_player_identity",
    "match_end_seconds",
    "parse_clock",
    "permanent_substitution_times",
    "substitution_on_times",
    "write_player_match_csv",
    "write_player_season_csv",
]
