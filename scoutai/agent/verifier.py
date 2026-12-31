"""Fail-closed number verification for generated reports.

Every numeric token in a narrative must appear in the tool payload that produced
it (or in the frozen config numbers passed as ``extra_allowed``). Percentages are
allowed only when the value comes from a ``pct_*`` field. When a player is named,
numbers attributed to that player must belong to that player's own record, and
known metric keywords must match the corresponding field. Nothing is computed or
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
PCT_KEY_RE = re.compile(r"(^|_)pct(_|$)|percent|percentage", re.IGNORECASE)
BLOCK_SPLIT_RE = re.compile(r"[.!?؟\n]")

# Aliases for numeric metric keywords that appear in generated Arabic/English reports.
METRIC_ALIASES: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"\bgoals?\b|أهداف|هدف", re.IGNORECASE), ("goals",)),
    (re.compile(r"\bassists?\b|تمريرات حاسمة|صناعة", re.IGNORECASE), ("assists",)),
    (re.compile(r"\bminutes?\b|دقائق|دقيقة", re.IGNORECASE), ("minutes",)),
    (re.compile(r"\bmatches?\b|مباريات|مباراة", re.IGNORECASE), ("matches",)),
    (re.compile(r"\bstarts?\b|أساسي|مباريات أساسية", re.IGNORECASE), ("starts",)),
    (re.compile(r"\bscore\b|درجة|نقاط|نقطة|تقييم", re.IGNORECASE), ("score",)),
    (re.compile(r"\brank(?:ing)?\b|ترتيب|مركز", re.IGNORECASE), ("rank",)),
    (re.compile(r"\bxg\b|الأهداف المتوقعة", re.IGNORECASE), ("xg",)),
)


def _normalize_token(raw_number: str) -> str:
    normalized = raw_number.replace(",", "")
    integer_part, sep, fraction = normalized.partition(".")
    if "." in normalized:
        fraction = fraction.rstrip("0")
    integer_part = integer_part.lstrip("0") or "0"
    return integer_part + ("." + fraction if sep and fraction else "")


def _is_player_record(node: Any) -> bool:
    return isinstance(node, dict) and ("player_id" in node or "player_name" in node)


def _player_identity(node: dict[str, Any]) -> list[str]:
    names: list[str] = []
    pid = node.get("player_id")
    if isinstance(pid, int) and not isinstance(pid, bool):
        names.append(str(pid))
    name = node.get("player_name")
    if isinstance(name, str) and name.strip():
        names.append(name.strip())
    return names


def collect_scoped_numbers(payload: Any) -> tuple[set[str], set[str], list[dict[str, Any]]]:
    """Return global numbers and per-player number scopes.

    A player scope is any dict carrying ``player_id``/``player_name``. Numbers
    inside that dict belong to that player's record; ``player_id`` only identifies
    the scope (it is never treated as a global statistic).
    """
    global_plain: set[str] = set()
    global_pct: set[str] = set()
    scopes: list[dict[str, Any]] = []
    by_identity: dict[str, dict[str, Any]] = {}

    def walk(node: Any, *, key: str = "", owner: dict[str, Any] | None = None) -> None:
        if isinstance(node, dict):
            local_owner = owner
            if _is_player_record(node):
                identities = [str(v).strip().casefold() for v in _player_identity(node) if str(v).strip()]
                identity_key = identities[0] if identities else f"anon-{len(scopes)}"
                local_owner = by_identity.get(identity_key)
                if local_owner is None:
                    local_owner = {"names": [], "plain": set(), "pct": set(), "fields": {}}
                    by_identity[identity_key] = local_owner
                    scopes.append(local_owner)
                for name in identities:
                    if name not in local_owner["names"]:
                        local_owner["names"].append(name)
            for child_key, value in node.items():
                walk(value, key=str(child_key), owner=local_owner)
        elif isinstance(node, (list, tuple)):
            for value in node:
                walk(value, key=key, owner=owner)
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            variants = numeric_variants(node)
            is_pct = PCT_KEY_RE.search(key) is not None
            if owner is None:
                (global_pct if is_pct else global_plain).update(variants)
            else:
                (owner["pct"] if is_pct else owner["plain"]).update(variants)
                owner["fields"].setdefault(key, set()).update(variants)

    walk(payload)
    return global_plain, global_pct, scopes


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


def _find_mentions(narrative: str, scopes: list[dict[str, Any]]) -> list[tuple[int, int, dict[str, Any]]]:
    """Find textual player-name mentions in a narrative.

    Bare numeric IDs are intentionally not used as anchors: they occur inside
    ordinary figures (e.g. 7.5, 1000) and would bind unrelated numbers to the
    wrong player.
    """
    lowered = narrative.casefold()
    mentions: list[tuple[int, int, dict[str, Any]]] = []
    for scope in scopes:
        for name in scope.get("names", []):
            name_text = str(name).strip().casefold()
            if not name_text or name_text.isdigit():
                continue
            pattern = r"(?<!\w)" + re.escape(name_text) + r"(?!\w)"
            for match in re.finditer(pattern, lowered):
                mentions.append((match.start(), match.end(), scope))
    mentions.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    return mentions


def _block_span(narrative: str, position: int) -> tuple[int, int]:
    start = max([0] + [m.end() for m in BLOCK_SPLIT_RE.finditer(narrative) if m.end() <= position])
    end = next((m.start() for m in BLOCK_SPLIT_RE.finditer(narrative, position)), len(narrative))
    return start, end


def _nearest_scope(
    position: int, mentions: list[tuple[int, int, dict[str, Any]]], narrative: str
) -> dict[str, Any] | None:
    """Attribute a number to a player mentioned in the same sentence/line."""
    if not mentions:
        return None
    start, end = _block_span(narrative, position)
    local = [item for item in mentions if start <= item[0] and item[1] <= end]
    if local:
        preceding = [item for item in local if item[1] <= position]
        return preceding[-1][2] if preceding else local[0][2]
    preceding = [item for item in mentions if item[1] <= position]
    return preceding[-1][2] if preceding else mentions[0][2]


def _nearest_metric_fields(narrative: str, position: int, scopes: list[dict[str, Any]]) -> tuple[str, ...]:
    """Return the fields of the metric keyword closest to ``position`` (if any)."""
    known_fields = {field.lower() for scope in scopes for field in scope.get("fields", {})}
    best: tuple[int, tuple[str, ...]] | None = None
    for alias_re, fields in METRIC_ALIASES:
        present = tuple(field for field in fields if field in known_fields)
        if not present:
            continue
        for match in alias_re.finditer(narrative):
            distance = 0 if match.start() <= position <= match.end() else (
                match.start() - position if position < match.start() else position - match.end()
            )
            if distance > 30:
                continue
            if best is None or distance < best[0]:
                best = (distance, present)
    return best[1] if best is not None else ()


def verify_numbers(narrative: str, payload: Any, *, extra_allowed: Any = None) -> VerificationResult:
    """Reject a narrative if any numeric token is untraceable or bound to the wrong player."""
    plain, percentages = collect_allowed_numbers(payload, extra=extra_allowed)
    global_plain, global_pct, scopes = collect_scoped_numbers(payload)
    if extra_allowed is not None:
        extra_plain, extra_pct = collect_allowed_numbers(extra_allowed)
        global_plain.update(extra_plain)
        global_pct.update(extra_pct)
        plain.update(extra_plain)
        percentages.update(extra_pct)

    cleaned = LIST_MARKER_RE.sub("", narrative or "")
    mentions = _find_mentions(cleaned, scopes)
    # Digits inside player names (e.g. "Striker 01") are identifiers, not stats.
    masked = list(cleaned)
    for start, end, _scope in mentions:
        for index in range(start, end):
            masked[index] = " "
    masked_text = "".join(masked)

    untraceable: list[str] = []
    seen: set[str] = set()
    tokens = extract_numeric_tokens(masked_text)
    token_iter = iter(NUMBER_RE.finditer(masked_text))

    for raw_number, is_percent in tokens:
        match = next(token_iter)
        normalized = _normalize_token(raw_number)
        token = raw_number + ("%" if is_percent else "")
        allowed = percentages if is_percent else plain
        if normalized not in allowed:
            if token not in seen:
                seen.add(token)
                untraceable.append(token)
            continue

        if not mentions:
            continue
        global_allowed = global_pct if is_percent else global_plain
        if normalized in global_allowed:
            continue

        owner = _nearest_scope(match.start(), mentions, cleaned)
        if owner is None:
            continue
        owner_allowed = owner["pct"] if is_percent else owner["plain"]
        if normalized not in owner_allowed:
            # Number exists for a different player (or field), not for the named one.
            if token not in seen:
                seen.add(token)
                untraceable.append(token)
            continue

        # When a known metric keyword sits next to the number, require the value
        # to come from that exact field of the named player (e.g. "Alice 9 goals"
        # fails if Alice has 2 goals and Bob has 9).
        fields = _nearest_metric_fields(cleaned, match.start(), scopes)
        if fields:
            field_values: set[str] = set()
            for field in fields:
                field_values.update(owner["fields"].get(field, set()))
                if is_percent:
                    field_values.update(owner["fields"].get("pct_" + field, set()))
            if normalized not in field_values and token not in seen:
                seen.add(token)
                untraceable.append(token)

    return VerificationResult(ok=not untraceable, untraceable=tuple(untraceable), checked=len(tokens))
