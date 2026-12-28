import re
from collections import defaultdict
from typing import Any

from src.rag.store import get_qdrant

AIRLINE_NAMES = {
    "QP": {"name": "Akasa Air", "aliases": ("akasa air", "akasa", "qp")},
    "SG": {"name": "SpiceJet", "aliases": ("spicejet", "spice jet", "sg")},
    "DL": {"name": "Delta Air Lines", "aliases": ("delta air lines", "delta airlines", "delta", "dl")},
    "ALL": {"name": "General / regulator guidance", "aliases": ("dgca", "us dot", "dot")},
    "6E": {"name": "IndiGo", "aliases": ("indigo", "6e")},
    "AI": {"name": "Air India", "aliases": ("air india", "ai")},
    "EK": {"name": "Emirates", "aliases": ("emirates", "ek")},
    "QR": {"name": "Qatar Airways", "aliases": ("qatar airways", "qatar", "qr")},
    "BA": {"name": "British Airways", "aliases": ("british airways", "ba")},
    "UA": {"name": "United Airlines", "aliases": ("united airlines", "united", "ua")},
    "AA": {"name": "American Airlines", "aliases": ("american airlines", "aa")},
    "AC": {"name": "Air Canada", "aliases": ("air canada", "ac")},
    "LH": {"name": "Lufthansa", "aliases": ("lufthansa", "lh")},
    "SQ": {"name": "Singapore Airlines", "aliases": ("singapore airlines", "sq")},
}

_COVERAGE_QUESTION = re.compile(
    r"\b(which airlines do you cover|what airlines do you cover|"
    r"which airlines are supported|list (?:the )?airlines you cover)\b",
    re.IGNORECASE,
)


def is_coverage_question(question: str) -> bool:
    return bool(_COVERAGE_QUESTION.search(question))


def find_airline_codes(question: str) -> list[str]:
    matches: list[tuple[int, str]] = []
    lowered = question.lower()
    for code, airline in AIRLINE_NAMES.items():
        for alias in airline["aliases"]:
            pattern = rf"(?<!\w){re.escape(alias)}(?!\w)"
            match = re.search(pattern, lowered, re.IGNORECASE)
            if match:
                matches.append((match.start(), code))
                break
    return list(dict.fromkeys(code for _, code in sorted(matches)))


def airlines_in_library() -> list[dict[str, Any]]:
    client = get_qdrant()
    if not client.collection_exists("airline_policies"):
        return []

    collected: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"topics": set(), "last_checked": None, "sources": {}}
    )
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name="airline_policies",
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        for point in points:
            payload = point.payload or {}
            code = str(payload.get("airline_code") or payload.get("airline") or "").upper()
            if not code:
                continue
            entry = collected[code]
            topic = payload.get("topic")
            title = payload.get("source_title") or payload.get("file_name")
            last_checked = payload.get("last_checked")
            if topic:
                entry["topics"].add(str(topic))
            if title:
                entry["sources"][str(title)] = {
                    "title": str(title),
                    "url": str(payload.get("source_url") or ""),
                    "last_checked": last_checked,
                    "source_type": payload.get("source_type"),
                }
            if last_checked and (
                entry["last_checked"] is None or str(last_checked) > entry["last_checked"]
            ):
                entry["last_checked"] = str(last_checked)
        if offset is None:
            break

    airlines = []
    for code, metadata in collected.items():
        identity = AIRLINE_NAMES.get(code, {"name": code})
        airlines.append(
            {
                "airline_code": code,
                "airline_name": identity["name"],
                "topics": sorted(metadata["topics"]),
                "last_checked": metadata["last_checked"],
                "document_count": len(metadata["sources"]),
                "sources": sorted(
                    metadata["sources"].values(),
                    key=lambda source: source["title"].casefold(),
                ),
            }
        )
    return sorted(airlines, key=lambda airline: airline["airline_name"].casefold())


def select_airlines(
    question: str,
    ticket_code: str | None,
    available_codes: list[str],
    history: list[dict] | None = None,
) -> list[str]:
    explicit = find_airline_codes(question)
    if explicit:
        return explicit[:4]

    lowered = question.casefold()
    if history and lowered.startswith(("what about", "and ", "how about", "also ", "does that")):
        previous = next(
            (message for message in reversed(history) if message.get("role") == "assistant"),
            None,
        )
        if previous:
            cited_codes = [
                str(source.get("airline_code", "")).upper()
                for source in previous.get("sources", [])
                if source.get("airline_code")
            ]
            named_codes = find_airline_codes(str(previous.get("content", "")))
            follow_up_codes = list(dict.fromkeys(cited_codes + named_codes))
            if follow_up_codes:
                return follow_up_codes[:4]
    if re.search(r"\b(all airlines|every airline|which airline|compare)\b", lowered):
        return [code for code in available_codes if code != "ALL"]
    if ticket_code:
        return [ticket_code.upper()]
    airlines = [code for code in available_codes if code != "ALL"]
    # With no airline documents, general guidance is the only thing that can answer.
    return airlines or [code for code in available_codes if code == "ALL"]


def airline_name(code: str) -> str:
    identity = AIRLINE_NAMES.get(code.upper())
    return identity["name"] if identity else code
