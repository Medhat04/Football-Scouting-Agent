"""Tests for the position-to-role configuration."""

from pathlib import Path

import pytest
import yaml

from scoutai.data.roles import RoleConfigError, load_roles


def test_repository_role_map_covers_all_25_positions_once():
    roles = load_roles()
    assert roles.version == 1
    assert set(roles.position_to_role) == set(range(1, 26))
    assert len(roles.roles) == 9
    assert roles.role_for_position(1) == "GK"
    assert roles.role_for_position(12) == "W"
    assert roles.role_for_position(16) == "W"
    assert roles.role_for_position(13) == "CM"
    assert roles.role_for_position(23) == "ST"


def test_roles_for_position_ids_are_unique_and_ordered():
    roles = load_roles()
    assert roles.roles_for_position_ids([3, 4, 5, 3]) == ("CB",)
    assert roles.roles_for_position_ids([17, 13, 23]) == ("W", "CM", "ST")


def test_unmapped_position_raises():
    roles = load_roles()
    with pytest.raises(RoleConfigError, match="not assigned to any role"):
        roles.role_for_position(99)
    with pytest.raises(RoleConfigError, match="invalid position id"):
        roles.role_for_position("not-a-number")


def _write(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "roles.yaml"
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return path


def test_duplicate_position_id_is_rejected(tmp_path):
    path = _write(
        tmp_path,
        {
            "version": 1,
            "roles": {
                "A": {"label": "A", "position_ids": [1, 2]},
                "B": {"label": "B", "position_ids": [2]},
            },
        },
    )
    with pytest.raises(RoleConfigError, match="declared in both"):
        load_roles(path)


def test_malformed_config_is_rejected(tmp_path):
    path = _write(tmp_path, {"version": "one", "roles": {"A": {"label": "A", "position_ids": [1]}}})
    with pytest.raises(RoleConfigError, match="version must be an integer"):
        load_roles(path)
    path = _write(tmp_path, {"version": 1, "roles": {"A": {"label": "", "position_ids": [1]}}})
    with pytest.raises(RoleConfigError, match="non-empty string"):
        load_roles(path)
    path = _write(tmp_path, {"version": 1, "roles": {"A": {"label": "A", "position_ids": [True]}}})
    with pytest.raises(RoleConfigError, match="invalid position id"):
        load_roles(path)


def test_missing_config_raises(tmp_path):
    with pytest.raises(RoleConfigError, match="role config not found"):
        load_roles(tmp_path / "absent.yaml")
