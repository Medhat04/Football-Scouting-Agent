"""Deterministic tools over the finished scouting tables.

Every tool returns a JSON-serialisable dict. Every number in that dict is
copied (or, for ``compare_players`` deltas, subtracted) from a column of
``player_season.csv`` or ``ranking.csv``. No tool computes a percentile,
a score or a rank, and no tool invents an age.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

from scoutai.tools.context import ToolContext, ToolError, as_bool, as_float, as_int, as_text
from scoutai.tools.guards import (
    age_context,
    minutes_threshold_context,
    require_display_allowed,
    require_pool,
    require_ranked,
    require_role,
    require_same_pool,
    require_same_role,
)

GUARDRAILS = {
    "rank_role": ["single_pool", "single_role", "display_top_allowed", "no_age_in_score"],
    "search_players": ["single_pool", "age_context_only", "no_cross_pool_queries"],
    "compare_players": ["single_pool", "single_role", "min_minutes_met", "no_age_in_score", "table_values_only"],
    "get_player_profile": ["single_pool", "age_context_only", "no_age_guessing"],
}

TOOL_CONTRACTS: dict[str, dict[str, Any]] = {
    "rank_role": {
        "description": "Top players inside one (pool, role) group, from ranking.csv only.",
        "required": ["pool", "role"],
        "optional": {"top_n": 10},
        "refuses": ["invalid_pool", "invalid_role", "display_not_allowed"],
    },
    "search_players": {
        "description": "Find players inside one pool, including below-threshold players marked unranked.",
        "required": ["pool"],
        "optional": {"name": None, "team": None, "role": None, "age_min": None, "age_max": None, "limit": 25},
        "refuses": ["invalid_pool", "invalid_role", "invalid_argument"],
    },
    "compare_players": {
        "description": "Side-by-side comparison of 2-5 eligible players from the same (pool, primary_role).",
        "required": ["pool", "player_ids"],
        "optional": {"role": None},
        "refuses": ["invalid_pool", "cross_pool_comparison", "cross_role_comparison", "not_ranked", "unknown_player"],
    },
    "get_player_profile": {
        "description": "One player's season context, per-90 numbers and rank (if eligible) inside one pool.",
        "required": ["pool", "player_id"],
        "optional": {},
        "refuses": ["invalid_pool", "unknown_player"],
    },
}


def _prefix_numbers(row: Mapping[str, Any], prefix: str) -> dict[str, float | None]:
    return {key: as_float(value) for key, value in sorted(row.items()) if key.startswith(prefix)}


def _ranking_metrics(row: Mapping[str, Any]) -> dict[str, float]:
    """Only the percentiles and contributions configured for this role."""
    result: dict[str, float] = {}
    for key, value in sorted(row.items()):
        if key.startswith(("pct_", "contribution_")):
            parsed = as_float(value)
            if parsed is not None:
                result[key] = parsed
    return result


def _result(tool: str, pool: str, context: ToolContext, **payload: Any) -> dict[str, Any]:
    return {
        "tool": tool,
        "pool": pool,
        "pool_label": context.pool_set.pool(pool).label,
        "guardrails": list(GUARDRAILS[tool]),
        "source": dict(context.sources),
        **payload,
    }


def rank_role(context: ToolContext, pool: str, role: str, top_n: int = 10) -> dict[str, Any]:
    """Return the top ``top_n`` players of one (pool, role) group."""
    pool = require_pool(context, pool)
    role = require_role(context, role)
    if isinstance(top_n, bool) or not isinstance(top_n, int) or not 1 <= top_n <= 50:
        raise ToolError("invalid_argument", "top_n must be an integer between 1 and 50")

    group = context.ranking_rows_for(pool, role)
    if not group:
        raise ToolError("not_ranked", f"no ranked players in pool {pool!r} for role {role!r}")
    require_display_allowed(group, context.min_group_size_for_display)

    group.sort(key=lambda row: (as_int(row.get("rank")) or 10**9, as_int(row.get("player_id")) or 0))
    shown = group[:top_n]
    players = [
        {
            "player_id": as_int(row.get("player_id")),
            "player_name": as_text(row.get("player_name")),
            "team": as_text(row.get("team")),
            "rank": as_int(row.get("rank")),
            "score": as_float(row.get("score")),
            "matches": as_int(row.get("matches")),
            "starts": as_int(row.get("starts")),
            "minutes": as_float(row.get("minutes")),
            "age": age_context(row),
            **_ranking_metrics(row),
        }
        for row in shown
    ]
    return _result(
        "rank_role",
        pool,
        context,
        role=role,
        role_label=context.roles.roles[role].label,
        group_size=len(group),
        sample_sufficient=all(as_bool(row.get("sample_sufficient")) is True for row in group),
        display_top_allowed=True,
        top_n=len(players),
        warnings=[],
        players=players,
    )


def search_players(
    context: ToolContext,
    pool: str,
    *,
    name: str | None = None,
    team: str | None = None,
    role: str | None = None,
    age_min: int | None = None,
    age_max: int | None = None,
    limit: int = 25,
) -> dict[str, Any]:
    """Search one pool; below-threshold players are returned as unranked, not silently dropped."""
    pool = require_pool(context, pool)
    role = require_role(context, role) if role is not None else None
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ToolError("invalid_argument", "limit must be an integer between 1 and 100")

    for label, value in (("age_min", age_min), ("age_max", age_max)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > 100):
            raise ToolError("invalid_argument", f"{label} must be an integer between 0 and 100")
    if age_min is not None and age_max is not None and age_min > age_max:
        raise ToolError("invalid_argument", "age_min cannot be greater than age_max")

    name_q = name.strip().casefold() if isinstance(name, str) and name.strip() else None
    team_q = team.strip().casefold() if isinstance(team, str) and team.strip() else None
    age_filter = age_min is not None or age_max is not None

    rows = context.season_rows_for(pool)
    excluded_unknown_age = 0
    filtered: list[dict[str, str]] = []
    for row in rows:
        if name_q is not None and name_q not in as_text(row.get("player_name")).casefold():
            continue
        if team_q is not None and team_q not in (
            as_text(row.get("team")).casefold() + " " + as_text(row.get("teams")).casefold()
        ):
            continue
        if role is not None:
            primary = as_text(row.get("primary_role"))
            secondary = {part.strip() for part in as_text(row.get("secondary_roles")).split("|")}
            if role != primary and role not in secondary:
                continue
        if age_filter:
            age = as_int(row.get("age_at_season_start"))
            if age is None:
                excluded_unknown_age += 1
                continue
            if age_min is not None and age < age_min:
                continue
            if age_max is not None and age > age_max:
                continue
        filtered.append(row)

    filtered.sort(key=lambda row: (-(as_float(row.get("minutes")) or 0.0), as_int(row.get("player_id")) or 0))
    shown = filtered[:limit]
    ranking_index = context.ranking_by_key()

    players: list[dict[str, Any]] = []
    below_threshold = 0
    near_threshold = 0
    unknown_age = 0
    for row in shown:
        age = age_context(row)
        threshold = minutes_threshold_context(context, row)
        if not threshold["min_minutes_met"]:
            below_threshold += 1
        if threshold["near_minutes_threshold"]:
            near_threshold += 1
        if age["age_unknown"]:
            unknown_age += 1
        key = (pool, as_text(row.get("primary_role")), as_int(row.get("player_id")))
        ranked = ranking_index.get(key)
        players.append(
            {
                "player_id": as_int(row.get("player_id")),
                "player_name": as_text(row.get("player_name")),
                "team": as_text(row.get("team")),
                "primary_role": as_text(row.get("primary_role")),
                "secondary_roles": as_text(row.get("secondary_roles")),
                "matches": as_int(row.get("matches")),
                "starts": as_int(row.get("starts")),
                "minutes": as_float(row.get("minutes")),
                **threshold,
                "age": age,
                "ranking": (
                    {
                        "rank": as_int(ranked.get("rank")),
                        "score": as_float(ranked.get("score")),
                        "group_size": as_int(ranked.get("group_size")),
                        "display_top_allowed": as_bool(ranked.get("display_top_allowed")),
                    }
                    if ranked is not None
                    else None
                ),
            }
        )

    warnings: list[str] = []
    if below_threshold:
        warnings.append(
            f"{below_threshold} returned player(s) are below the {context.min_minutes}-minute "
            "threshold and are not ranked"
        )
    if near_threshold:
        warnings.append(
            f"{near_threshold} returned player(s) are within {context.near_minutes_band} minutes "
            "of the eligibility threshold"
        )
    if excluded_unknown_age:
        warnings.append(f"{excluded_unknown_age} player(s) with unknown age were excluded by the age filter")
    if unknown_age and not age_filter:
        warnings.append(f"{unknown_age} returned player(s) have unknown age; do not infer it")

    return _result(
        "search_players",
        pool,
        context,
        filters={
            "name": name_q,
            "team": team_q,
            "role": role,
            "age_min": age_min,
            "age_max": age_max,
        },
        total_matches=len(filtered),
        returned=len(players),
        limit=limit,
        warnings=warnings,
        players=players,
    )


def compare_players(
    context: ToolContext,
    pool: str,
    player_ids: Sequence[int],
    *,
    role: str | None = None,
) -> dict[str, Any]:
    """Compare eligible players from one (pool, primary_role) using table values only."""
    pool = require_pool(context, pool)
    role = require_role(context, role) if role is not None else None
    if not isinstance(player_ids, (list, tuple)) or not 2 <= len(player_ids) <= 5:
        raise ToolError("invalid_argument", "player_ids must be a list of 2 to 5 integer player ids")
    parsed_ids: list[int] = []
    for player_id in player_ids:
        if isinstance(player_id, bool) or not isinstance(player_id, int):
            raise ToolError("invalid_argument", f"invalid player_id {player_id!r}; use integer StatsBomb ids")
        parsed_ids.append(player_id)
    if len(set(parsed_ids)) != len(parsed_ids):
        raise ToolError("invalid_argument", "player_ids must not contain duplicates")

    season_index = {(as_text(row.get("pool")), as_int(row.get("player_id"))): row for row in context.season_rows}
    season_rows = []
    for player_id in parsed_ids:
        row = season_index.get((pool, player_id))
        if row is None:
            other_pools = sorted(
                {row_pool for (row_pool, row_id) in season_index if row_id == player_id and row_pool != pool}
            )
            if other_pools:
                raise ToolError(
                    "cross_pool_comparison",
                    f"player_id {player_id} belongs to {other_pools}, not {pool!r}; never compare across pools",
                    {"player_id": player_id, "pool": pool, "other_pools": other_pools},
                )
            raise ToolError(
                "unknown_player",
                f"player_id {player_id} is not present in pool {pool!r}; never look in another pool",
                {"player_id": player_id, "pool": pool},
            )
        season_rows.append(row)

    require_same_pool(season_rows, pool)
    actual_role = require_same_role(season_rows)
    if role is not None and role != actual_role:
        raise ToolError(
            "cross_role_comparison",
            f"requested role {role!r} does not match the players' primary role {actual_role!r}",
        )
    require_ranked(season_rows, context.min_minutes)

    ranking_index = context.ranking_by_key()
    ranked_rows = []
    for row in season_rows:
        key = (pool, actual_role, as_int(row.get("player_id")))
        ranked = ranking_index.get(key)
        if ranked is None:
            raise ToolError("not_ranked", f"no ranking row for player_id {key[2]} in pool {pool!r}, role {actual_role!r}")
        ranked_rows.append(ranked)

    players = [
        {
            "player_id": as_int(season.get("player_id")),
            "player_name": as_text(season.get("player_name")),
            "team": as_text(season.get("team")),
            "rank": as_int(ranked.get("rank")),
            "score": as_float(ranked.get("score")),
            "matches": as_int(season.get("matches")),
            "starts": as_int(season.get("starts")),
            "minutes": as_float(season.get("minutes")),
            "age": age_context(season),
            "per90": _prefix_numbers(season, "per90_"),
            **_ranking_metrics(ranked),
        }
        for season, ranked in zip(season_rows, ranked_rows)
    ]

    payload: dict[str, Any] = {
        "role": actual_role,
        "role_label": context.roles.roles[actual_role].label,
        "group_size": as_int(ranked_rows[0].get("group_size")),
        "display_top_allowed": all(as_bool(row.get("display_top_allowed")) is True for row in ranked_rows),
        "warnings": [],
        "players": players,
    }
    if len(players) == 2:
        first, second = players
        deltas: dict[str, float | None] = {
            "rank": (
                None if first["rank"] is None or second["rank"] is None else float(first["rank"] - second["rank"])
            ),
            "score": (
                None if first["score"] is None or second["score"] is None else round(first["score"] - second["score"], 4)
            ),
            "minutes": (
                None
                if first["minutes"] is None or second["minutes"] is None
                else round(first["minutes"] - second["minutes"], 2)
            ),
        }
        for metric in sorted(first["per90"]):
            a, b = first["per90"][metric], second["per90"][metric]
            deltas[metric] = None if a is None or b is None else round(a - b, 4)
        payload["deltas"] = deltas
        payload["deltas_basis"] = "first_minus_second_from_table_values (negative rank delta means first is better)"
    if not payload["display_top_allowed"]:
        payload["warnings"].append(
            f"group size {payload['group_size']} is below {context.min_group_size_for_display}; "
            "top-N lists are suppressed"
        )

    return _result("compare_players", pool, context, **payload)


def get_player_profile(context: ToolContext, pool: str, player_id: int) -> dict[str, Any]:
    """One player's season context, per-90 numbers and rank (if eligible) inside one pool."""
    pool = require_pool(context, pool)
    if isinstance(player_id, bool) or not isinstance(player_id, int):
        raise ToolError("invalid_argument", f"invalid player_id {player_id!r}; use an integer StatsBomb id")

    row = next(
        (
            item
            for item in context.season_rows_for(pool)
            if as_int(item.get("player_id")) == player_id
        ),
        None,
    )
    if row is None:
        raise ToolError(
            "unknown_player",
            f"player_id {player_id} is not present in pool {pool!r}; never look in another pool",
            {"player_id": player_id, "pool": pool},
        )

    threshold = minutes_threshold_context(context, row)
    age = age_context(row)
    ranking = context.ranking_by_key().get((pool, as_text(row.get("primary_role")), player_id))

    try:
        position_seconds = json.loads(as_text(row.get("position_seconds")) or "{}")
    except json.JSONDecodeError:
        raise ToolError("invalid_table", "invalid position_seconds JSON in player_season") from None

    warnings: list[str] = []
    if not threshold["min_minutes_met"]:
        warnings.append(
            f"player is below the {context.min_minutes}-minute threshold ({threshold['minutes_to_threshold']} min short); "
            "no rank or score is assigned"
        )
    elif threshold["near_minutes_threshold"]:
        warnings.append(f"player is within {context.near_minutes_band} minutes of the eligibility threshold")
    if age["age_unknown"]:
        warnings.append("age is unknown; do not infer it from name, nationality or teammates")

    ranking_payload = None
    if ranking is not None:
        ranking_payload = {
            "role": as_text(ranking.get("role")),
            "rank": as_int(ranking.get("rank")),
            "score": as_float(ranking.get("score")),
            "group_size": as_int(ranking.get("group_size")),
            "sample_sufficient": as_bool(ranking.get("sample_sufficient")),
            "display_top_allowed": as_bool(ranking.get("display_top_allowed")),
            **_ranking_metrics(ranking),
        }
        if ranking_payload["display_top_allowed"] is False:
            warnings.append(
                f"group size {ranking_payload['group_size']} is below {context.min_group_size_for_display}; "
                "top-N lists are suppressed"
            )

    return _result(
        "get_player_profile",
        pool,
        context,
        player_id=player_id,
        player_name=as_text(row.get("player_name")),
        team=as_text(row.get("team")),
        teams=as_text(row.get("teams")),
        competitions=as_text(row.get("competitions")),
        seasons=as_text(row.get("seasons")),
        matches=as_int(row.get("matches")),
        starts=as_int(row.get("starts")),
        minutes=as_float(row.get("minutes")),
        played=as_bool(row.get("played")),
        **threshold,
        primary_position_id=as_int(row.get("primary_position_id")),
        primary_role=as_text(row.get("primary_role")),
        secondary_position_ids=as_text(row.get("secondary_position_ids")),
        secondary_roles=as_text(row.get("secondary_roles")),
        position_seconds=position_seconds,
        age=age,
        per90=_prefix_numbers(row, "per90_"),
        ranking=ranking_payload,
        data_versions=as_text(row.get("data_versions")),
        warnings=warnings,
    )
