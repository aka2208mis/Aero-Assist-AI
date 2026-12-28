import json
import re
import secrets
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile

from src.api.schemas import (
    FeedbackCreate,
    FlightSearchRequest,
    MessageCreate,
    SessionCreate,
    TicketSave,
)
from src.chat.router import FALLBACK, route_question, template_reply
from src.core.config import get_settings
from src.core.database import (
    get_db,
    init_db,
    purge_expired_sessions,
    purge_retained_data,
)
from src.core.limits import reserve_chat_question
from src.core.logging import configure_logging
from src.core.security import require_session
from src.flights.airports import regions_for_route, search_airports
from src.flights.service import describe_flights, filter_flights, search_flights
from src.nlp.followups import resolve_follow_up
from src.nlp.masking import mask_text
from src.rag.airlines import (
    airline_name,
    airlines_in_library,
    find_airline_codes,
    is_coverage_question,
)
from src.rag.pipeline import policy_answer
from src.ticket.extractor import read_ticket

app = FastAPI(title="AeroAssist AI", version="1.3")
logger = configure_logging()


@app.on_event("startup")
def startup() -> None:
    init_db()
    purge_expired_sessions()
    purge_retained_data()


@app.post("/v1/sessions", status_code=201)
def create_session(payload: SessionCreate):
    if payload.origin_iata and payload.destination_iata and payload.origin_iata.upper() == payload.destination_iata.upper():
        raise HTTPException(422, "Source and destination must differ")
    travel_date = payload.travel_date or date.today() + timedelta(days=7)
    if travel_date < date.today():
        raise HTTPException(422, "Travel date cannot be in the past")
    session_id = f"sess_{uuid.uuid4().hex}"
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    settings = get_settings()
    with get_db() as db:
        db.execute(
            """INSERT INTO sessions(id,token,name,origin_iata,destination_iata,travel_date,
               ticket_json,flight_json,created_at,expires_at)
               VALUES(?,?,?,?,?,?,?, ?,?,?)""",
            (session_id, token, payload.name, payload.origin_iata.upper() if payload.origin_iata else None,
             payload.destination_iata.upper() if payload.destination_iata else None,
             travel_date.isoformat(), "{}", "{}", now.isoformat(),
             (now + timedelta(hours=settings.session_retention_hours)).isoformat()),
        )
        db.commit()
    return {
        "session_id": session_id,
        "session_token": token,
        "expires_at": (now + timedelta(hours=settings.session_retention_hours)).isoformat(),
    }


@app.post("/v1/sessions/{session_id}/ticket")
async def upload_ticket(
    session_id: str,
    file: Annotated[UploadFile, File()],
    consent: Annotated[bool, Form()],
    authorization: Annotated[str, Header()],
):
    require_session(session_id, authorization)
    if not consent:
        raise HTTPException(422, "Consent is required before processing a ticket")
    content = await file.read(5 * 1024 * 1024 + 1)
    await file.close()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(413, "Ticket file exceeds 5 MB")
    try:
        fields = read_ticket(content, file.filename or "")
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except RuntimeError as exc:
        raise HTTPException(503, "Local ticket-reading service is unavailable") from exc
    return {"fields": fields.model_dump(), "segments": []}


