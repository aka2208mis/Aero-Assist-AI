from src.rag.gates import FALLBACK, gate_answerability, gate_citations, gate_relevance


def test_exact_refusal_guards():
    assert gate_answerability(False) is False
    assert gate_citations([], {"c1"}) is False
    assert gate_citations(["c1"], {"c1"}) is True
    assert gate_relevance([], 0) is False
    assert FALLBACK == "Sorry, we do not have information regarding this concern."
