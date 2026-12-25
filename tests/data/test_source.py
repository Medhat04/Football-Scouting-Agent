"""Tests for the pinned StatsBomb source configuration."""

import pytest

from scoutai.data.source import (
    DEFAULT_SOURCE_PATH,
    SourceConfigError,
    SourcePin,
    load_source,
)

VALID = """
statsbomb_open_data:
  repo: "https://github.com/statsbomb/open-data"
  commit: "4b73468fc5b0f1950f9f66fada70ad3a4f9327cb"
  snapshot_date: "2026-09-07"
"""


def write_config(tmp_path, body):
    path = tmp_path / "source.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def test_real_config_is_pinned_to_a_commit():
    pin = load_source()
    assert pin.repo == "https://github.com/statsbomb/open-data"
    assert pin.commit == "4b73468fc5b0f1950f9f66fada70ad3a4f9327cb"
    assert pin.snapshot_date == "2026-09-07"
    assert DEFAULT_SOURCE_PATH.name == "source.yaml"
    assert DEFAULT_SOURCE_PATH.parent.name == "configs"


def test_raw_url_uses_commit_not_branch():
    pin = SourcePin("https://github.com/statsbomb/open-data", "a" * 40, "2026-01-01")
    url = pin.raw_url("data/events/3754217.json")
    assert url == f"https://github.com/statsbomb/open-data/raw/{'a' * 40}/data/events/3754217.json"


def test_raw_url_normalises_windows_paths_and_leading_slash():
    pin = SourcePin("https://github.com/statsbomb/open-data", "b" * 40, "2026-01-01")
    assert pin.raw_url("\\data\\lineups\\1.json") == f"https://github.com/statsbomb/open-data/raw/{'b' * 40}/data/lineups/1.json"


def test_repo_trailing_slash_is_removed(tmp_path):
    pin = load_source(write_config(tmp_path, VALID.replace("open-data\"", "open-data/\"")))
    assert not pin.repo.endswith("/")
    assert "/raw/" in pin.raw_url("data/competitions.json")


def test_missing_file_raises(tmp_path):
    with pytest.raises(SourceConfigError, match="not found"):
        load_source(tmp_path / "nothing.yaml")


def test_top_level_must_be_mapping(tmp_path):
    with pytest.raises(SourceConfigError, match="statsbomb_open_data"):
        load_source(write_config(tmp_path, "- a\n- b\n"))


def test_missing_key_raises(tmp_path):
    with pytest.raises(SourceConfigError, match="statsbomb_open_data"):
        load_source(write_config(tmp_path, "other: {}\n"))


def test_key_must_hold_a_mapping(tmp_path):
    with pytest.raises(SourceConfigError, match="must be a mapping"):
        load_source(write_config(tmp_path, 'statsbomb_open_data: "4b73468"\n'))


def test_repo_must_be_https(tmp_path):
    with pytest.raises(SourceConfigError, match="https"):
        load_source(write_config(tmp_path, VALID.replace("https://github.com", "git@github.com")))


def test_commit_must_be_full_sha(tmp_path):
    with pytest.raises(SourceConfigError, match="commit"):
        load_source(write_config(tmp_path, VALID.replace("4b73468fc5b0f1950f9f66fada70ad3a4f9327cb", "4b73468")))


def test_commit_must_be_lowercase(tmp_path):
    with pytest.raises(SourceConfigError, match="commit"):
        load_source(write_config(tmp_path, VALID.replace("4b73468", "4B73468")))


def test_snapshot_date_is_required(tmp_path):
    with pytest.raises(SourceConfigError, match="snapshot_date"):
        load_source(write_config(tmp_path, VALID.replace('  snapshot_date: "2026-09-07"\n', "")))