@app.put("/v1/sessions/{session_id}/ticket")
def save_ticket(session_id: str, payload: TicketSave, authorization: str = Header(...)):
    session = require_session(session_id, authorization)
    fields = payload.fields.model_dump()
    search_route = (
        session.get("origin_iata"),
        session.get("destination_iata"),
    )
    ticket_route = (fields.get("origin_iata"), fields.get("destination_iata"))
    route_differs = all(search_route) and all(ticket_route) and (
        search_route[0].upper() != ticket_route[0].upper()
        or search_route[1].upper() != ticket_route[1].upper()
    )
    if route_differs and payload.route_confirmation is None:
        raise HTTPException(422, "Confirm whether the search route or ticket route is correct")
    route_confirmation = payload.route_confirmation or (
        "search" if all(search_route) else "ticket"
    )
    with get_db() as db:
        ticket_json = json.dumps(
            {
                "fields": fields,
                "segments": [s.model_dump() for s in payload.segments],
                "route_confirmation": route_confirmation,
            }
        )
        if route_confirmation == "ticket" and all(ticket_route):
            cursor = db.execute(
                """UPDATE sessions SET ticket_json=?,origin_iata=?,destination_iata=?,
                   flight_json='{}' WHERE id=?""",
                (ticket_json, ticket_route[0].upper(), ticket_route[1].upper(), session_id),
            )
        else:
            cursor = db.execute(
                "UPDATE sessions SET ticket_json=? WHERE id=?",
                (ticket_json, session_id),
            )
        if cursor.rowcount != 1:
            raise HTTPException(404, "Session not found")
        db.commit()
    return {
        "fields": fields,
        "segments": [s.model_dump() for s in payload.segments],
        "route_confirmation": route_confirmation,
    }


@app.post("/v1/sessions/{session_id}/flight-searches")
def flight_search(session_id: str, payload: FlightSearchRequest, authorization: str = Header(...)):
    require_session(session_id, authorization)
    if payload.travel_date < date.today():
        raise HTTPException(422, "Travel date cannot be in the past")
    if payload.origin_iata.upper() == payload.destination_iata.upper():
        raise HTTPException(422, "Source and destination must differ")
    if (
        not re.fullmatch(r"[A-Z]{3}", payload.origin_iata.upper())
        or not re.fullmatch(r"[A-Z]{3}", payload.destination_iata.upper())
    ):
        raise HTTPException(422, "Source and destination must be valid three-letter IATA codes")
    result = search_flights(
        payload.origin_iata.upper(), payload.destination_iata.upper(),
        payload.travel_date.isoformat(), payload.cabin_class, payload.no_cache,
        session_id=session_id,
    )
    if result.get("error_code") == "session_limit":
        with get_db() as db:
            db.execute(
                """UPDATE sessions SET flight_json=?,origin_iata=?,destination_iata=?,
                   travel_date=? WHERE id=?""",
                (
                    json.dumps(result),
                    payload.origin_iata.upper(),
                    payload.destination_iata.upper(),
                    payload.travel_date.isoformat(),
                    session_id,
                ),
            )
            db.commit()
        raise HTTPException(429, result["notice"])
    if result.get("error_code") in {"hourly_limit", "monthly_limit"}:
        with get_db() as db:
            db.execute(
                """UPDATE sessions SET flight_json=?,origin_iata=?,destination_iata=?,
                   travel_date=? WHERE id=?""",
                (
                    json.dumps(result),
                    payload.origin_iata.upper(),
                    payload.destination_iata.upper(),
                    payload.travel_date.isoformat(),
                    session_id,
                ),
            )
            db.commit()
        raise HTTPException(503, result["notice"])
    with get_db() as db:
        db.execute("UPDATE sessions SET flight_json=?, origin_iata=?, destination_iata=?, travel_date=? WHERE id=?",
                   (json.dumps(result), payload.origin_iata.upper(), payload.destination_iata.upper(),
                    payload.travel_date.isoformat(), session_id))
        db.commit()
    return result


@app.get("/v1/sessions/{session_id}/flight-searches/latest")
def latest_flights(session_id: str, authorization: str = Header(...), sort: str | None = None,
                   stops: int | None = None, airline: str | None = None):
    require_session(session_id, authorization)
    with get_db() as db:
        row = db.execute("SELECT flight_json FROM sessions WHERE id=?", (session_id,)).fetchone()
    if not row or not row["flight_json"] or row["flight_json"] == "{}":
        return {"status": "no_flights_found", "checked_at": None, "flights": [], "notice": "No flight search has been run"}
    return filter_flights(json.loads(row["flight_json"]), sort=sort, max_stops=stops, airline=airline)


