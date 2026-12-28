import json
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from src.core.config import get_settings
from src.core.database import get_db
from src.core.limits import reserve_global_flight_search, reserve_session_flight_search

NOTICE = "Prices may change. View only."


def cache_key(origin: str, destination: str, travel_date: str, cabin: str, currency: str = "INR") -> str:
    return f"{origin}|{destination}|{travel_date}|{cabin}|{currency}"


def clean_response(payload: dict[str, Any], origin: str, destination: str,
                  travel_date: str, cabin: str) -> dict[str, Any]:
    flights = []
    best_flights = payload.get("best_flights") or []
    other_flights = payload.get("other_flights") or []
    for index, item in enumerate(best_flights + other_flights, 1):
        legs = item.get("flights", [])
        first = legs[0] if legs else {}
        last = legs[-1] if legs else {}
        airlines = list(dict.fromkeys(leg.get("airline") for leg in legs if leg.get("airline")))
        numbers = [leg["flight_number"] for leg in legs if leg.get("flight_number")]
        raw_price = item.get("price")
        try:
            price = float(raw_price) if raw_price is not None else None
        except (TypeError, ValueError):
            price = None
        flights.append({
            "option_id": f"f{index}",
            "airlines": airlines,
            "flight_numbers": numbers,
            "departure_airport": first.get("departure_airport", {}).get("id", origin),
            "arrival_airport": last.get("arrival_airport", {}).get("id", destination),
            "departure_local": first.get("departure_airport", {}).get("time"),
            "arrival_local": last.get("arrival_airport", {}).get("time"),
            "duration_minutes": int(item.get("total_duration", 0)),
            "stops": max(0, len(legs) - 1),
            "price": price,
            "currency": payload.get("search_parameters", {}).get("currency", "INR"),
        })
    return {
        "status": "flights_found" if flights else "no_flights_found",
        "checked_at": datetime.now(UTC).isoformat(),
        "cached": False,
        "notice": NOTICE,
        "flights": flights,
        "route": {"origin": origin, "destination": destination, "date": travel_date, "cabin": cabin},
    }


def sample_response(
    origin: str,
    destination: str,
    travel_date: str,
    cabin: str,
    currency: str = "INR",
) -> dict[str, Any]:
    payload = clean_response({
        "best_flights": [
            {"total_duration": 130, "price": 5400, "flights": [
                {"airline": "Example Air", "flight_number": "XA 123",
                 "departure_airport": {"id": origin, "time": f"{travel_date}T09:30"},
                 "arrival_airport": {"id": destination, "time": f"{travel_date}T11:40"}}
            ]},
            {"total_duration": 155, "price": 6200, "flights": [
                {"airline": "Sample Airways", "flight_number": "SA 451",
                 "departure_airport": {"id": origin, "time": f"{travel_date}T13:15"},
                 "arrival_airport": {"id": destination, "time": f"{travel_date}T15:50"}}
            ]},
        ],
        "search_parameters": {"currency": currency},
    }, origin, destination, travel_date, cabin)
    payload["notice"] = "Sample data, not live prices. Prices may change. View only."
    return payload


