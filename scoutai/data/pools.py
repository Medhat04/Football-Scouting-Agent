"""Pool definitions: which competition-seasons the product is allowed to use.

A *pool* is a closed set of competition-seasons that share a population,
a period and a gender. Rankings, percentiles and report comparisons are
always computed inside one pool; a men's 2015/16 player is never compared
with a women's 2023/24 player.

The pools live in ``configs/pools.yaml`` so that the scope is reviewable
without reading code. This module only loads and validates that file.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_POOLS_PATH = PROJECT_ROOT / "configs" / "pools.yaml"

VALID_GENDERS = frozenset({"male", "female"})


class PoolConfigError(ValueError):
    """Raised when the pool configuration is missing, incomplete or ambiguous."""


@dataclass(frozen=True)
class Competition:
    """One StatsBomb competition-season inside a pool."""

    competition_id: int
    season_id: int
    competition_name: str
    season_name: str

    @property
    def key(self) -> tuple[int, int]:
        """StatsBomb identity of the competition-season."""
        return (self.competition_id, self.season_id)

    def __str__(self) -> str:
        return f"{self.competition_name} {self.season_name} ({self.competition_id}/{self.season_id})"


@dataclass(frozen=True)
class Pool:
    """A closed population that all comparisons are restricted to."""

    name: str
    label: str
    gender: str
    competitions: tuple[Competition, ...]

    @property
    def keys(self) -> frozenset[tuple[int, int]]:
        return frozenset(competition.key for competition in self.competitions)

    def contains(self, competition_id: int, season_id: int) -> bool:
        """True when this competition-season belongs to this pool."""
        return (int(competition_id), int(season_id)) in self.keys


@dataclass(frozen=True)
class PoolSet:
    """All configured pools plus the shared eligibility rules."""

    min_minutes: int
    pools: Mapping[str, Pool]

    def pool(self, name: str) -> Pool:
        try:
            return self.pools[name]
        except KeyError:
            known = ", ".join(sorted(self.pools))
            raise PoolConfigError(f"unknown pool {name!r}; configured pools: {known}") from None

    def pool_for(self, competition_id: int, season_id: int) -> str | None:
        """Name of the pool owning this competition-season, or None if out of scope."""
        key = (int(competition_id), int(season_id))
        for name, pool in self.pools.items():
            if key in pool.keys:
                return name
        return None

    @property
    def match_keys(self) -> frozenset[tuple[int, int]]:
        """Every in-scope competition-season, across all pools."""
        return frozenset(key for pool in self.pools.values() for key in pool.keys)


def _require_int(mapping: Mapping[str, Any], field: str, where: str) -> int:
    value = mapping.get(field)
    if isinstance(value, bool) or not isinstance(value, int):
        raise PoolConfigError(f"{where}: {field!r} must be an integer, got {value!r}")
    return value


def _require_str(mapping: Mapping[str, Any], field: str, where: str) -> str:
    value = mapping.get(field)
    if not isinstance(value, str) or not value.strip():
        raise PoolConfigError(f"{where}: {field!r} must be a non-empty string, got {value!r}")
    return value.strip()


def _load_competition(entry: Mapping[str, Any], where: str) -> Competition:
    return Competition(
        competition_id=_require_int(entry, "competition_id", where),
        season_id=_require_int(entry, "season_id", where),
        competition_name=_require_str(entry, "competition_name", where),
        season_name=_require_str(entry, "season_name", where),
    )


def _load_pool(name: str, spec: Mapping[str, Any]) -> Pool:
    if not isinstance(spec, Mapping):
        raise PoolConfigError(f"pools.{name} must be a mapping, got {type(spec).__name__}")

    gender = _require_str(spec, "gender", f"pools.{name}")
    if gender not in VALID_GENDERS:
        raise PoolConfigError(f"pools.{name}: gender must be one of {sorted(VALID_GENDERS)}, got {gender!r}")

    entries = spec.get("competitions")
    if not isinstance(entries, list) or not entries:
        raise PoolConfigError(f"pools.{name}: 'competitions' must be a non-empty list")

    competitions = tuple(
        _load_competition(entry, f"pools.{name}.competitions[{index}]")
        for index, entry in enumerate(entries)
    )
    return Pool(
        name=name,
        label=_require_str(spec, "label", f"pools.{name}"),
        gender=gender,
        competitions=competitions,
    )


def load_pools(path: str | Path | None = None) -> PoolSet:
    """Load and validate the pool configuration.

    Validation is intentionally strict: a duplicated competition-season, a
    non-integer id or an unknown gender must fail loudly, because a wrong
    scope silently corrupts every downstream ranking.
    """
    config_path = Path(path) if path is not None else DEFAULT_POOLS_PATH
    if not config_path.is_file():
        raise PoolConfigError(f"pool config not found: {config_path}")

    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping):
        raise PoolConfigError(f"{config_path}: top level must be a mapping")

    min_minutes = _require_int(raw, "min_minutes", str(config_path.name))
    if min_minutes <= 0:
        raise PoolConfigError(f"{config_path.name}: min_minutes must be positive, got {min_minutes}")

    pools_raw = raw.get("pools")
    if not isinstance(pools_raw, Mapping) or not pools_raw:
        raise PoolConfigError(f"{config_path.name}: 'pools' must be a non-empty mapping")

    pools: dict[str, Pool] = {}
    owner: dict[tuple[int, int], str] = {}
    for name, spec in pools_raw.items():
        if not isinstance(name, str) or not name.strip():
            raise PoolConfigError(f"{config_path.name}: pool names must be non-empty strings")
        pool = _load_pool(name, spec)
        for key in pool.keys:
            if key in owner:
                raise PoolConfigError(
                    f"competition-season {key} is declared in both {owner[key]!r} and {name!r}; "
                    "a competition-season may belong to one pool only"
                )
            owner[key] = name
        pools[name] = pool

    return PoolSet(min_minutes=min_minutes, pools=pools)
