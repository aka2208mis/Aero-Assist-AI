from src.core.config import get_settings
from src.llm.groq_client import LLMUnavailableError, answer_policy
from src.rag.airlines import airline_name, airlines_in_library, select_airlines
from src.rag.cache import cache_answer, get_cached_answer
from src.rag.gates import FALLBACK, gate_citations, gate_relevance
from src.rag.reranker import rerank
from src.rag.retriever import retrieve

SERVICE_BUSY = "The answer service is busy right now. Please try again."


def _refusal(code: str) -> dict:
    return {
        "airline_code": code,
        "airline_name": airline_name(code),
        "status": "no_information",
        "answer": FALLBACK,
        "sources": [],
    }


def _sources_for(citations: list[str], chunks: list[dict]) -> list[dict]:
    sources = []
    for chunk in chunks:
        if str(chunk["id"]) not in citations:
            continue
        payload = chunk["payload"]
        sources.append(
            {
                "id": str(chunk["id"]),
                "title": payload.get("source_title")
                or payload.get("file_name")
                or "Airline policy",
                "url": payload.get("source_url", ""),
                "last_checked": payload.get("last_checked", ""),
                "file_name": payload.get("file_name", ""),
                "page_number": payload.get("page_number"),
                "airline_code": payload.get("airline_code", "ALL"),
                "score": chunk.get("rerank_score", chunk.get("score")),
            }
        )
    return sources


def policy_answer(
    question: str,
    ticket: dict | None = None,
    history: list[dict] | None = None,
    requested_airlines: list[str] | None = None,
    region: str | None = None,
) -> dict:
    has_ticket = bool(ticket)
    has_history = bool(history)
    ticket = ticket or {}
    history = history or []
    settings = get_settings()
    library = airlines_in_library()
    available_codes = [entry["airline_code"] for entry in library]
    codes = requested_airlines or select_airlines(
        question,
        ticket.get("airline_code"),
        available_codes,
        history,
    )
    codes = list(dict.fromkeys(code.upper() for code in codes))
    if not codes:
        return {
            "status": "no_information",
            "answer": FALLBACK,
            "sources": [],
            "results": [],
        }
    if len(codes) > 4:
        return {
            "status": "selection_required",
            "answer": "Please choose up to four airlines to compare.",
            "sources": [],
            "results": [],
            "summary": "",
        }
    cacheable = not has_ticket and not has_history
    if cacheable:
        cached = get_cached_answer(question, codes, region)
        if cached is not None:
            return cached

    retrieved: dict[str, list[dict]] = {}
    for code in codes:
        if code != "ALL" and code not in available_codes:
            retrieved[code] = []
            continue
        chunks = retrieve(question, code, limit=20, region=region)
        if not chunks or not gate_relevance(
            sorted(chunks, key=lambda item: float(item.get("score", 0)), reverse=True),
            threshold=settings.rag_similarity_threshold,
        ):
            retrieved[code] = []
            continue
        rerank_limit = 4 if len(codes) == 1 else 2
        reranked = rerank(question, chunks, limit=rerank_limit)
        allowed = [
            chunk
            for chunk in reranked
            if str(chunk["payload"].get("airline_code", code)).upper() in {code, "ALL"}
        ][:rerank_limit]
        retrieved[code] = allowed

    supplied_chunks = [chunk for code in codes for chunk in retrieved[code]]
    if not supplied_chunks:
        results = [_refusal(code) for code in codes]
        response = _compose_answer(results, "")
        if cacheable:
            cache_answer(question, codes, region, response)
        return response

    airline_context = [
        {
            "airline_code": code,
            "airline_name": airline_name(code),
            "chunk_ids": [str(chunk["id"]) for chunk in retrieved[code]],
        }
        for code in codes
    ]
    try:
        generated = answer_policy(
            question,
            ticket,
            history,
            supplied_chunks,
            airlines=airline_context,
        )
    except (LLMUnavailableError, RuntimeError):
        return {
            "status": "service_busy",
            "answer": SERVICE_BUSY,
            "sources": [],
            "results": [],
            "summary": "",
        }

    raw_results = generated.get("results")
    if not isinstance(raw_results, list):
        return {
            "status": "service_busy",
            "answer": SERVICE_BUSY,
            "sources": [],
            "results": [],
            "summary": "",
        }
    generated_results = {
        str(result.get("airline_code", "")).upper(): result
        for result in raw_results
        if isinstance(result, dict)
    }
    results = []
    for code in codes:
        model_result = generated_results.get(code)
        if not model_result:
            results.append(_refusal(code))
            continue
        chunks = retrieved[code]
        supplied_ids = {str(chunk["id"]) for chunk in chunks}
        citations = model_result.get("citations")
        answer_text = model_result.get("answer")
        if (
            model_result.get("answerable") is not True
            or not isinstance(answer_text, str)
            or not answer_text.strip()
            or not isinstance(citations, list)
            or not all(isinstance(item, str) for item in citations)
            or not gate_citations(citations, supplied_ids)
        ):
            results.append(_refusal(code))
            continue
        results.append(
            {
                "airline_code": code,
                "airline_name": airline_name(code),
                "status": "answered",
                "answer": answer_text.strip(),
                "sources": _sources_for(citations, chunks),
            }
        )

    summary = generated.get("summary", "")
    if not isinstance(summary, str):
        summary = ""
    all_empty = all(item["status"] == "no_information" for item in results)
    if all_empty or any(item["status"] != "answered" for item in results):
        summary = ""
    response = _compose_answer(results, summary)
    if cacheable and response["status"] in {"answered", "no_information"}:
        cache_answer(question, codes, region, response)
    return response


def _compose_answer(results: list[dict], summary: str) -> dict:
    answered = [result for result in results if result["status"] == "answered"]
    if not answered:
        answer = FALLBACK
        status = "no_information"
    elif len(results) == 1:
        answer = answered[0]["answer"]
        status = "answered"
    else:
        lines = []
        if summary:
            lines.append(summary)
        for result in results:
            lines.append(f"{result['airline_name']}: {result['answer']}")
        answer = "\n\n".join(lines)
        status = "answered"

    citations = {
        source["id"]
        for result in answered
        for source in result["sources"]
    }
    sources = [
        source
        for result in answered
        for source in result["sources"]
    ]
    return {
        "status": status,
        "answer": answer,
        "sources": sources,
        "results": results,
        "summary": summary,
        "chunk_ids": sorted(citations),
    }