# Questions about rules or charges, even when they mention a ticket field such as
# "cabin" or "departure". The airline policy answers these, not the ticket.
_POLICY_QUESTION = re.compile(
    r"\b(?:check[- ]?in|boarding|gates?|cancel\w*|refund\w*|chang(?:e|es|ing)|delay\w*|"
    r"miss(?:ed)?|fees?|costs?|charges?|pay|prices?|select\w*|choos\w*|pets?|infants?|"
    r"before|after|early|polic(?:y|ies)|rules?|excess|extra|overweight|lost|damaged)\b",
    re.IGNORECASE,
)
_BAGGAGE = re.compile(r"\b(?:bags?|baggage|luggage)\b", re.IGNORECASE)
_CABIN_BAGGAGE = re.compile(r"\b(?:cabin|hand|carry[- ]?on)\b", re.IGNORECASE)


def _ticket_answer(question: str, ticket: dict | None) -> dict | None:
    if not ticket or _POLICY_QUESTION.search(question):
        return None
    # The ticket's allowance is for checked bags, so cabin bags are a policy question.
    about_baggage = bool(_BAGGAGE.search(question))
    if about_baggage and _CABIN_BAGGAGE.search(question):
        return None
    fields = {
        "flight number": (r"\bflight number\b", "flight_number", "Flight number"),
        "seat": (r"\bseat(?: number)?\b", "seat", "Seat"),
        "cabin": (r"\b(?:cabin|class)\b", "cabin_class", "Cabin class"),
        "baggage": (r"\b(?:baggage|luggage) allowance\b|\bmy bags?\b", "baggage_allowance", "Baggage allowance"),
        "departure": (r"\b(?:departure|depart|leave|take off)\b", "departure_local", "Scheduled departure"),
        "arrival": (r"\b(?:arrival|arrive|land)\b", "arrival_local", "Scheduled arrival"),
    }
    for pattern, field, label in fields.values():
        if about_baggage and field != "baggage_allowance":
            continue
        if re.search(pattern, question, re.IGNORECASE):
            value = ticket.get(field)
            if not value:
                return {"status": "no_information", "answer": FALLBACK, "sources": []}
            return {
                "status": "answered",
                "answer": str(value),
                "sources": [
                    {
                        "id": "ticket",
                        "title": "From your ticket",
                        "url": "",
                        "last_checked": "",
                    }
                ],
                "label": f"From your ticket: {label}",
            }
    return None


def _flight_reply(question: str, session: dict) -> dict:
    flight_json = json.loads(session["flight_json"] or "{}")
    if not flight_json.get("flights"):
        return {"status": "no_information", "answer": FALLBACK, "sources": []}
    lowered = question.casefold()
    sort = (
        "price"
        if re.search(r"\b(cheap|cheapest|low(?:est)? price|price)\b", lowered)
        else "duration"
        if re.search(r"\b(fast|fastest|shortest|quickest)\b", lowered)
        else "departure"
        if re.search(r"\b(earliest|early|first flight)\b", lowered)
        else "stops"
        if re.search(r"\b(fewest stops|least stops)\b", lowered)
        else None
    )
    max_stops = 0 if re.search(r"\b(non[- ]?stop|direct)\b", lowered) else None
    named_airline = find_airline_codes(question)
    airline = airline_name(named_airline[0]) if named_airline else None
    result = filter_flights(
        flight_json,
        sort=sort,
        max_stops=max_stops,
        airline=airline,
    )
    if not result["flights"]:
        return {"status": "no_information", "answer": FALLBACK, "sources": []}
    result["answer"] = describe_flights(result, sort)
    result["sources"] = []
    return result


def _format_policy_answer(result: dict) -> str:
    return result.get("answer", FALLBACK)


