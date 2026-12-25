"""Pytest fixture for the tool tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from fixtures import build_context

from scoutai.tools import ToolContext


@pytest.fixture
def context(tmp_path: Path) -> ToolContext:
    return build_context(tmp_path)
