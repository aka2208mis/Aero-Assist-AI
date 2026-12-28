import re
from typing import Any

from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue
from rank_bm25 import BM25Okapi

from src.rag.embedder import embed
from src.rag.store import get_qdrant


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.casefold())


def _search_partition(
    client: Any,
    question: str,
    airline_code: str,
    limit: int,
    region: str | list[str] | None,
) -> list[dict]:
    conditions = [FieldCondition(key="airline_code", match=MatchValue(value=airline_code))]
    if airline_code == "ALL":
        regions = [region] if isinstance(region, str) else list(region or [])
        if "global" not in regions:
            regions.append("global")
        conditions.append(FieldCondition(key="region", match=MatchAny(any=regions)))
    query_filter = Filter(must=conditions)
    points = []
    offset = None
    while True:
        page, offset = client.scroll(
            collection_name="airline_policies",
            scroll_filter=query_filter,
            limit=512,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        points.extend(page)
        if offset is None:
            break
    if not points:
        return []

    documents = [_tokenize((point.payload or {}).get("text", "")) for point in points]
    query_tokens = _tokenize(question)
    bm25_scores = BM25Okapi(documents).get_scores(query_tokens)
    bm25_ranked = sorted(
        range(len(points)),
        key=lambda index: float(bm25_scores[index]),
        reverse=True,
    )[: max(limit * 3, limit)]

    dense_points = client.query_points(
        collection_name="airline_policies",
        query=embed(question),
        using="dense",
        query_filter=query_filter,
        limit=limit * 3,
        with_payload=False,
    ).points
    by_id = {str(point.id): index for index, point in enumerate(points)}
    dense_ranks = {
        str(point.id): (rank, float(point.score))
        for rank, point in enumerate(dense_points, start=1)
    }
    bm25_ranks = {
        str(points[index].id): rank
        for rank, index in enumerate(bm25_ranked, start=1)
    }

    candidate_ids = set(dense_ranks) | set(bm25_ranks)
    candidates = []
    for point_id in candidate_ids:
        index = by_id[point_id]
        dense_rank, dense_score = dense_ranks.get(point_id, (limit * 3 + 1, 0.0))
        bm25_rank = bm25_ranks.get(point_id, limit * 3 + 1)
        reciprocal_rank_score = 1 / (60 + dense_rank) + 1 / (60 + bm25_rank)
        source_type = str((points[index].payload or {}).get("source_type", "")).casefold()
        if source_type in {"terms", "fees"}:
            reciprocal_rank_score *= 1.15
        elif source_type in {"faq", "faqs"}:
            reciprocal_rank_score *= 0.9
        candidates.append(
            {
                "id": point_id,
                "score": dense_score,
                "hybrid_score": reciprocal_rank_score,
                "payload": points[index].payload or {},
            }
        )
    candidates.sort(key=lambda chunk: chunk["hybrid_score"], reverse=True)
    return candidates[:limit]


def retrieve(
    question: str,
    airline_code: str | None = None,
    limit: int = 20,
    region: str | list[str] | None = None,
) -> list[dict]:
    client = get_qdrant()
    collection_name = "airline_policies"
    if not client.collection_exists(collection_name):
        return []

    if airline_code and airline_code.upper() != "ALL":
        airline_chunks = _search_partition(
            client, question, airline_code.upper(), limit, None
        )
        regulator_chunks = _search_partition(client, question, "ALL", limit, region)
        combined = airline_chunks + regulator_chunks
        combined.sort(key=lambda chunk: chunk["hybrid_score"], reverse=True)
        return combined[:limit]

    return _search_partition(client, question, "ALL", limit, region)
