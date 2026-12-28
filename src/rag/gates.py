FALLBACK = "Sorry, we do not have information regarding this concern."


def gate_relevance(chunks: list[dict], threshold: float = 0.0) -> bool:
    if not chunks:
        return False
    return float(chunks[0].get("score", 0)) >= threshold


def gate_answerability(answerable: bool) -> bool:
    return answerable


def gate_citations(citations: list[str], supplied_ids: set[str]) -> bool:
    return bool(citations) and all(citation in supplied_ids for citation in citations)
