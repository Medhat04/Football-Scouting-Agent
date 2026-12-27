"""FastAPI endpoints over the injected deterministic fixture context."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from scoutai.api import create_app
from scoutai.tools import ToolContext


@pytest.fixture
def client(context: ToolContext) -> TestClient:
    return TestClient(create_app(context=context))


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "0.1.0"}


def test_metadata(client: TestClient) -> None:
    result = client.get("/metadata").json()
    assert result["min_minutes"] == 900
    assert result["min_group_size_for_display"] == 10
    assert set(result["pools"]) == {"men_club_2015_16", "women_club_2023_24"}
    assert "ST" in result["roles"]
    assert result["pools"]["men_club_2015_16"]["competitions"][0]["season_name"] == "2015/2016"


def test_players_endpoint(client: TestClient) -> None:
    result = client.post("/players", json={"pool": "men_club_2015_16", "role": "ST", "limit": 3}).json()
    assert result["tool"] == "search_players"
    assert result["returned"] == 3
    assert all(p["primary_role"] == "ST" for p in result["players"])


def test_players_invalid_pool_returns_structured_400(client: TestClient) -> None:
    response = client.post("/players", json={"pool": "unknown_pool"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_pool"


def test_players_validation_error(client: TestClient) -> None:
    assert client.post("/players", json={"pool": "men_club_2015_16", "limit": 0}).status_code == 422


def test_rank_endpoint(client: TestClient) -> None:
    result = client.post("/rank", json={"pool": "men_club_2015_16", "role": "ST", "top_n": 2}).json()
    assert result["tool"] == "rank_role"
    assert [p["player_name"] for p in result["players"]] == ["Striker 01", "Striker 02"]


def test_rank_small_group_refused(client: TestClient) -> None:
    response = client.post("/rank", json={"pool": "men_club_2015_16", "role": "CB"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "display_not_allowed"


def test_compare_endpoint(client: TestClient) -> None:
    result = client.post("/compare", json={"pool": "men_club_2015_16", "player_ids": [1, 2]}).json()
    assert result["tool"] == "compare_players"
    assert "deltas" in result
    assert [p["player_id"] for p in result["players"]] == [1, 2]


def test_compare_cross_role_refused(client: TestClient) -> None:
    response = client.post("/compare", json={"pool": "men_club_2015_16", "player_ids": [1, 11]})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "cross_role_comparison"


def test_report_endpoint_is_cited_and_verified(client: TestClient) -> None:
    result = client.post("/report", json={"pool": "men_club_2015_16", "role": "ST", "top_n": 3}).json()
    assert result["status"] == "ok"
    assert result["verification"]["ok"] is True
    assert "Striker 01" in result["narrative"]
    assert result["citations"][0]["source"] == "configs/pools.yaml"
    assert len(result["citations"]) == 4 + 3


def test_ask_offline(client: TestClient) -> None:
    result = client.post("/ask", json={"question": "مين أحسن مهاجم في الرجالة؟", "offline": True}).json()
    assert result["status"] == "ok"
    assert result["tool"] == "rank_role"
    assert result["report"] is None


def test_ask_unsupported_filter(client: TestClient) -> None:
    result = client.post("/ask", json={"question": "قيمة سوقية 2026", "offline": True}).json()
    assert result["status"] == "unsupported_filter"
    assert result["tool"] is None


def test_ask_without_key_returns_503(context: ToolContext, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr("scoutai.api.server.load_agent_config", lambda: type("Cfg", (), {"api_key": ""})())
    api = TestClient(create_app(context=context))
    response = api.post("/ask", json={"question": "مين أحسن مهاجم في الرجالة؟"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "agent_config"


def test_ask_llm_error_returns_502(context: ToolContext) -> None:
    class BrokenLLM:
        def generate(self, prompt: str) -> str:
            from scoutai.agent import LLMError

            raise LLMError("upstream unavailable")

    api = TestClient(create_app(context=context, generator=BrokenLLM()))
    response = api.post("/ask", json={"question": "مين أحسن مهاجم في الرجالة؟"})
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "llm_error"


def test_ask_with_injected_generator(context: ToolContext) -> None:
    class GroundedLLM:
        def generate(self, prompt: str) -> str:
            return "أحسن لاعب في المجموعة هو Striker 01 بدرجة 96.0."

    api = TestClient(create_app(context=context, generator=GroundedLLM()))
    result = api.post("/ask", json={"question": "مين أحسن مهاجم في الرجالة؟"}).json()
    assert result["status"] == "ok"
    assert "96.0" in result["report"]


def test_missing_data_returns_503(monkeypatch: pytest.MonkeyPatch) -> None:
    from scoutai.api import server as module

    def fail_load(cls, **kwargs):
        raise module.ToolError("missing_source", "tables not found")

    monkeypatch.setattr(module.ToolContext, "from_paths", classmethod(fail_load))
    response = TestClient(module.create_app()).get("/metadata")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "missing_source"
