"""Shared fixtures for all test folders."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

TOOLS_TESTS_DIR = str(Path(__file__).resolve().parent / "tools")
if TOOLS_TESTS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_TESTS_DIR)

from fixtures import build_context

from scoutai.tools import ToolContext


@pytest.fixture
def context(tmp_path: Path) -> ToolContext:
    return build_context(tmp_path)
