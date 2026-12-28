import hashlib
import re
from types import SimpleNamespace

import pytest
from qdrant_client import QdrantClient

from ingest import build_library
from src.rag import airlines, pipeline, retriever, store


def _embed(text: str) -> list[float]:
    """Bag-of-words vector, so tests need no model download."""
    vector = [0.0] * 384
    for word in re.findall(r"[a-z0-9]+", text.casefold()):
        vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % 384] += 1.0
    return vector


@pytest.fixture
def library(monkeypatch, tmp_path):
    """Build a real local Qdrant index from two small documents."""
    client = QdrantClient(path=str(tmp_path / "qdrant"))
    for module in (store, retriever, airlines, build_library):
        monkeypatch.setattr(module, "get_qdrant", lambda: client)
    monkeypatch.setattr(retriever, "embed", _embed)
    monkeypatch.setattr(build_library, "embed", _embed)
    monkeypatch.setattr(build_library, "update_library_version", lambda: "test")

    baggage = tmp_path / "baggage.md"
    baggage.write_text("# Cabin baggage\nOne cabin bag up to 7 kg.", encoding="utf-8")
    refunds = tmp_path / "refunds.md"
    refunds.write_text("# Refunds\nRefunds are paid within 7 days.", encoding="utf-8")
    sources = [
        {"title": "Baggage", "url": "", "path": str(baggage), "airline_code": "ALL"},
        {"title": "Refunds", "url": "", "path": str(refunds), "airline_code": "QP"},
    ]
    monkeypatch.setattr(build_library, "_sources", lambda: sources)
    yield sources
    client.close()


def test_index_builds_and_search_finds_the_right_document(library):
    assert build_library.build_library() == 2
    assert build_library.build_library() == 2  # rebuilding must not fail or duplicate

    found = retriever.retrieve("cabin baggage", "ALL")
    assert [chunk["payload"]["source_title"] for chunk in found] == ["Baggage"]
    assert found[0]["score"] > 0

    found = retriever.retrieve("when are refunds paid", "QP")
    assert found[0]["payload"]["source_title"] == "Refunds"
    assert len(found) == 2


def test_rebuild_drops_sources_that_are_no_longer_listed(library):
    build_library.build_library()
    del library[1]

    assert build_library.build_library() == 1

    assert [airline["airline_code"] for airline in airlines.airlines_in_library()] == ["ALL"]


def test_sources_sharing_a_link_are_all_kept(library):
    for source in library:
        source["url"] = "https://airline.test/conditions"

    assert build_library.build_library() == 2

    codes = {airline["airline_code"] for airline in airlines.airlines_in_library()}
    assert codes == {"ALL", "QP"}


def test_general_question_is_answered_from_general_documents(library, monkeypatch):
    del library[1]
    build_library.build_library()
    # Bag-of-words scores run lower than the real embedding model's.
    monkeypatch.setattr(
        pipeline, "get_settings", lambda: SimpleNamespace(rag_similarity_threshold=0.1)
    )
    monkeypatch.setattr(pipeline, "get_cached_answer", lambda *args: None)
    monkeypatch.setattr(pipeline, "cache_answer", lambda *args: None)
    monkeypatch.setattr(pipeline, "rerank", lambda question, chunks, limit: chunks[:limit])
    monkeypatch.setattr(
        pipeline,
        "answer_policy",
        lambda question, ticket, history, chunks, airlines: {
            "summary": "",
            "results": [{
                "airline_code": "ALL",
                "answerable": True,
                "answer": chunks[0]["payload"]["text"],
                "citations": [str(chunks[0]["id"])],
            }],
        },
    )

    result = pipeline.policy_answer("How much cabin baggage can I take?")

    assert result["status"] == "answered"
    assert "7 kg" in result["answer"]
    assert result["sources"][0]["title"] == "Baggage"
