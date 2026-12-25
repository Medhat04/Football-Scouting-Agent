"""Load the finished tables and expose the context every tool needs.

Tools read only ``player_season.csv`` and ``ranking.csv`` plus the frozen
config files. They never open raw event files and never recompute a score:
every number a tool returns is copied from a validated table column.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scoutai.data.pools import DEFAULT_POOLS_PATH, PoolSet, load_pools
from scoutai.data.roles import DEFAULT_ROLES_PATH, RoleSet, load_roles
from scoutai.ranking.scoring import DEFAULT_RANKING_PATH, RankingConfig, load_ranking_config

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SEASON_PATH = PROJECT_ROOT / "data" / "processed" / "player_season.csv"
DEFAULT_RANKING_CSV_PATH = PROJECT_ROOT / "data" / "processed" / "ranking.csv"

# A player below the threshold but within this band gets an explicit warning.
DEFAULT_NEAR_MINUTES_BAND = 200

SEASON_REQUIRED_COLUMNS = (
    "player_id",
    "player_name",
    "pool",
    "team",
    "teams",
    "matches",
    "starts",
    "minutes",
    "played",
    "min_minutes_met",
    "primary_position_id",
    "primary_role",
    "dob",
    "age_at_season_start",
    "age_confidence",
    "age_verified",
)
RANKING_REQUIRED_COLUMNS = (
    "pool",
    "role",
    "rank",
    "player_id",
    "player_name",
    "team",
    "matches",
    "starts",
    "minutes",
    "score",
    "group_size",
    "sample_sufficient",
    "display_top_allowed",
)


class ToolError(ValueError):
    """A refused tool call, with a stable code for the API and the agent."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {"error": {"code": self.code, "message": self.message, "details": self.details}}


def read_csv_rows(path: str | Path, required_columns: tuple[str, ...], label: str) -> list[dict[str, str]]:
    """Read a processed CSV strictly, checking required columns and key uniqueness."""
    csv_path = Path(path)
    if not csv_path.is_file():
        raise ToolError("missing_source", f"{label} table not found: {csv_path}; run `make data` first")
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = tuple(reader.fieldnames or ())
        missing = [column for column in required_columns if column not in columns]
        if missing:
            raise ToolError("invalid_table", f"{label} is missing required columns: {', '.join(missing)}")
        rows = [dict(row) for row in reader]
    return rows


def as_int(value: Any) -> int | None:
    """Parse an integer cell, returning None for empty or unknown values."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ToolError("invalid_table", f"expected integer, got boolean {value!r}")
    if isinstance(value, int):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        raise ToolError("invalid_table", f"expected integer, got {value!r}") from None


def as_float(value: Any) -> float | None:
    """Parse a finite float cell, returning None for empty values."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ToolError("invalid_table", f"expected number, got boolean {value!r}")
    if isinstance(value, (int, float)):
        result = float(value)
    else:
        text = str(value).strip()
        if not text:
            return None
        try:
            result = float(text)
        except ValueError:
            raise ToolError("invalid_table", f"expected number, got {value!r}") from None
    if not math.isfinite(result):
        raise ToolError("invalid_table", f"non-finite number {value!r}")
    return result


