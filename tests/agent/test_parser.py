"""Deterministic parsing: pool/role isolation, intent and unsupported filters."""

from __future__ import annotations

import pytest

from scoutai.agent.parser import MEN, WOMEN, detect_pool, detect_role, detect_unsupported_filter, parse_request


@pytest.mark.parametrize(
    "question,expected",
    [
        ("مين أحسن مهاجم في الرجالة؟", MEN),
        ("رشحلي DM في La Liga 2015/16", MEN),
        ("أحسن لاعبة في الستات", WOMEN),
        ("مين أحسن حارس في 2023/24؟", WOMEN),
    ],
)
def test_detect_pool(question: str, expected: str) -> None:
    assert detect_pool(question) == (expected, None)


@pytest.mark.parametrize("question", ["مين أحسن مهاجم؟", "قارن بين الرجالة والستات", "أحسن لاعب في 2015 و2023"])
def test_detect_pool_asks_for_clarification(question: str) -> None:
    pool, reason = detect_pool(question)
    assert pool is None
    assert reason


@pytest.mark.parametrize(
    "question,role",
    [
        ("مين أحسن مهاجم؟", "ST"),
        ("رشحلي صانع ألعاب", "AM"),
        ("مين أحسن وسط دفاعي؟", "DM"),
        ("أحسن ظهير", "FB"),
        ("أحسن جناح ظهير", "WB"),
        ("أحسن حارس", "GK"),
        ("أحسن قلب دفاع", "CB"),
        ("best winger", "W"),
        ("recommend a CM", "CM"),
    ],
)
def test_detect_role_aliases(question: str, role: str) -> None:
    assert detect_role(question) == role


@pytest.mark.parametrize(
    "question,expected",
    [
        ("مين أحسن مهاجم في الرجالة؟", "rank_role"),
        ("قارن بين سواريز و ميسي في الرجالة", "compare"),
        ("ملف لاعب 5246 في الرجالة", "profile"),
        ("دور على Aguero في الرجالة", "search"),
    ],
)
def test_parse_ok(question: str, expected: str) -> None:
    parsed = parse_request(question)
    assert parsed.status == "ok"
    assert parsed.intent == expected
    assert parsed.pool == MEN


@pytest.mark.parametrize(
    "question",
    [
        "مين عنده أعلى قيمة سوقية في الرجالة؟",
        "رشحلي لاعب بيلعب دلوقتي في 2026",
        "transfer fee for a striker",
        "مين أحسن لاعب في الموسم الحالي؟",
    ],
)
def test_unsupported_filters(question: str) -> None:
    assert detect_unsupported_filter(question) is not None
    parsed = parse_request(question)
    assert parsed.status == "unsupported_filter"
    assert "ما فيهاش" in parsed.reasons[0]


def test_missing_role_or_pool_needs_clarification() -> None:
    assert parse_request("مين أحسن لاعب؟").status == "needs_clarification"
    assert parse_request("مين أحسن مهاجم؟").status == "needs_clarification"
    ambiguous = parse_request("قارن بين الرجالة والستات مهاجم")
    assert ambiguous.status == "needs_clarification"
    assert ambiguous.pool is None
