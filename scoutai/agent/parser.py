"""Deterministic request parsing for Arabic and English scouting questions.

Parsing is done in code, not by the LLM, so a model cannot quietly pick the wrong
pool, invent a filter or reinterpret the 900-minute rule. Unknown or unsupported
questions fail closed with a clarification instead of a guessed answer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MEN = "men_club_2015_16"
WOMEN = "women_club_2023_24"

UNSUPPORTED_PATTERNS: tuple[str, ...] = (
    "market value", "transfer fee", "salary", "wage", "contract", "2025/26",
    "2024/25", "2026", "current season", "right now", "player now",
    "القيمة السوقية", "قيمة سوقية", "سعر اللاعب", "رسوم الانتقال", "مبلغ الانتقال",
    "المرتب", "الراتب", "عقد اللاعب", "موسم 2026", "موسم 2025", "موسم 2024",
    "دلوقتي", "ال دلوقتي", "اللعيبة اللي بتلعب دلوقتي", "اللاعبين الحاليين",
    "الحالي", "الآن", "النهارده", "في الوقت الحالي",
)

ROOTS: tuple[tuple[str, str], ...] = (
    ("AM", r"صانع ألعاب|وسط مهاجم|رقم 10|attacking midfielder|\bam\b"),
    ("DM", r"ارتكاز|وسط دفاعي|defensive midfielder|\bdm\b"),
    ("GK", r"حارس|goalkeeper|keeper|\bgk\b"),
    ("CB", r"قلب دفاع|مدافع وسط|مدافع|centre[- ]back|center[- ]back|\bcb\b"),
    ("WB", r"جناح ظهير|wing[- ]back|\bwb\b"),
    ("FB", r"ظهير|full[- ]back|fullback|\bfb\b"),
    ("CM", r"وسط|midfielder|central midfield|\bcm\b"),
    ("W", r"جناح|winger|wide|\bw\b"),
    ("ST", r"رأس حربة|مهاجم|striker|forward|\bst\b"),
)

POOL_PATTERNS: dict[str, tuple[str, ...]] = {
    MEN: (
        "رجالة", "الرجالة", "رجال", "الرجال", "رجالي", "men", "male",
        "2015/16", "2015-16", "2015/2016", "la liga", "premier league",
        "serie a", "bundesliga", "ligue 1",
    ),
    WOMEN: (
        "ستات", "الستات", "نساء", "النساء", "نسائية", "women", "female",
        "2023/24", "2023-24", "2023/2024", "liga f", "wsl", "division 1",
    ),
}

INTENT_PATTERNS: tuple[tuple[str, str], ...] = (
    ("compare", r"قارن|مقارنة|بين لاعبين|compare|versus|\bvs\b"),
    ("profile", r"ملف لاعب|ملف اللاعب|تقرير اللاعب|أرقام اللاعب|profile of|player profile"),
    ("search", r"دور على|ابحث عن|ابحث|بحث عن|اسأل عن|search|find|lookup"),
    ("rank_role", r"أحسن|افضل|أفضل|رشح|ترتيب|المركز|قائمة|top\b|best|rank|recommend"),
)


@dataclass(frozen=True)
class ParsedRequest:
    question: str
    pool: str | None = None
    role: str | None = None
    intent: str | None = None
    name_query: str | None = None
    reasons: tuple[str, ...] = field(default_factory=tuple)
    unsupported: bool = False

    @property
    def status(self) -> str:
        if self.unsupported:
            return "unsupported_filter"
        role_required = self.intent == "rank_role"
        return "ok" if self.intent and self.pool and (self.role or not role_required) else "needs_clarification"


def _matches(text: str, pattern: str) -> bool:
    return re.search(pattern, text, re.IGNORECASE) is not None


def _term_hit(text: str, term: str) -> bool:
    """Match ASCII terms on word boundaries so 'men' cannot match inside 'women'."""
    lowered = text.casefold()
    needle = term.casefold()
    if needle.isascii() and all(ch.isalpha() or ch.isspace() for ch in needle):
        return re.search(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", lowered) is not None
    return needle in lowered


def extract_search_name(question: str) -> str | None:
    """Extract a free-text player-name query from a search question.

    Returns ``None`` for role-only or generic searches such as
    "دور على لاعبة في الستات" or "search striker men".
    """
    text = question or ""
    search_pattern = next(pattern for intent, pattern in INTENT_PATTERNS if intent == "search")
    text = re.sub(search_pattern, " ", text, flags=re.IGNORECASE)
    for terms in POOL_PATTERNS.values():
        for term in terms:
            needle = re.escape(term)
            if term.isascii() and all(ch.isalpha() or ch.isspace() for ch in term):
                needle = r"(?<!\w)" + needle + r"(?!\w)"
            text = re.sub(needle, " ", text, flags=re.IGNORECASE)
    for _role, pattern in ROOTS:
        # Keep role words that are part of a player's actual name (e.g. "Striker 01").
        text = re.sub(r"(?:" + pattern + r")(?!\s*\d)", " ", text, flags=re.IGNORECASE)
    text = re.sub(
        r"(?<!\S)(?:في|من|عن|اللاعب|اللاعبة|لاعب|لاعبة|الاسم|اسم|عايز|عاوز|اللي|اللى|ال)(?!\S)"
        r"|\b(?:a|an|the|for|me|please|player)\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"[؟?،,.:;!\"'()\[\]{}<>/\\|@#$%^&*+=~`_-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) < 2 or re.fullmatch(r"\d+", text):
        return None
    return text


def detect_pool(question: str) -> tuple[str | None, str | None]:
    """Return ``(pool, ambiguity_reason)``; never guess a pool."""
    hits = [
        pool
        for pool, terms in POOL_PATTERNS.items()
        if any(_term_hit(question, term) for term in terms)
    ]
    unique = set(hits)
    if len(unique) == 1:
        return next(iter(unique)), None
    if len(unique) > 1:
        return None, "السؤال بيخلط بين الرجالة والستات؛ اختار بول واحد بس عشان المقارنة تكون عادلة"
    return None, "محتاج تحدد: الرجالة (2015/16) ولا الستات (2023/24)؟"


def detect_role(question: str) -> str | None:
    for role, pattern in ROOTS:
        if _matches(question, pattern):
            return role
    return None


def detect_intent(question: str) -> str | None:
    for intent, pattern in INTENT_PATTERNS:
        if _matches(question, pattern):
            return intent
    return None


def detect_unsupported_filter(question: str) -> str | None:
    lowered = question.casefold()
    for term in UNSUPPORTED_PATTERNS:
        if term.casefold() in lowered:
            return (
                "البيانات المتاحة ما فيهاش دي (زي القيمة السوقية أو لاعبين بيلعبوا في موسم حالي). "
                "أقدر أقيّم بس اللاعبين الموجودين في الرجالة 2015/16 أو الستات 2023/24 "
                "بالأرقام المسجّلة في أحداث الماتشات."
            )
    return None


def parse_request(question: str) -> ParsedRequest:
    """Parse a question deterministically; ``status`` tells the workflow what to do."""
    question = (question or "").strip()
    unsupported = detect_unsupported_filter(question)
    reasons: list[str] = []
    if unsupported:
        reasons.append(unsupported)

    pool, pool_reason = detect_pool(question)
    if pool_reason:
        reasons.append(pool_reason)

    role = detect_role(question)
    intent = detect_intent(question)
    name_query = extract_search_name(question) if intent == "search" else None

    if not role and not unsupported and intent in {"rank_role", None}:
        reasons.append("محتاج تحدد المركز (مثلاً مهاجم ST، وسط DM، حارس GK...)")

    return ParsedRequest(
        question=question,
        pool=pool,
        role=role,
        intent=intent,
        name_query=name_query,
        reasons=tuple(reasons),
        unsupported=unsupported is not None,
    )