def as_bool(value: Any) -> bool | None:
    """Parse the lowercase ranking flags and the titlecase season flags."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "false"}:
        return text == "true"
    if not text:
        return None
    raise ToolError("invalid_table", f"expected boolean, got {value!r}")


def as_text(value: Any) -> str:
    """Return a clean string cell; empty cells stay empty (never guessed)."""
    return "" if value is None else str(value).strip()


@dataclass(frozen=True)
class ToolContext:
    """Everything a tool is allowed to read, loaded once."""

    season_rows: list[dict[str, str]]
    ranking_rows: list[dict[str, str]]
    pool_set: PoolSet
    roles: RoleSet
    ranking_config: RankingConfig
    near_minutes_band: int = DEFAULT_NEAR_MINUTES_BAND
    sources: dict[str, str] = field(default_factory=dict)

    @property
    def min_minutes(self) -> int:
        return self.pool_set.min_minutes

    @property
    def min_group_size_for_display(self) -> int:
        return self.ranking_config.min_group_size_for_display

    def season_rows_for(self, pool: str) -> list[dict[str, str]]:
        return [row for row in self.season_rows if as_text(row.get("pool")) == pool]

    def ranking_rows_for(self, pool: str, role: str | None = None) -> list[dict[str, str]]:
        return [
            row
            for row in self.ranking_rows
            if as_text(row.get("pool")) == pool and (role is None or as_text(row.get("role")) == role)
        ]

    def ranking_by_key(self) -> dict[tuple[str, str, int], dict[str, str]]:
        """Index ranking rows by ``(pool, role, player_id)``."""
        index: dict[tuple[str, str, int], dict[str, str]] = {}
        for row in self.ranking_rows:
            key = (as_text(row.get("pool")), as_text(row.get("role")), as_int(row.get("player_id")))
            if key in index:
                raise ToolError("invalid_table", f"duplicate ranking key {key}")
            index[key] = row
        return index

    @classmethod
    def from_paths(
        cls,
        *,
        season_csv: str | Path | None = None,
        ranking_csv: str | Path | None = None,
        pools_yaml: str | Path | None = None,
        roles_yaml: str | Path | None = None,
        weights_yaml: str | Path | None = None,
        near_minutes_band: int = DEFAULT_NEAR_MINUTES_BAND,
    ) -> ToolContext:
        """Load the processed tables and frozen configs from explicit paths."""
        if isinstance(near_minutes_band, bool) or not isinstance(near_minutes_band, int) or near_minutes_band < 0:
            raise ToolError("invalid_argument", "near_minutes_band must be a non-negative integer")

        season_path = Path(season_csv) if season_csv is not None else DEFAULT_SEASON_PATH
        ranking_path = Path(ranking_csv) if ranking_csv is not None else DEFAULT_RANKING_CSV_PATH
        pools_path = Path(pools_yaml) if pools_yaml is not None else DEFAULT_POOLS_PATH
        roles_path = Path(roles_yaml) if roles_yaml is not None else DEFAULT_ROLES_PATH
        weights_path = Path(weights_yaml) if weights_yaml is not None else DEFAULT_RANKING_PATH

        season_rows = read_csv_rows(season_path, SEASON_REQUIRED_COLUMNS, "player_season")
        ranking_rows = read_csv_rows(ranking_path, RANKING_REQUIRED_COLUMNS, "ranking")

        seen: set[tuple[int, str]] = set()
        for row in season_rows:
            key = (as_int(row.get("player_id")), as_text(row.get("pool")))
            if key[0] is None or not key[1]:
                raise ToolError("invalid_table", "player_season row has no player_id or pool")
            if key in seen:
                raise ToolError("invalid_table", f"duplicate player_season key {key}")
            seen.add(key)

        seen_rankings: set[tuple[str, str, int]] = set()
        for row in ranking_rows:
            key = (as_text(row.get("pool")), as_text(row.get("role")), as_int(row.get("player_id")))
            if not key[0] or not key[1] or key[2] is None or key in seen_rankings:
                raise ToolError("invalid_table", f"invalid or duplicate ranking key {key}")
            seen_rankings.add(key)

        pool_set = load_pools(pools_path)
        roles = load_roles(roles_path)
        config = load_ranking_config(weights_path, roles=roles)

        return cls(
            season_rows=season_rows,
            ranking_rows=ranking_rows,
            pool_set=pool_set,
            roles=roles,
            ranking_config=config,
            near_minutes_band=near_minutes_band,
            sources={
                "player_season": str(season_path),
                "ranking": str(ranking_path),
                "pools": str(pools_path),
                "roles": str(roles_path),
                "weights": str(weights_path),
            },
        )
