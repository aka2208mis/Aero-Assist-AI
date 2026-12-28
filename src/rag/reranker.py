from functools import lru_cache


@lru_cache(maxsize=1)
def _get_model():
    from sentence_transformers import CrossEncoder

    return CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", device="cpu")


def rerank(question: str, chunks: list[dict], limit: int = 4) -> list[dict]:
    if not chunks:
        return []
    model = _get_model()
    pairs = [(question, chunk["payload"]["text"]) for chunk in chunks]
    scores = model.predict(pairs)
    ranked = sorted(zip(chunks, scores), key=lambda pair: float(pair[1]), reverse=True)
    return [
        {**chunk, "rerank_score": float(score)}
        for chunk, score in ranked[:limit]
    ]
