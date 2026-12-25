"""Load and validate the position-to-role map.

Roles are a scope decision, not a model: they live in ``configs/roles.yaml``
so a reviewer can change the grouping without touching code. Every StatsBomb
position id must belong to exactly one role; an unmapped id would either drop
a player from ranking or compare them against the wrong peers, so both are
hard errors.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROLES_PATH = PROJECT_ROOT / "configs" / "roles.yaml"


class RoleConfigError(ValueError):
    """Raised when the role map is missing, overlapping or incomplete."""


@dataclass(frozen=True)
class Role:
    key: str
    label: str
    position_ids: frozenset[int]

    def contains(self, position_id: int) -> bool:
        return int(position_id) in self.position_ids


@dataclass(frozen=True)
class RoleSet:
    version: int
    roles: Mapping[str, Role]
    position_to_role: Mapping[int, str]
    ambiguous_decisions: tuple[Mapping[str, Any], ...]

    def role_for_position(self, position_id: int | str) -> str:
        """Role key owning a StatsBomb position id."""
        try:
            key = int(position_id)
        except (TypeError, ValueError):
            raise RoleConfigError(f"invalid position id {position_id!r}") from None
        if key not in self.position_to_role:
            raise RoleConfigError(f"position id {key} is not assigned to any role in configs/roles.yaml")
        return self.position_to_role[key]

    def roles_for_position_ids(self, position_ids: Iterable[int | str]) -> tuple[str, ...]:
        """Unique role keys in the order the positions were given."""
        result: list[str] = []
        for position_id in position_ids:
            role = self.role_for_position(position_id)
            if role not in result:
                result.append(role)
        return tuple(result)


def load_roles(path: str | Path | None = None) -> RoleSet:
    """Load and strictly validate ``configs/roles.yaml``."""
    config_path = Path(path) if path is not None else DEFAULT_ROLES_PATH
    if not config_path.is_file():
        raise RoleConfigError(f"role config not found: {config_path}")

    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping):
        raise RoleConfigError(f"{config_path.name}: top level must be a mapping")

    version = raw.get("version")
    if isinstance(version, bool) or not isinstance(version, int):
        raise RoleConfigError(f"{config_path.name}: version must be an integer")

    roles_raw = raw.get("roles")
    if not isinstance(roles_raw, Mapping) or not roles_raw:
        raise RoleConfigError(f"{config_path.name}: 'roles' must be a non-empty mapping")

    roles: dict[str, Role] = {}
    owner: dict[int, str] = {}
    for key, spec in roles_raw.items():
        if not isinstance(key, str) or not key.strip():
            raise RoleConfigError(f"{config_path.name}: role keys must be non-empty strings")
        if not isinstance(spec, Mapping):
            raise RoleConfigError(f"roles.{key} must be a mapping")
        label = spec.get("label")
        if not isinstance(label, str) or not label.strip():
            raise RoleConfigError(f"roles.{key}: 'label' must be a non-empty string")
        position_ids = spec.get("position_ids")
        if not isinstance(position_ids, (list, tuple)) or not position_ids:
            raise RoleConfigError(f"roles.{key}: 'position_ids' must be a non-empty list")

        parsed: set[int] = set()
        for position_id in position_ids:
            if isinstance(position_id, bool) or not isinstance(position_id, int) or position_id <= 0:
                raise RoleConfigError(f"roles.{key}: invalid position id {position_id!r}")
            if position_id in owner:
                raise RoleConfigError(
                    f"position {position_id} is declared in both {owner[position_id]!r} and {key!r}"
                )
            owner[position_id] = key
            parsed.add(position_id)
        roles[key] = Role(key=key, label=label.strip(), position_ids=frozenset(parsed))

    ambiguous = raw.get("ambiguous_decisions", ())
    if not isinstance(ambiguous, (list, tuple)):
        raise RoleConfigError(f"{config_path.name}: 'ambiguous_decisions' must be a list")
    for entry in ambiguous:
        if not isinstance(entry, Mapping):
            raise RoleConfigError(f"{config_path.name}: each ambiguous decision must be a mapping")
        for field in ("positions", "decision", "reason"):
            if field not in entry:
                raise RoleConfigError(f"{config_path.name}: ambiguous decision is missing {field!r}")

    return RoleSet(
        version=version,
        roles=roles,
        position_to_role=owner,
        ambiguous_decisions=tuple(ambiguous),
    )
