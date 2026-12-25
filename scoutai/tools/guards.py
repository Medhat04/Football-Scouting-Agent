"""Guardrails enforced before any tool returns data.

These are the product rules the LLM cannot be trusted to remember:
one pool at a time, one role at a time, the 900-minute eligibility floor,
and the minimum group size for showing a "top N" list.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from scoutai.tools.context import ToolContext, ToolError, as_bool, as_float, as_int, as_text


def require_pool(context: ToolContext, pool: Any) -> str:
    """A pool is mandatory on every tool; cross-pool queries are impossible by construction."""
    if not isinstance(pool, str) or not pool.strip():
        raise ToolError("invalid_argument", "pool is required; never query across pools")
    try:
        context.pool_set.pool(pool.strip())
    except ValueError as error:
        raise ToolError("invalid_pool", str(error)) from None
    return pool.strip()


def require_role(context: ToolContext, role: Any) -> str:
    if not isinstance(role, str) or role.strip() not in context.roles.roles:
        known = ", ".join(sorted(context.roles.roles))
        raise ToolError("invalid_role", f"unknown role {role!r}; configured roles: {known}")
    return role.strip()


def require_same_pool(rows: Sequence[Mapping[str, Any]], pool: str) -> None:
    pools = {as_text(row.get("pool")) for row in rows}
    if pools != {pool}:
        raise ToolError("cross_pool_comparison", f"cannot compare players across pools: {sorted(pools)}")


def require_same_role(rows: Sequence[Mapping[str, Any]]) -> str:
    roles = {as_text(row.get("primary_role")) or as_text(row.get("role")) for row in rows}
    if len(roles) != 1 or "" in roles:
        raise ToolError("cross_role_comparison", f"cannot compare players across roles: {sorted(roles)}")
    return next(iter(roles))


def require_ranked(rows: Sequence[Mapping[str, Any]], min_minutes: int) -> None:
    """Reject comparisons involving players below the eligibility floor."""
    unranked = [
        {
            "player_id": as_int(row.get("player_id")),
            "minutes": as_float(row.get("minutes")),
        }
        for row in rows
        if as_bool(row.get("min_minutes_met")) is False
    ]
    if unranked:
        raise ToolError(
            "not_ranked",
            f"player(s) below the {min_minutes}-minute threshold have no rank or score: {unranked}",
            {"min_minutes": min_minutes, "players": unranked},
        )


def require_display_allowed(ranking_rows: Sequence[Mapping[str, Any]], min_group_size: int) -> None:
    """Suppress top-N output for small groups."""
    if not ranking_rows:
        return
    allowed = all(as_bool(row.get("display_top_allowed")) is True for row in ranking_rows)
    if not allowed:
        raise ToolError(
            "display_not_allowed",
            f"group size {len(ranking_rows)} is below the minimum {min_group_size}; "
            "top-N display is suppressed",
            {"group_size": len(ranking_rows), "min_group_size_for_display": min_group_size},
        )


def minutes_threshold_context(context: ToolContext, row: Mapping[str, Any]) -> dict[str, Any]:
    """Eligibility context for one player; never turns into a score."""
    minutes = as_float(row.get("minutes"))
    gap = round(max(0.0, context.min_minutes - (minutes or 0.0)), 2)
    met = as_bool(row.get("min_minutes_met")) is True
    return {
        "min_minutes_met": met,
        "minutes_to_threshold": 0.0 if met else gap,
        "near_minutes_threshold": (not met) and 0 < gap <= context.near_minutes_band,
    }


def age_context(row: Mapping[str, Any]) -> dict[str, Any]:
    """Age is context only; unknown stays unknown and is never inferred."""
    age = as_int(row.get("age_at_season_start"))
    confidence = as_text(row.get("age_confidence")) or "unknown"
    dob = as_text(row.get("dob")) or None
    return {
        "dob": dob,
        "age_at_season_start": age,
        "age_confidence": confidence,
        "age_verified": as_bool(row.get("age_verified")),
        "age_unknown": age is None,
    }
