"""Deterministic, role-aware ranking.

The score is a weighted mean of percentiles. A percentile is always computed
inside one ``(pool, primary_role)`` group, among players who reached the
900-minute threshold. Nothing about age, name, nationality or team enters the
score; those fields are carried into the output only as context for a report.
"""

from __future__ import annotations

import csv
import math
from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import yaml

from scoutai.data.roles import RoleSet
from scoutai.features.player_match import METRIC_COLUMNS

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RANKING_PATH = PROJECT_ROOT / "configs" / "ranking" / "weights.yaml"


class RankingConfigError(ValueError):
    """Raised when the ranking config or its input rows cannot be trusted."""


@dataclass(frozen=True)
class MetricRule:
    name: str
    column: str
    direction: str
    weight: float


@dataclass(frozen=True)
class RankingConfig:
    version: int
    method: str
    metrics_by_role: Mapping[str, tuple[MetricRule, ...]]
    percentile_columns: tuple[str, ...]
    contribution_columns: tuple[str, ...]
    min_group_size_for_display: int

    def with_overrides(self, overrides: Mapping[str, Mapping[str, float]]) -> RankingConfig:
        """Return a copy with per-role metric weight overrides applied."""
        updated: dict[str, tuple[MetricRule, ...]] = {}
        for role, rules in self.metrics_by_role.items():
            role_overrides = overrides.get(role, {})
            if not isinstance(role_overrides, Mapping):
                raise RankingConfigError(f"weight_overrides.{role} must be a mapping")
            known = {rule.name for rule in rules}
            for name in role_overrides:
                if name not in known:
                    raise RankingConfigError(f"weight_overrides.{role}: metric {name!r} is not used by this role")
            updated[role] = tuple(
                replace(
                    rule,
                    weight=_require_positive_number(
                        role_overrides[rule.name], f"weight_overrides.{role}.{rule.name}"
                    ),
                )
                if rule.name in role_overrides
                else rule
                for rule in rules
            )
        return replace(self, metrics_by_role=updated)


BASE_COLUMNS = (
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
)
CONTEXT_COLUMNS = (
    "dob",
    "age_at_season_start",
    "age_confidence",
    "age_verified",
    "data_versions",
)
RANKING_COLUMNS = BASE_COLUMNS + CONTEXT_COLUMNS


def ranking_columns(config: RankingConfig) -> tuple[str, ...]:
    """Full output schema: base, percentiles, contributions, then age context."""
    return BASE_COLUMNS + config.percentile_columns + config.contribution_columns + CONTEXT_COLUMNS


def _require_positive_number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise RankingConfigError(f"{where} must be a positive finite number, got {value!r}")
    return float(value)