@app.post("/v1/sessions/{session_id}/messages")
def send_message(session_id: str, payload: MessageCreate, authorization: str = Header(...)):
    started_at = time.perf_counter()
    session = require_session(session_id, authorization)
    if not reserve_chat_question(session_id):
        raise HTTPException(429, "This session has reached its hourly question limit")
    masked = mask_text(payload.content)
    message_id = f"msg_{uuid.uuid4().hex[:8]}"
    route = route_question(masked)
    template = template_reply(masked)
    with get_db() as db:
        rows = db.execute(
            """SELECT role,content,sources_json FROM messages WHERE session_id=?
               ORDER BY created_at DESC LIMIT 6""",
            (session_id,),
        ).fetchall()
    history = [
        {
            "role": row["role"],
            "content": row["content"],
            "sources": json.loads(row["sources_json"] or "[]"),
        }
        for row in reversed(rows)
    ]
    answer_question = resolve_follow_up(masked, history)
    ticket_data = json.loads(session["ticket_json"] or "{}")
    ticket = ticket_data.get("fields", ticket_data) if ticket_data else None

    if is_coverage_question(masked):
        airlines = [
            item for item in airlines_in_library()
            if item["airline_code"] != "ALL"
        ]
        if airlines:
            answer = {
                "status": "answered",
                "answer": "Airlines currently covered: "
                + ", ".join(item["airline_name"] for item in airlines)
                + ".",
                "sources": [],
                "results": [],
                "summary": "",
            }
        else:
            answer = {"status": "no_information", "answer": FALLBACK, "sources": []}
    elif template:
        answer = {
            "status": "no_information" if template == FALLBACK else "answered",
            "answer": template,
            "sources": [],
        }
    elif route == "flight":
        answer = _flight_reply(masked, session)
    elif route == "both":
        flight_answer = _flight_reply(masked, session)
        flight_list = flight_answer.get("flights", [])
        named_codes = find_airline_codes(masked)
        if payload.airlines:
            policy_codes = payload.airlines
        elif named_codes:
            policy_codes = named_codes[:1]
        elif flight_list:
            inferred = find_airline_codes(" ".join(flight_list[0].get("airlines", [])))
            policy_codes = inferred[:1] if inferred else ["__not_in_library__"]
        elif ticket and ticket.get("airline_code"):
            policy_codes = [ticket["airline_code"]]
        else:
            policy_codes = ["__not_in_library__"]
        regions = regions_for_route(session.get("origin_iata"), session.get("destination_iata"))
        policy = policy_answer(
            answer_question,
            ticket,
            history,
            requested_airlines=policy_codes,
            region=regions,
        )
        answer = {
            "status": "answered" if flight_list or policy["status"] == "answered" else "no_information",
            "answer": (
                flight_answer["answer"]
                + "\n\nAirline policy: "
                + _format_policy_answer(policy)
                if flight_list
                else _format_policy_answer(policy)
            ),
            "sources": policy.get("sources", []),
            "results": policy.get("results", []),
            "summary": policy.get("summary", ""),
            "flights": flight_list,
        }
    else:
        direct = _ticket_answer(masked, ticket)
        if direct:
            answer = direct
        else:
            route_confirmation = ticket_data.get("route_confirmation", "search")
            use_ticket_route = route_confirmation == "ticket"
            regions = regions_for_route(
                ticket.get("origin_iata")
                if ticket and use_ticket_route
                else session.get("origin_iata"),
                ticket.get("destination_iata")
                if ticket and use_ticket_route
                else session.get("destination_iata"),
            )
            answer = policy_answer(
                answer_question,
                ticket,
                history,
                requested_airlines=payload.airlines,
                region=regions,
            )

    now = datetime.now(UTC).isoformat()
    with get_db() as db:
        db.execute(
            "INSERT INTO messages(id,session_id,role,content,status,sources_json,created_at) VALUES(?,?,?,?,?,?,?)",
            (f"usr_{uuid.uuid4().hex[:8]}", session_id, "user", masked, "received", "[]", now),
        )
        db.execute(
            "INSERT INTO messages(id,session_id,role,content,status,sources_json,created_at) VALUES(?,?,?,?,?,?,?)",
            (message_id, session_id, "assistant", answer["answer"], answer["status"],
             json.dumps(answer.get("sources", [])), now),
        )
        db.commit()
    logger.info(
        "chat_response",
        extra={
            "data": {
                "request_id": message_id,
                "route": route,
                "airlines_searched": [
                    result.get("airline_code")
                    for result in answer.get("results", [])
                ],
                "unavailable_airlines": [
                    code for code in find_airline_codes(masked)
                    if code not in {item["airline_code"] for item in airlines_in_library()}
                ],
                "retrieval_scores": [
                    source.get("score")
                    for source in answer.get("sources", [])
                    if source.get("score") is not None
                ],
                "gate_result": answer["status"],
                "model_primary": get_settings().groq_model_primary,
                "prompt_version": "v2",
                "elapsed_ms": round((time.perf_counter() - started_at) * 1000, 2),
            }
        },
    )
    return {"message_id": message_id, **answer}


