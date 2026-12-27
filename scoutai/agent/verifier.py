"""Fail-closed number verification for generated reports.

Every numeric token in a narrative must appear in the tool payload that produced
it (or in the frozen config numbers passed as ``extra_allowed``). Percentages are
allowed only when the value comes from a ``pct_*`` field. Nothing is computed or
inferred here: this is a strict traceability check, not an approximation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

# Supports grouped thousands (3,242.63), decimal commas/dots and a percent sign
# before or after the number (Arabic reports often write %99.1 or 99.1%).
NUMBER_RE = re.compile(r"(?<![\w.%])(%?)\s*(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?)\s*(%?)")
LIST_MARKER_RE = re.compile(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+")


@dataclass(frozen=True)
class VerificationResult:
    ok: bool
    untraceable: tuple[str, ...]
    checked: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "untraceable": list(self.untraceable),
            "checked": self.checked,
        }


def numeric_variants(value: float, max_decimals: int = 4) -> set[str]:
    """Format a number at several precisions and with comma thousands separators."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return set()
    number = float(value)
    variants: set[str] = set()
    for decimals in range(max_decimals + 1):
        raw = f"{number:.{decimals}f}"
        variants.add(raw)
        text = raw.rstrip("0").rstrip(".") if "." in raw else raw
        if text in {"", "-0"}:
            text = "0"
        variants.add(text)
        integer_part, sep, fraction = text.partition(".")
        if integer_part.lstrip("-").isdigit():
            variants.add(f"{int(integer_part):,}" + sep + fraction)
    return variants


def collect_allowed_numbers(payload: Any, *, extra: Any = None) -> tuple[set[str], set[str]]:
    """Return ``(plain_numbers, percentage_numbers)`` from a JSON-like payload."""
    plain: set[str] = set()
    percentages: set[str] = set()

    def walk(node: Any, key: str = "") -> None:
        if isinstance(node, dict):
            for child_key, value in node.items():
                walk(value, str(child_key))
        elif isinstance(node, (list, tuple)):
            for value in node:
                walk(value, key)
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            variants = numeric_variants(node)
            plain.update(variants)
            if key.startswith("pct_"):
                percentages.update(variants)

    walk(payload)
    walk(extra)
    return plain, percentages


def extract_numeric_tokens(narrative: str) -> list[tuple[str, bool]]:
    """Return ``(number, is_percentage)`` for every number written in a narrative."""
    cleaned = LIST_MARKER_RE.sub("", narrative or "")
    return [
        (match.group(2), bool(match.group(1) or match.group(3)))
        for match in NUMBER_RE.finditer(cleaned)
    ]


def verify_numbers(narrative: str, payload: Any, *, extra_allowed: Any = None) -> VerificationResult:
    """Reject a narrative if any numeric token is untraceable to ``payload``."""
    plain, percentages = collect_allowed_numbers(payload, extra=extra_allowed)
    tokens = extract_numeric_tokens(narrative)
    untraceable: list[str] = []
    seen: set[str] = set()
    for raw_number, is_percent in tokens:
        normalized = raw_number.replace(",", "")
        integer_part, sep, fraction = normalized.partition(".")
        if "." in normalized:
            fraction = fraction.rstrip("0")
        integer_part = integer_part.lstrip("0") or "0"
        normalized = integer_part + ("." + fraction if sep and fraction else "")
        allowed = percentages if is_percent else plain
        if normalized not in allowed:
            token = raw_number + ("%" if is_percent else "")
            if token not in seen:
                seen.add(token)
                untraceable.append(token)
    return VerificationResult(ok=not untraceable, untraceable=tuple(untraceable), checked=len(tokens))