def _require_positive_int(value: Any, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise RankingConfigError(f"{where} must be a positive integer, got {value!r}")
    return value


def load_ranking_config(
    path: str | Path | None = None,
    roles: RoleSet | None = None,
) -> RankingConfig:
    """Load and validate the ranking weights file."""
    config_path = Path(path) if path is not None else DEFAULT_RANKING_PATH
    if not config_path.is_file():
        raise RankingConfigError(f"ranking config not found: {config_path}")

    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping):
        raise RankingConfigError(f"{config_path.name}: top level must be a mapping")

    version = raw.get("version")
    if isinstance(version, bool) or not isinstance(version, int):
        raise RankingConfigError(f"{config_path.name}: version must be an integer")
    if raw.get("method") != "weighted_percentile_mean":
        raise RankingConfigError(f"{config_path.name}: method must be 'weighted_percentile_mean'")
    default_weight = _require_positive_number(raw.get("default_weight"), f"{config_path.name}: default_weight")
    min_group_size = _require_positive_int(
        raw.get("min_group_size_for_display"), f"{config_path.name}: min_group_size_for_display"
    )

    lower = raw.get("lower_is_better", ())
    if not isinstance(lower, (list, tuple)):
        raise RankingConfigError(f"{config_path.name}: lower_is_better must be a list")
    for metric in lower:
        if metric not in METRIC_COLUMNS:
            raise RankingConfigError(f"{config_path.name}: unknown lower_is_better metric {metric!r}")

    metrics_by_role_raw = raw.get("metrics_by_role")
    if not isinstance(metrics_by_role_raw, Mapping) or not metrics_by_role_raw:
        raise RankingConfigError(f"{config_path.name}: metrics_by_role must be a non-empty mapping")

    role_keys = set(roles.roles) if roles is not None else None
    metrics_by_role: dict[str, tuple[MetricRule, ...]] = {}
    used_metrics: set[str] = set()
    for role, names in metrics_by_role_raw.items():
        if not isinstance(role, str) or not role.strip():
            raise RankingConfigError(f"{config_path.name}: role keys must be non-empty strings")
        if role_keys is not None and role not in role_keys:
            raise RankingConfigError(f"{config_path.name}: role {role!r} is not in configs/roles.yaml")
        if not isinstance(names, (list, tuple)) or not names:
            raise RankingConfigError(f"metrics_by_role.{role} must be a non-empty list")
        seen: set[str] = set()
        rules: list[MetricRule] = []
        for name in names:
            if name not in METRIC_COLUMNS:
                raise RankingConfigError(f"metrics_by_role.{role}: unknown metric {name!r}")
            if name in seen:
                raise RankingConfigError(f"metrics_by_role.{role}: metric {name!r} appears twice")
            seen.add(name)
            used_metrics.add(name)
            rules.append(
                MetricRule(
                    name=name,
                    column=f"per90_{name}",
                    direction="lower" if name in lower else "higher",
                    weight=default_weight,
                )
            )
        metrics_by_role[role] = tuple(rules)

    overrides_raw = raw.get("weight_overrides", {})
    if not isinstance(overrides_raw, Mapping):
        raise RankingConfigError(f"{config_path.name}: weight_overrides must be a mapping")
    overrides: dict[str, dict[str, float]] = {}
    for role, entries in overrides_raw.items():
        if role not in metrics_by_role:
            raise RankingConfigError(f"weight_overrides: unknown role {role!r}")
        if not isinstance(entries, Mapping):
            raise RankingConfigError(f"weight_overrides.{role} must be a mapping")
        known = {rule.name for rule in metrics_by_role[role]}
        overrides[role] = {}
        for name, weight in entries.items():
            if name not in known:
                raise RankingConfigError(f"weight_overrides.{role}: metric {name!r} is not used by this role")
            overrides[role][name] = _require_positive_number(weight, f"weight_overrides.{role}.{name}")

    config = RankingConfig(
        version=version,
        method=str(raw["method"]),
        metrics_by_role=metrics_by_role,
        percentile_columns=tuple(f"pct_{name}" for name in sorted(used_metrics)),
        contribution_columns=tuple(f"contribution_{name}" for name in sorted(used_metrics)),
        min_group_size_for_display=min_group_size,
    )
    return config.with_overrides(overrides)


def percentile(sorted_values: Sequence[float], value: float) -> float:
    """Percentile on a 0-100 scale using half credit for ties.

    The result is the share of peers strictly below the value plus half the
    share equal to it. With one peer the midpoint (50) is returned so a
    single-player group is never ranked 0 or 100 by accident.
    """
    count = len(sorted_values)
    if count == 0:
        raise RankingConfigError("cannot compute a percentile without peers")
    if count == 1:
        return 50.0
    if not math.isfinite(value):
        raise RankingConfigError(f"non-finite ranking value: {value!r}")
    below = bisect_left(sorted_values, value)
    equal = bisect_right(sorted_values, value) - below
    return (below + 0.5 * equal) / count * 100


def _as_float(value: Any) -> float:
    if value is None or value == "":
        return 0.0
    return float(value)


