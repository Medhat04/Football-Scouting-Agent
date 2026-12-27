"""Headless Streamlit UI test with an in-process API (no browser, no network)."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from transport import SyncTestTransport

from scoutai.api import create_app
from scoutai.tools import ToolContext
from scoutai.ui import client as client_module

APP_PATH = Path(__file__).resolve().parents[2] / "ui" / "streamlit_app.py"


@pytest.fixture
def app_test(context: ToolContext, monkeypatch: pytest.MonkeyPatch) -> AppTest:
    api_transport = SyncTestTransport(create_app(context=context))
    real_client = client_module.ScoutAPIClient

    def fake_client(base_url=None, **kwargs):
        return real_client(base_url="http://testserver", transport=api_transport)

    monkeypatch.setattr(client_module, "ScoutAPIClient", fake_client)
    at = AppTest.from_file(str(APP_PATH), default_timeout=20)
    at.run()
    return at


def test_ui_loads_metadata_and_shows_context(app_test: AppTest) -> None:
    assert not app_test.exception
    assert "men_club_2015_16" in app_test.caption[0].value or any(
        "men_club_2015_16" in caption.value for caption in app_test.caption
    )


def test_ui_role_ranking_page(app_test: AppTest) -> None:
    app_test.radio[0].set_value("Role Ranking").run()
    app_test.selectbox[0].set_value("ST").run()
    app_test.button[0].click().run()
    assert not app_test.exception
    assert len(app_test.dataframe) == 1
    assert "Striker 01" in app_test.dataframe[0].value.to_string()


def test_ui_explorer_page(app_test: AppTest) -> None:
    app_test.button[0].click().run()
    assert not app_test.exception
    assert len(app_test.dataframe) == 1
