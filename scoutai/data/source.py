"""Pinned identity of the raw StatsBomb snapshot.

The open data is 16+ GB on disk, so it is never committed to Git. Instead the
repository pins one upstream commit in ``configs/source.yaml`` and a fetch
script restores only the files the product needs from that commit.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE_PATH = PROJECT_ROOT / "configs" / "source.yaml"

_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")


class SourceConfigError(ValueError):
    """Raised when the source pin is missing or malformed."""


@dataclass(frozen=True)
class SourcePin:
    """A single immutable upstream snapshot."""

    repo: str
    commit: str
    snapshot_date: str

    def raw_url(self, relative_path: str) -> str:
        """HTTPS URL of one file at the pinned commit (never a branch)."""
        path = relative_path.replace("\\", "/").lstrip("/")
        return f"{self.repo}/raw/{self.commit}/{path}"


def load_source(path: str | Path | None = None) -> SourcePin:
    """Load and validate the pinned source from ``configs/source.yaml``."""
    config_path = Path(path) if path is not None else DEFAULT_SOURCE_PATH
    if not config_path.is_file():
        raise SourceConfigError(f"source config not found: {config_path}")

    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "statsbomb_open_data" not in raw:
        raise SourceConfigError(f"{config_path.name}: expected a 'statsbomb_open_data' mapping")
    spec = raw["statsbomb_open_data"]
    if not isinstance(spec, dict):
        raise SourceConfigError(f"{config_path.name}: 'statsbomb_open_data' must be a mapping")

    repo = spec.get("repo")
    if not isinstance(repo, str) or not repo.startswith("https://"):
        raise SourceConfigError(f"{config_path.name}: repo must be an https URL, got {repo!r}")

    commit = spec.get("commit")
    if not isinstance(commit, str) or not _COMMIT_RE.match(commit):
        raise SourceConfigError(f"{config_path.name}: commit must be a 40-character lowercase sha, got {commit!r}")

    snapshot_date = spec.get("snapshot_date")
    if not isinstance(snapshot_date, str) or not snapshot_date.strip():
        raise SourceConfigError(f"{config_path.name}: snapshot_date must be a non-empty string")

    return SourcePin(repo=repo.rstrip("/"), commit=commit, snapshot_date=snapshot_date.strip())
