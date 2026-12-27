"""UI HTTP client tests over an in-process ASGI transport (no server)."""

from __future__ import annotations

import httpx
import pytest
from transport import SyncTestTransport

from scoutai.api import create_app
from scoutai.tools import ToolContext
from scoutai.ui.client import APIError, ScoutAPIClient


@pytest.fixture
def ui_client(context: ToolContext) -> ScoutAPIClient:
    return ScoutAPIClient(base_url="http://testserver", transport=SyncTestTransport(create_app(context=context)))


def test_metadata_and_health(ui_client: ScoutAPIClient) -> None:
    assert ui_client.health()["status"] == "ok"
    meta = ui_client.metadata()
    assert meta["min_minutes"] == 900
    assert "ST" in meta["roles"]


def test_players_rank_compare_report_ask(ui_client: ScoutAPIClient) -> None:
    assert ui_client.players(pool="men_club_2015_16", role="ST", limit=3)["returned"] == 3
    assert ui_client.rank("men_club_2015_16", "ST", top_n=2)["players"][0]["player_name"] == "Striker 01"
    assert ui_client.compare("men_club_2015_16", [1, 2])["tool"] == "compare_players"
    assert ui_client.report("men_club_2015_16", "ST", top_n=2)["status"] == "ok"
    assert ui_client.ask("مين أحسن مهاجم في الرجالة؟", offline=True)["status"] == "ok"


def test_api_error_has_structured_code(ui_client: ScoutAPIClient) -> None:
    with pytest.raises(APIError) as error:
        ui_client.rank("men_club_2015_16", "CB")
    assert error.value.status_code == 400
    assert error.value.code == "display_not_allowed"


def test_connection_error_is_reported() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    client = ScoutAPIClient(base_url="http://127.0.0.1:9", transport=httpx.MockTransport(fail))
    with pytest.raises(APIError) as error:
        client.health()
    assert error.value.code == "connection_error"