@app.get("/v1/sessions/{session_id}/messages")
def get_messages(session_id: str, authorization: str = Header(...)):
    require_session(session_id, authorization)
    with get_db() as db:
        rows = db.execute(
            "SELECT id,role,content,status,sources_json,created_at FROM messages WHERE session_id=? ORDER BY created_at",
            (session_id,),
        ).fetchall()
    return [{"message_id": r["id"], "role": r["role"], "content": r["content"],
             "status": r["status"], "sources": json.loads(r["sources_json"] or "[]"),
             "created_at": r["created_at"]} for r in rows]


@app.post("/v1/messages/{message_id}/feedback", status_code=204)
def feedback(message_id: str, payload: FeedbackCreate, authorization: str = Header(...)):
    with get_db() as db:
        row = db.execute(
            "SELECT session_id,sources_json FROM messages WHERE id=? AND role='assistant'",
            (message_id,),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Message not found")
    require_session(row["session_id"], authorization)
    sources = json.loads(row["sources_json"] or "[]")
    supplied_ids = {
        str(source.get("id"))
        for source in sources
        if source.get("id") and source.get("id") != "ticket"
    }
    if any(chunk_id not in supplied_ids for chunk_id in payload.chunk_ids):
        raise HTTPException(422, "Feedback may reference only sources shown with this answer")
    chunk_ids = payload.chunk_ids or sorted(supplied_ids)
    with get_db() as db:
        db.execute(
            "INSERT OR REPLACE INTO ratings(message_id,helpful,chunk_ids,created_at) VALUES(?,?,?,?)",
            (message_id, int(payload.helpful), json.dumps(chunk_ids),
             datetime.now(UTC).isoformat()),
        )
        db.commit()


@app.delete("/v1/sessions/{session_id}", status_code=204)
def delete_session(session_id: str, authorization: str = Header(...)):
    require_session(session_id, authorization)
    with get_db() as db:
        db.execute(
            "DELETE FROM ratings WHERE message_id IN "
            "(SELECT id FROM messages WHERE session_id=?)",
            (session_id,),
        )
        db.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
        db.execute("DELETE FROM usage WHERE session_id=?", (session_id,))
        db.execute("DELETE FROM request_usage WHERE session_id=?", (session_id,))
        db.execute("DELETE FROM sessions WHERE id=?", (session_id,))
        db.commit()


@app.get("/v1/airports")
def airports(q: str = ""):
    return search_airports(q)


@app.get("/v1/airlines")
def airlines():
    return airlines_in_library()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    init_db()
    from src.rag.store import get_qdrant

    try:
        get_qdrant().get_collections()
    except Exception as error:
        raise HTTPException(503, "A required service is not ready") from error
    return {"status": "ready"}