def rank_players(
    player_rows: Iterable[Mapping],
    config: RankingConfig,
    roles: RoleSet | None = None,
    min_minutes: int | None = None,
) -> list[dict]:
    """Rank eligible players inside each ``(pool, primary_role)`` group."""
    groups: defaultdict[tuple[str, str], list[Mapping]] = defaultdict(list)
    for row in player_rows:
        if min_minutes is not None and _as_float(row.get("minutes")) < min_minutes:
            continue
        if min_minutes is None and str(row.get("min_minutes_met", "")).lower() != "true":
            continue
        pool = str(row.get("pool", ""))
        role = str(row.get("primary_role", ""))
        if not pool or not role:
            raise RankingConfigError(f"player {row.get('player_id')!r} has no pool or primary_role")
        if role not in config.metrics_by_role:
            raise RankingConfigError(f"role {role!r} has no ranking metric set in configs/ranking/weights.yaml")
        groups[(pool, role)].append(row)

    columns = ranking_columns(config)
    output: list[dict] = []
    for (pool, role), rows in sorted(groups.items()):
        rules = config.metrics_by_role[role]
        sorted_values: dict[str, list[float]] = {}
        for rule in rules:
            values = sorted(_as_float(row.get(rule.column)) for row in rows)
            for value in values:
                if not math.isfinite(value):
                    raise RankingConfigError(f"non-finite value in {rule.column}")
            sorted_values[rule.name] = values

        group_size = len(rows)
        sufficient = group_size >= config.min_group_size_for_display
        scored: list[dict] = []
        for row in rows:
            pcts: dict[str, float] = {}
            weighted: dict[str, float] = {}
            total_weight = 0.0
            weighted_sum = 0.0
            for rule in rules:
                pct = percentile(sorted_values[rule.name], _as_float(row.get(rule.column)))
                if rule.direction == "lower":
                    pct = 100.0 - pct
                pcts[f"pct_{rule.name}"] = round(pct, 4)
                weighted[f"contribution_{rule.name}"] = pct * rule.weight
                weighted_sum += pct * rule.weight
                total_weight += rule.weight
            if total_weight <= 0:
                raise RankingConfigError(f"role {role!r} has zero total weight")
            contributions = {name: round(value / total_weight, 4) for name, value in weighted.items()}
            scored.append(
                {
                    "pool": pool,
                    "role": role,
                    "role_label": roles.roles[role].label if roles is not None and role in roles.roles else role,
                    "player_id": int(row["player_id"]),
                    "player_name": str(row.get("player_name", "")),
                    "team": str(row.get("team", "")),
                    "primary_position_id": str(row.get("primary_position_id", "")),
                    "secondary_roles": str(row.get("secondary_roles", "")),
                    "matches": int(_as_float(row.get("matches"))),
                    "starts": int(_as_float(row.get("starts"))),
                    "minutes": round(_as_float(row.get("minutes")), 2),
                    "score": round(weighted_sum / total_weight, 4),
                    "group_size": group_size,
                    "sample_sufficient": str(sufficient).lower(),
                    "display_top_allowed": str(sufficient).lower(),
                    "dob": str(row.get("dob", "")),
                    "age_at_season_start": str(row.get("age_at_season_start", "")),
                    "age_confidence": str(row.get("age_confidence", "")),
                    "age_verified": str(row.get("age_verified", "")),
                    "data_versions": str(row.get("data_versions", "")),
                    "_pcts": pcts,
                    "_contributions": contributions,
                }
            )

        scored.sort(key=lambda row: (-row["score"], -row["minutes"], row["player_id"]))
        for rank, row in enumerate(scored, start=1):
            record = dict(row)
            record["rank"] = rank
            record.update(record.pop("_pcts"))
            record.update(record.pop("_contributions"))
            output.append({column: record.get(column, "") for column in columns})

    return output


def write_ranking_csv(rows: Iterable[Mapping], path: str | Path, config: RankingConfig) -> int:
    """Write the ranking table atomically; return the row count."""
    columns = ranking_columns(config)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".part")
    count = 0
    with temp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
            count += 1
    temp.replace(path)
    return count


__all__ = [
    "BASE_COLUMNS",
    "CONTEXT_COLUMNS",
    "DEFAULT_RANKING_PATH",
    "RANKING_COLUMNS",
    "MetricRule",
    "RankingConfig",
    "RankingConfigError",
    "load_ranking_config",
    "percentile",
    "rank_players",
    "ranking_columns",
    "write_ranking_csv",
]
