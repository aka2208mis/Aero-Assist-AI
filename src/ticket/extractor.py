import re

from src.api.schemas import TicketFields
from src.rag.airlines import airline_name
from src.ticket.mask import mask_ticket_text
from src.ticket.parser import extract_ticket_text


def extract_fields(text: str) -> TicketFields:
    clean = mask_ticket_text(text)
    # IndiGo's code, 6E, starts with a digit.
    flight = re.search(r"\b(6E|[A-Z]{2,3})\s*[- ]?(\d{2,4}[A-Z]?)\b", clean)
    route = re.findall(r"\b[A-Z]{3}\b", clean)
    cabin_match = re.search(r"\b(premium economy|premium_economy|economy|business|first)\b", clean, re.IGNORECASE)
    cabin = None
    if cabin_match:
        cabin = cabin_match.group(1).lower().replace(" ", "_")
    iso_time = re.findall(r"\b\d{4}-\d{2}-\d{2}T\d{2}:\d{2}\b", clean)
    seat = re.search(r"\b(?:seat|seat no\.?)\s*[:\-]?\s*([0-9]{1,3}[A-Z])\b", clean, re.IGNORECASE)
    baggage = re.search(r"(\d+\s*x\s*\d+\s*kg|\d+\s*kg)", clean, re.IGNORECASE)
    fields = {
        "airline_name": airline_name(flight.group(1)) if flight else None,
        "airline_code": flight.group(1) if flight else None,
        "flight_number": f"{flight.group(1)} {flight.group(2)}" if flight else None,
        "origin_iata": route[0] if len(route) >= 1 else None,
        "destination_iata": route[1] if len(route) >= 2 else None,
        "departure_local": iso_time[0] if iso_time else None,
        "arrival_local": iso_time[1] if len(iso_time) >= 2 else None,
        "cabin_class": cabin,
        "seat": seat.group(1).upper() if seat else None,
        "baggage_allowance": baggage.group(1) if baggage else None,
    }
    return TicketFields(**fields)


def read_ticket(file_bytes: bytes, filename: str) -> TicketFields:
    text = extract_ticket_text(file_bytes, filename)
    if not text.strip():
        raise ValueError("The ticket could not be read")
    return extract_fields(text)
