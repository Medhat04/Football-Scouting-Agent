"""Fail-closed number verification."""

from __future__ import annotations

from scoutai.agent.verifier import extract_numeric_tokens, numeric_variants, verify_numbers


def test_numeric_variants_handle_integers_and_decimals() -> None:
    assert {"100", "100.0", "100.00"} <= numeric_variants(100)
    assert {"1000", "1,000"} <= numeric_variants(1000)
    assert {"95.4819", "95.482", "95.48", "95.5", "95"} <= numeric_variants(95.4819)
    assert "0" in numeric_variants(0.0)
    assert numeric_variants("nope") == set()  # type: ignore[arg-type]


def test_extract_numeric_tokens_ignores_markdown_list_markers() -> None:
    narrative = "1. سواريز سجل 46 هدف (%99.1) في 3,242.63 دقيقة"
    assert extract_numeric_tokens(narrative) == [
        ("46", False),
        ("99.1", True),
        ("3,242.63", False),
    ]


def test_verify_accepts_rounded_and_grouped_table_values() -> None:
    payload = {"players": [{"score": 95.4819, "minutes": 3242.63, "pct_goals": 99.0964}]}
    narrative = "الدرجة 95.48 في 3,242.63 دقيقة، ونسبة الأهداف 99.1%"
    result = verify_numbers(narrative, payload)
    assert result.ok
    assert result.untraceable == ()
    assert result.checked == 3


def test_verify_rejects_invented_number() -> None:
    payload = {"players": [{"score": 95.4819, "minutes": 3242.63}]}
    result = verify_numbers("سجل 42 هدف بقيمة 7.5 مليون", payload)
    assert not result.ok
    assert result.untraceable == ("42", "7.5")


def test_verify_rejects_percentage_not_from_pct_field() -> None:
    payload = {"score": 95.4819, "pct_goals": 99.0964}
    result = verify_numbers("الدرجة 95.48%", payload)
    assert not result.ok
    assert result.untraceable == ("95.48%",)
    assert verify_numbers("نسبة الأهداف 99.1%", payload).ok


def test_verify_allows_config_numbers_only_when_passed() -> None:
    payload = {"score": 95.4819}
    assert not verify_numbers("بعد 900 دقيقة", payload).ok
    assert verify_numbers("بعد 900 دقيقة", payload, extra_allowed={"min_minutes": 900}).ok


def test_verify_handles_nested_lists_and_booleans() -> None:
    payload = {"warnings": ["200 minutes"], "flags": [True, False], "rank": 1}
    result = verify_numbers("الترتيب 1", payload)
    assert result.ok
