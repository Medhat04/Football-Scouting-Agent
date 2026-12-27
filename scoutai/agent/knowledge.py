"""Qualitative retrieval over the in-repo scouting knowledge base.

The knowledge base holds role definitions, metric definitions, data limitations
and report rules — never player statistics. Retrieval is deterministic keyword
scoring over those small documents, so it needs no vector database or network
call. A ChromaDB-backed retriever can replace this later behind the same API.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).resolve().parent / "knowledge"

# Arabic and English terms that connect a scout's question to a document.
TERMS: dict[str, tuple[str, ...]] = {
    "pools": (
        "pool", "bouls", "men", "women", "رجالة", "رجال", "ستات", "نساء",
        "900", "دقيقة", "دقائق", "minutes", "age", "عمر", "عمره", "minimum", "threshold",
    ),
    "roles": (
        "role", "position", "gk", "cb", "fb", "wb", "dm", "cm", "w", "am", "st",
        "حارس", "مدافع", "ظهير", "ارتكاز", "وسط", "جناح", "مهاجم", "مركز", "مراكز",
    ),
    "metrics": (
        "metric", "per90", "percentile", "score", "xg", "xa", "pass", "shot", "goal",
        "cross", "aerial", "dribble", "pressure", "تسديد", "تمرير", "هدف", "عرضية",
        "هوائي", "ضغط", "درجة", "مقياس", "2026", "سعر", "قيمة", "market", "fee", "salary",
    ),
    "report_rules": (
        "report", "top", "compare", "comparison", "warning", "تقرير", "مقارنة", "أحسن",
        "أفضل", "ترتيب", "تحذير", "رقم", "أرقام",
    ),
}

TOKEN_RE = re.compile(r"[a-z0-9]+|[\u0600-\u06ff]+", re.IGNORECASE)


@dataclass(frozen=True)
class KnowledgeChunk:
    chunk_id: str
    title: str
    text: str
    score: int

    def to_dict(self) -> dict[str, object]:
        return {
            "chunk_id": self.chunk_id,
            "title": self.title,
            "text": self.text,
            "score": self.score,
        }


def load_chunks(directory: Path = KNOWLEDGE_DIR) -> list[tuple[str, str, str]]:
    """Load ``(chunk_id, title, text)`` for every markdown document in the directory."""
    if not directory.is_dir():
        raise FileNotFoundError(f"knowledge directory not found: {directory}")
    chunks: list[tuple[str, str, str]] = []
    for path in sorted(directory.glob("*.md")):
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        lines = text.splitlines()
        title = lines[0].lstrip("# ").strip() if lines else path.stem
        chunks.append((path.stem, title, text))
    return chunks


def retrieve_knowledge(question: str, *, top_k: int = 3, directory: Path = KNOWLEDGE_DIR) -> list[KnowledgeChunk]:
    """Return the ``top_k`` most relevant qualitative chunks for a question."""
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
        raise ValueError("top_k must be a positive integer")
    q_tokens = {token.casefold() for token in TOKEN_RE.findall(question or "")}

    scored: list[KnowledgeChunk] = []
    for chunk_id, title, text in load_chunks(directory):
        terms = TERMS.get(chunk_id, ())
        score = sum(1 for term in terms if term.casefold() in (question or "").casefold())
        # Also reward direct token overlap in the title, without letting long
        # documents dominate.
        title_tokens = {token.casefold() for token in TOKEN_RE.findall(title)}
        score += len(q_tokens & title_tokens)
        scored.append(KnowledgeChunk(chunk_id, title, text, score))

    scored.sort(key=lambda chunk: (-chunk.score, chunk.chunk_id))
    return [chunk for chunk in scored[:top_k] if chunk.score > 0]