def search_flights(
    origin: str,
    destination: str,
    travel_date: str,
    cabin: str = "economy",
    no_cache: bool = False,
    session_id: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    key = cache_key(origin, destination, travel_date, cabin, settings.flight_currency)
    if not no_cache:
        with get_db() as db:
            row = db.execute("SELECT response_json, checked_at FROM flight_cache WHERE cache_key=?", (key,)).fetchone()
        if row:
            age = datetime.now(UTC) - datetime.fromisoformat(row["checked_at"])
            if age < timedelta(hours=settings.flight_cache_hours):
                result = json.loads(row["response_json"])
                result["cached"] = True
                return result

    if not settings.flight_search_enabled:
        return _unavailable(origin, destination, travel_date, cabin, "Flight search is turned off.")
    if not settings.sample_data_mode and not settings.serpapi_api_key:
        return _unavailable(origin, destination, travel_date, cabin, "Flight search is not configured.")
    if session_id and not reserve_session_flight_search(session_id):
        return {
            "status": "search_unavailable",
            "error_code": "session_limit",
            "checked_at": datetime.now(UTC).isoformat(),
            "cached": False,
            "notice": "This session has reached its daily flight-search limit.",
            "flights": [],
            "route": {"origin": origin, "destination": destination,
                      "date": travel_date, "cabin": cabin},
        }
    if settings.sample_data_mode:
        result = sample_response(
            origin, destination, travel_date, cabin, settings.flight_currency
        )
    else:
        limit = reserve_global_flight_search()
        if limit:
            limit_name = "monthly" if limit == "monthly" else "hourly"
            return _unavailable(
                origin,
                destination,
                travel_date,
                cabin,
                f"The shared {limit_name} flight-search limit has been reached.",
                error_code=f"{limit}_limit",
            )
        travel_classes = {"economy": 1, "premium_economy": 2, "business": 3, "first": 4}
        try:
            response = httpx.get("https://serpapi.com/search", params={
                "engine": "google_flights", "type": 2, "departure_id": origin,
                "arrival_id": destination, "outbound_date": travel_date,
                "travel_class": travel_classes[cabin], "currency": settings.flight_currency, "adults": 1,
                "api_key": settings.serpapi_api_key,
            }, timeout=20)
            response.raise_for_status()
            api_result = response.json()
            if not isinstance(api_result, dict) or api_result.get("error"):
                return _unavailable(origin, destination, travel_date, cabin, "Flight search is unavailable right now.")
            result = clean_response(api_result, origin, destination, travel_date, cabin)
        except (httpx.HTTPError, ValueError):
            return _unavailable(origin, destination, travel_date, cabin, "Flight search is unavailable right now.")

    with get_db() as db:
        db.execute(
            "INSERT OR REPLACE INTO flight_cache(cache_key,response_json,checked_at) VALUES(?,?,?)",
            (key, json.dumps(result), datetime.now(UTC).isoformat()),
        )
        db.commit()
    return result


def _unavailable(
    origin: str,
    destination: str,
    travel_date: str,
    cabin: str,
    notice: str,
    error_code: str | None = None,
) -> dict[str, Any]:
    result = {
        "status": "search_unavailable",
        "checked_at": datetime.now(UTC).isoformat(),
        "cached": False,
        "notice": notice,
        "flights": [],
        "route": {"origin": origin, "destination": destination,
                  "date": travel_date, "cabin": cabin},
    }
    if error_code:
        result["error_code"] = error_code
    return result


def _format_time(value: str | None) -> str:
    if not isinstance(value, str) or not value:
        return "time not available"
    try:
        return datetime.fromisoformat(value).strftime("%d %b %H:%M")
    except ValueError:
        return value


def describe_flight(flight: dict[str, Any]) -> str:
    airlines = flight.get("airlines") or []
    if isinstance(airlines, str):
        airlines = [airlines]
    name = ", ".join(airlines) or "Airline not available"
    numbers = ", ".join(flight.get("flight_numbers") or [])
    if numbers:
        name += f" ({numbers})"
    minutes = flight.get("duration_minutes")
    if isinstance(minutes, (int, float)) and minutes > 0:
        minutes = int(minutes)
        duration = f"{minutes // 60}h {minutes % 60:02d}m"
    else:
        duration = "duration not available"
    stops = flight.get("stops")
    if isinstance(stops, (int, float)):
        stops_text = "non-stop" if stops == 0 else f"{stops} stop{'s' if stops > 1 else ''}"
    else:
        stops_text = "stops not available"
    price = flight.get("price")
    try:
        price_text = (
            f"{flight.get('currency') or 'Currency not available'} {float(price):,.0f}"
            if price is not None
            else "price not available"
        )
    except (TypeError, ValueError):
        price_text = "price not available"
    return (
        f"{name}: {flight.get('departure_airport') or 'Departure airport not available'} "
        f"{_format_time(flight.get('departure_local'))}"
        f" to {flight.get('arrival_airport') or 'Arrival airport not available'} "
        f"{_format_time(flight.get('arrival_local'))},"
        f" {duration}, {stops_text}, {price_text}"
    )


def describe_flights(result: dict[str, Any], sort: str | None = None, limit: int = 5) -> str:
    """Write filtered, sorted flights as a plain-text chat reply."""
    flights = result.get("flights") or []
    lines = [describe_flight(flight) for flight in flights[:limit]]
    # Only name a winner when the value it was ranked on is actually known.
    label, field = {
        "price": ("Cheapest", "price"),
        "duration": ("Fastest", "duration_minutes"),
        "departure": ("Earliest", "departure_local"),
        "stops": ("Fewest stops", "stops"),
    }.get(sort, (None, None))
    first_value = flights[0].get(field) if flights and field else None
    if label and first_value not in (None, "") and not (
        sort == "duration" and first_value == 0
    ):
        parts = [f"{label}: {lines[0]}"]
        if lines[1:]:
            parts.append("Other options:\n" + "\n".join(f"- {line}" for line in lines[1:]))
    else:
        parts = ["Matching flights:\n" + "\n".join(f"- {line}" for line in lines)]
    if len(flights) > limit:
        parts.append(f"Showing {limit} of {len(flights)} matching flights.")
    parts.append(result.get("notice") or NOTICE)
    return "\n\n".join(parts)


def filter_flights(result:dict[str, Any], sort: str | None = None,
                   max_stops: int | None = None, airline: str | None = None) -> dict[str, Any]:
    flights = list(result.get("flights", []))
    if max_stops is not None:
        flights = [
            f for f in flights
            if f.get("stops") is not None and f["stops"] <= max_stops
        ]
    if airline:
        flights = [
            f for f in flights
            if any(airline.lower() in a.lower() for a in f.get("airlines") or [])
        ]
    if sort == "price":
        flights.sort(key=lambda f: (f.get("price") is None, f.get("price") or 0))
    elif sort == "duration":
        def duration_sort_key(flight: dict[str, Any]) -> tuple[bool, int | float]:
            duration = flight.get("duration_minutes")
            missing = not isinstance(duration, (int, float)) or duration <= 0
            return missing, duration if not missing else 0

        flights.sort(key=duration_sort_key)
    elif sort == "departure":
        flights.sort(
            key=lambda f: (not f.get("departure_local"), f.get("departure_local") or "")
        )
    elif sort == "stops":
        flights.sort(
            key=lambda f: (f.get("stops") is None, f.get("stops") or 0)
        )
    elif sort == "airline":
        flights.sort(key=lambda f: (f.get("airlines") or [""])[0].casefold())
    return {**result, "status": "flight_results", "flights": flights}
