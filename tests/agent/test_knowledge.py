"""Qualitative RAG knowledge base: no player numbers, relevant retrieval."""

from __future__ import annotations

import pytest

from scoutai.agent.knowledge import KNOWLEDGE_DIR, load_chunks, retrieve_knowledge


def test_all_four_knowledge_documents_load() -> None:
    chunks = load_chunks()
    assert {chunk_id for chunk_id, _, _ in chunks} == {"pools", "roles", "metrics", "report_rules"}
    assert all(text.strip() for _, _, text in chunks)
    assert KNOWLEDGE_DIR.is_dir()


def test_retrieval_is_relevant_and_ranked() -> None:
    chunks = retrieve_knowledge("مين أحسن مهاجم في الرجالة؟", top_k=3)
    assert chunks
    assert chunks[0].score > 0
    assert all(chunk.score > 0 for chunk in chunks)
    assert any(chunk.chunk_id == "roles" for chunk in chunks)


def test_retrieval_for_market_value_surfaces_limitations() -> None:
    chunks = retrieve_knowledge("market value 2026")
    assert chunks[0].chunk_id == "metrics"
    assert "2026" in chunks[0].text


def test_retrieval_rejects_bad_top_k() -> None:
    with pytest.raises(ValueError):
        retrieve_knowledge("مهاجم", top_k=0)
    with pytest.raises(ValueError):
        retrieve_knowledge("مهاجم", top_k=True)  # type: ignore[arg-type]


def test_knowledge_has_no_player_statistics() -> None:
    # Only rule/limit numbers (900, 200, 10, years, id counts) are allowed here.
    for _, _, text in load_chunks():
        assert "Suárez" not in text
        assert "95.4819" not in text
