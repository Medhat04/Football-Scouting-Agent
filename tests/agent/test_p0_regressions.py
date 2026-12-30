"""Regression tests for the three reproduced P0 agent failures.

1. English women-pool requests must not match 'men'/'male' inside 'women'/'female'.
2. Named search questions must pass the requested name to ``search_players``.
3. Verified reports must bind numbers to the correct player and metric, not just
   to the union of every number in the tool payload.
"""

from __future__ import annotations

import pytest
from fixtures import MEN, WOMEN

from scoutai.agent import AgentConfig, AgentWorkflow
from scoutai.agent.parser import detect_pool, extract_search_name, parse_request
from scoutai.agent.verifier import verify_numbers
from scoutai.tools import ToolContext

# --- P0.1: English pool word boundaries -------------------------------------


@pytest.mark.parametrize(
    "question,expected",
    [
        ("top striker women", WOMEN),
        ("top striker female", WOMEN),
        ("best goalkeeper in women's pool", WOMEN),
        ("top winger female 2023/24", WOMEN),
        ("top goalkeeper men", MEN),
        ("top striker men", MEN),
        ("best striker male", MEN),
        ("أفضل مهاجم في الستات", WOMEN),
        ("مين أحسن مهاجم في الرجالة؟", MEN),
    ],
)
def test_english_pool_terms_respect_word_boundaries(question: str, expected: str) -> None:
    assert detect_pool(question) == (expected, None)


@pytest.mark.parametrize(
    "question",
    [
        "compare men and women strikers",
        "top striker male and female",
        " men vs women ",
    ],
)
def test_mixed_pool_request_stays_ambiguous(question: str) -> None:
    pool, reason = detect_pool(question)
    assert pool is None
    assert reason


def test_women_rank_question_parses_to_ok() -> None:
    parsed = parse_request("top striker women")
    assert parsed.status == "ok"
    assert parsed.pool == WOMEN
    assert parsed.intent == "rank_role"
    assert parsed.role == "ST"


# --- P0.2: named search routing ---------------------------------------------


@pytest.mark.parametrize(
    "question,expected",
    [
        ("search Messi men", "Messi"),
        ("دور على Aguero في الرجالة", "Aguero"),
        ("دور على Striker 01 في الرجالة", "Striker 01"),
        ("دور على لاعبة في الستات", None),
        ("search striker men", None),
    ],
)
def test_extract_search_name(question: str, expected: str | None) -> None:
    assert extract_search_name(question) == expected


def test_named_search_unknown_player_does_not_return_unrelated_players(context: ToolContext) -> None:
    result = AgentWorkflow(context).ask("search Messi men", offline=True)
    assert result.status == "tool_refused"
    assert result.tool == "search_players"
    assert result.error is not None
    assert result.error["error"]["code"] == "unknown_player"
    assert result.tool_result is None


def test_named_search_known_player_returns_only_that_player(context: ToolContext) -> None:
    result = AgentWorkflow(context).ask("دور على Striker 01 في الرجالة", offline=True)
    assert result.status == "ok"
    assert result.tool == "search_players"
    assert result.tool_result is not None
    assert result.tool_result["filters"]["name"] == "striker 01"
    assert result.tool_result["returned"] >= 1
    assert all("Striker 01" in row["player_name"] for row in result.tool_result["players"])


def test_named_search_multiple_names_asks_for_clarification(context: ToolContext) -> None:
    result = AgentWorkflow(context).ask("دور على Striker 01 و Striker 02 في الرجالة", offline=True)
    assert result.status == "needs_clarification"
    assert result.tool is None


def test_generic_pool_search_still_works(context: ToolContext) -> None:
    result = AgentWorkflow(context).ask("دور على لاعبة في الستات", offline=True)
    assert result.status == "ok"
    assert result.tool == "search_players"
    assert result.pool == WOMEN
    assert result.tool_result is not None
    assert result.tool_result["filters"]["name"] is None


# --- P0.3: claim-level number verification ----------------------------------


def test_rejects_swapped_statistics_between_players() -> None:
    payload = {
        "players": [
            {"player_id": 1, "player_name": "Alice", "goals": 2},
            {"player_id": 2, "player_name": "Bob", "goals": 9},
        ]
    }
    swapped = "Alice scored 9 goals and Bob scored 2 goals"
    check = verify_numbers(swapped, payload)
    assert check.ok is False
    assert set(check.untraceable) >= {"9", "2"}

    correct = "Alice scored 2 goals and Bob scored 9 goals"
    assert verify_numbers(correct, payload).ok is True


def test_rejects_wrong_metric_for_same_player() -> None:
    payload = {"players": [{"player_id": 1, "player_name": "Alice", "goals": 2, "assists": 5}]}
    assert verify_numbers("Alice scored 5 goals", payload).ok is False
    assert verify_numbers("Alice made 5 assists", payload).ok is True


def test_rejects_swapped_percentages_between_players() -> None:
    payload = {
        "players": [
            {"player_id": 1, "player_name": "Alice", "pct_goals": 99.1},
            {"player_id": 2, "player_name": "Bob", "pct_goals": 42.5},
        ]
    }
    assert verify_numbers("Alice 42.5% and Bob 99.1%", payload).ok is False
    assert verify_numbers("Alice 99.1% and Bob 42.5%", payload).ok is True


def test_invented_numbers_still_rejected_without_player_names() -> None:
    payload = {"players": [{"player_id": 1, "player_name": "Alice", "goals": 2}]}
    check = verify_numbers("بعض اللاعبين سجلوا 87 هدف وقيمة 7.5", payload)
    assert check.ok is False
    assert set(check.untraceable) == {"87", "7.5"}


class _SwappingLLM:
    def generate(self, prompt: str) -> str:
        return "Striker 01 سجل 92.0 نقطة و Striker 02 سجل 96.0 نقطة"


class _GroundedComparisonLLM:
    def generate(self, prompt: str) -> str:
        return "Striker 01 سجل 96.0 نقطة و Striker 02 سجل 92.0 نقطة"


def test_workflow_rejects_report_with_swapped_player_scores(context: ToolContext) -> None:
    result = AgentWorkflow(context, generator=_SwappingLLM(), config=AgentConfig(verify_retries=0)).ask(
        "قارن بين Striker 01 و Striker 02 في الرجالة"
    )
    assert result.tool == "compare_players"
    assert result.status == "verification_failed"
    assert result.report is None
    assert result.tool_result is not None


def test_workflow_accepts_report_with_correct_player_scores(context: ToolContext) -> None:
    result = AgentWorkflow(context, generator=_GroundedComparisonLLM(), config=AgentConfig(verify_retries=0)).ask(
        "قارن بين Striker 01 و Striker 02 في الرجالة"
    )
    assert result.tool == "compare_players"
    assert result.status == "ok"
    assert result.report is not None
    assert result.verification is not None
    assert result.verification["ok"] is True
