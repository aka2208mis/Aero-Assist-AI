import os
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")
TICKET_EDITOR_KEYS = (
    "ticket_airline_name",
    "ticket_airline_code",
    "ticket_flight_number",
    "ticket_seat",
    "ticket_origin",
    "ticket_destination",
    "ticket_departure",
    "ticket_arrival",
    "ticket_cabin",
    "ticket_fare_type",
    "ticket_baggage",
    "ticket_booking_reference",
    "ticket_route_choice",
)

st.set_page_config(page_title="AeroAssist AI", layout="wide")

css_path = Path(__file__).resolve().parent / "styles.css"
st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

if "session" not in st.session_state:
    st.session_state.session = None
if "flights" not in st.session_state:
    st.session_state.flights = None
if not st.session_state.get("traveler_name"):
    st.session_state.traveler_name = "Traveller"
if "policy_airline_codes" not in st.session_state:
    st.session_state.policy_airline_codes = []
if "ticket_read_failed" not in st.session_state:
    st.session_state.ticket_read_failed = False
if "ticket_upload_version" not in st.session_state:
    st.session_state.ticket_upload_version = 0
if st.session_state.pop("clear_ticket_upload", False):
    st.session_state.ticket_upload_version += 1
    st.session_state["ticket_consent"] = False

route_override = st.session_state.pop("route_override", None)
if route_override:
    st.session_state["origin_airport"] = route_override["origin"]
    st.session_state["destination_airport"] = route_override["destination"]
    st.session_state["travel_date"] = route_override["travel_date"]


def api(method: str, path: str, **kwargs):
    session = st.session_state.session
    headers = kwargs.pop("headers", {})
    if session:
        headers["Authorization"] = f"Bearer {session['session_token']}"
    try:
        response = httpx.request(method, API_URL + path, headers=headers, timeout=30, **kwargs)
        if response.status_code >= 400:
            if "/flight-searches" in path:
                st.error("Flight search isn't available right now. You can still upload a ticket or ask a question.")
            elif path.endswith("/ticket"):
                st.error("We couldn't read this ticket. Try a clearer photo or a PDF.")
            else:
                st.error("The request couldn't be completed. Please try again.")
            return None
        if response.status_code == 204:
            return {}
        return response.json()
    except httpx.HTTPError:
        if "/flight-searches" in path:
            st.error("Flight search isn't available right now. You can still upload a ticket or ask a question.")
        elif path.endswith("/ticket"):
            st.error("Ticket reading isn't available right now. You can still ask a question.")
        else:
            st.error("The service is unavailable right now.")
        return None


def ensure_session(
    origin_iata: str | None = None,
    destination_iata: str | None = None,
    travel_date: date | None = None,
) -> bool:
    if st.session_state.session:
        return True
    session = api("POST", "/v1/sessions", json={
        "name": st.session_state.traveler_name,
        "origin_iata": origin_iata,
        "destination_iata": destination_iata,
        "travel_date": travel_date.isoformat() if travel_date else None,
    })
    if not session:
        return False
    st.session_state.session = session
    return True


if not st.session_state.session:
    ensure_session()


def display_time(value: str | None) -> str:
    if not value:
        return "Not found"
    try:
        return datetime.fromisoformat(value).strftime("%H:%M")
    except ValueError:
        return value


def display_date(value: str | None) -> str:
    if not value:
        return "Not found"
    try:
        return datetime.fromisoformat(value).strftime("%d %b %Y")
    except ValueError:
        return "Not found"


with st.container(key="top-bar"):
    st.markdown(
        '<nav class="aa-top-nav" aria-label="Page navigation">'
        '<div class="aa-brand">AeroAssist AI</div>'
        '<div class="aa-nav">'
        '<a href="#flights-section">Flights</a>'
        '<a href="#ticket-section">Your ticket</a>'
        '<a href="#ask-aeroassist">Ask</a>'
        '</div></nav>',
        unsafe_allow_html=True,
    )
    if st.session_state.session:
        with st.container(key="delete-session-action"):
            if st.button("Delete my data", key="delete_session_top"):
                api("DELETE", f"/v1/sessions/{st.session_state.session['session_id']}")
                for key in list(st.session_state.keys()):
                    del st.session_state[key]
                st.rerun()

with st.container(key="hero-section"):
    hero_copy, hero_art = st.columns([1, 1], gap="large", vertical_alignment="center")
    with hero_copy:
        st.markdown(
            '<div class="aa-hero-copy"><h1>Know your flight<br>before you fly.</h1>'
            '<p>Compare flights and prices, then upload your ticket and ask anything about your trip.</p>'
            '<div class="aa-hero-links"><a class="aa-primary-link" href="#search-strip">Search flights</a>'
            '<a class="aa-secondary-link" href="#ticket-section">Upload a ticket</a></div></div>',
            unsafe_allow_html=True,
        )
    with hero_art:
        st.markdown(
            '<div class="aa-hero-art" aria-hidden="true">'
            '<svg viewBox="0 0 640 360" role="presentation" xmlns="http://www.w3.org/2000/svg">'
            '<path class="aa-route" d="M75 248 C180 90 300 298 420 150 S520 94 558 112"/>'
            '<path class="aa-plane" d="m548 105 53-18-22 49-9-18-22-13Z"/>'
            '<path class="aa-plane-mark" d="m570 118 18-21"/>'
            '</svg></div>',
            unsafe_allow_html=True,
        )

with st.container(key="search-strip"):
    st.markdown('<span id="search-strip" class="aa-anchor"></span>', unsafe_allow_html=True)
    airports = api("GET", "/v1/airports?q=") or []
    airport_options = [f"{a['iata']} — {a['city']} ({a['name']})" for a in airports]
    for ticket_airport in st.session_state.get("ticket_route_options", []):
        if ticket_airport not in airport_options:
            airport_options.append(ticket_airport)
    search_cols = st.columns([2, 2, 1.35, 1.35, 1.2], vertical_alignment="bottom")
    with search_cols[0]:
        origin = st.selectbox("From", options=airport_options, key="origin_airport") if airport_options else st.text_input("From (IATA)", "DEL")
    with search_cols[1]:
        destination = st.selectbox(
            "To", options=airport_options, index=min(1, len(airport_options) - 1), key="destination_airport"
        ) if airport_options else st.text_input("To (IATA)", "BOM")
    with search_cols[2]:
        travel_date = st.date_input(
            "Travel date",
            value=date.today() + timedelta(days=7),
            min_value=date.today(),
            key="travel_date",
        )
    with search_cols[3]:
        cabin = st.selectbox("Cabin", ["economy", "premium_economy", "business", "first"])
    with search_cols[4], st.container(key="search-action"):
        search_clicked = st.button(
            "Search flights", type="primary", use_container_width=True,
            key="search_flights", disabled=not st.session_state.session,
        )

search_failed = False
if search_clicked:
    origin_iata = origin.split(" ", 1)[0] if " — " in origin else origin.strip().upper()
    destination_iata = destination.split(" ", 1)[0] if " — " in destination else destination.strip().upper()
    if origin_iata == destination_iata:
        st.error("Source and destination must differ")
    elif ensure_session(origin_iata, destination_iata, travel_date):
        st.session_state.flights = None
        st.session_state.search_route = {
            "origin": origin_iata,
            "destination": destination_iata,
            "travel_date": travel_date,
            "cabin": cabin,
        }
        with st.spinner("Finding flights"):
            result = api(
                "POST",
                f"/v1/sessions/{st.session_state.session['session_id']}/flight-searches",
                json={
                    "origin_iata": origin_iata,
                    "destination_iata": destination_iata,
                    "travel_date": travel_date.isoformat(),
                    "cabin_class": cabin,
                    "no_cache": False,
                },
            )
        if result:
            st.session_state.flights = result
            st.session_state["show_more_flights"] = False
        else:
            search_failed = True

flights_col, chat_col = st.columns([1, 1], gap="large")

with flights_col.container(key="flights-section"):
    st.markdown('<span id="flights-section" class="aa-anchor"></span>', unsafe_allow_html=True)
    title_col, sort_col, stops_col, airline_col = st.columns(
        [2.4, 1.2, 1.1, 1.4], vertical_alignment="center"
    )
    with title_col:
        st.subheader("Available flights")
    with sort_col:
        sort_choice = st.selectbox(
            "Sort",
            ["Cheapest", "Fastest", "Earliest", "Fewest stops", "Airline"],
            key="flight_sort",
        )
    with stops_col:
        stops_choice = st.selectbox(
            "Stops",
            ["Any", "Non-stop", "1 or fewer"],
            key="flight_stops_filter",
        )
    with airline_col:
        loaded_for_filter = st.session_state.flights
        available_flight_airlines = sorted(
            {
                name
                for flight in (loaded_for_filter or {}).get("flights", [])
                for name in flight.get("airlines", [])
            }
        )
        airline_choice = st.selectbox(
            "Airline",
            ["Any", *available_flight_airlines],
            key="flight_airline_filter",
        )

    loaded_result = st.session_state.flights
    if loaded_result is None:
        if not search_failed:
            st.caption("Enter your route and date to see flights.")
    elif loaded_result.get("status") == "search_unavailable":
        st.error("Flight search isn't available right now. You can still upload a ticket or ask a question.")
    elif not loaded_result.get("flights"):
        st.caption("No flights found for this route and date. Try another date.")
    else:
        flights = list(loaded_result["flights"])
        if stops_choice == "Non-stop":
            flights = [flight for flight in flights if flight.get("stops") == 0]
        elif stops_choice == "1 or fewer":
            flights = [flight for flight in flights if flight.get("stops", 99) <= 1]
        if airline_choice != "Any":
            flights = [
                flight for flight in flights
                if airline_choice in flight.get("airlines", [])
            ]
        if sort_choice == "Cheapest":
            flights.sort(key=lambda flight: (
                flight.get("price") is None,
                flight.get("price") if flight.get("price") is not None else 0,
            ))
        elif sort_choice == "Fastest":
            flights.sort(key=lambda flight: flight.get("duration_minutes", float("inf")))
        elif sort_choice == "Earliest":
            flights.sort(key=lambda flight: flight.get("departure_local") or "")
        elif sort_choice == "Fewest stops":
            flights.sort(key=lambda flight: flight.get("stops", float("inf")))
        else:
            flights.sort(
                key=lambda flight: (
                    (flight.get("airlines") or [""])[0].casefold()
                )
            )

        known_prices = [flight["price"] for flight in flights if flight.get("price") is not None]
        lowest_price = min(known_prices) if known_prices else None
        visible_count = len(flights) if st.session_state.get("show_more_flights") else 6

        for index, flight in enumerate(flights[:visible_count]):
            row_key = f"flight-row-{index}" + ("-lowest" if flight.get("price") == lowest_price else "")
            with st.container(key=row_key):
                time_col, price_col = st.columns([3, 1], vertical_alignment="center")
                departure = display_time(flight.get("departure_local"))
                arrival = display_time(flight.get("arrival_local"))
                airline_names = ", ".join(flight.get("airlines", [])) or "Not found"
                flight_numbers = ", ".join(flight.get("flight_numbers", []))
                duration = flight.get("duration_minutes")
                duration_text = f"{duration} min" if duration is not None else "Duration not found"
                if flight_numbers:
                    duration_text = f"{flight_numbers} · {duration_text}"
                stops = flight.get("stops")
                stops_text = "Stops not found" if stops is None else (
                    "Non-stop" if stops == 0 else f"{stops} stop(s)"
                )
                with time_col:
                    with st.container(key=f"flight-time-{index}"):
                        st.text(f"{departure} – {arrival}")
                    with st.container(key=f"flight-meta-{index}"):
                        st.text(f"{airline_names} · {duration_text} · {stops_text}")
                    if lowest_price is not None and flight.get("price") == lowest_price:
                        with st.container(key=f"flight-lowest-{index}"):
                            st.text("Lowest price")
                with price_col:
                    price = (
                        f"{flight.get('currency', 'INR')} {flight['price']:,.2f}"
                        if flight.get("price") is not None
                        else "Price unavailable"
                    )
                    with st.container(key=f"flight-price-{index}"):
                        st.text(price)

        if (
            len(flights) > 6
            and not st.session_state.get("show_more_flights")
            and st.button("Show more", key="show_more_flights_button")
        ):
            st.session_state["show_more_flights"] = True
            st.rerun()

        st.caption("Prices may change. View only, no booking.")
        if loaded_result.get("notice") and "Sample data" in loaded_result["notice"]:
            st.caption(loaded_result["notice"])
        st.caption(f"Prices checked: {loaded_result.get('checked_at', 'Not available')}")

    if loaded_result and loaded_result.get("route") and st.button("Refresh prices", key="refresh_prices"):
        route = loaded_result["route"]
        refreshed = api(
            "POST",
            f"/v1/sessions/{st.session_state.session['session_id']}/flight-searches",
            json={
                "origin_iata": route["origin"],
                "destination_iata": route["destination"],
                "travel_date": route["date"],
                "cabin_class": route["cabin"],
                "no_cache": True,
            },
        )
        if refreshed:
            st.session_state.flights = refreshed
            st.session_state["show_more_flights"] = False
            st.rerun()

with chat_col.container(key="ask-aeroassist"):
    st.markdown('<span id="ask-aeroassist" class="aa-anchor"></span>', unsafe_allow_html=True)
    st.subheader("Ask AeroAssist")
    if not st.session_state.session:
        st.caption("Ask about the flights, your ticket or airline rules.")
    else:
        library = api("GET", "/v1/airlines") or []
        if not st.session_state.get("greeting_shown"):
            greeting = "Hello!"
            route = st.session_state.get("search_route")
            if route:
                greeting += (
                    f" Your search route is {route['origin']} to "
                    f"{route['destination']} on {route['travel_date']}."
                )
            st.markdown(greeting)
            covered = [
                item["airline_name"]
                for item in library
                if item.get("airline_code") != "ALL"
            ]
            if covered:
                st.caption("Policy library: " + ", ".join(covered))
            st.session_state.greeting_shown = True

        airline_labels = {
            item["airline_code"]: item["airline_name"]
            for item in library
            if item.get("airline_code") != "ALL"
        }
        if airline_labels:
            st.multiselect(
                "Limit policy answers to selected airlines (optional)",
                options=list(airline_labels),
                format_func=lambda code: airline_labels[code],
                max_selections=4,
                key="policy_airline_codes",
                help="When empty, the assistant uses the airline in your ticket or searches all covered airlines.",
            )
        selected_airlines = st.session_state.get("policy_airline_codes") or None

        history = api(
            "GET",
            f"/v1/sessions/{st.session_state.session['session_id']}/messages",
        ) or []
        with st.container(height=460, border=True, key="chat-history"):
            if not history:
                st.caption("Ask about the flights, your ticket or airline rules.")
            for index, message in enumerate(history):
                role = message.get("role", "assistant")
                with st.container(key=f"chat-{role}-{index}"):
                    with st.chat_message(role, avatar=None):
                        st.text(message.get("content", ""))
                        if role == "assistant":
                            if message.get("status") == "flight_results":
                                st.caption("From flight results")
                            for source in message.get("sources", []):
                                title = source.get("title", "")
                                url = source.get("url", "")
                                if title == "From your ticket":
                                    st.caption("From your ticket")
                                elif url and title:
                                    st.link_button(title, url)
                                elif source.get("file_name") or title:
                                    source_label = source.get("file_name") or title
                                    if source.get("page_number"):
                                        source_label += f" · page {source['page_number']}"
                                    st.caption(
                                        source_label
                                    )
                                if source.get("last_checked"):
                                    st.caption(f"Last checked: {source['last_checked']}")
                    if role == "assistant":
                        feedback_cols = st.columns(2)
                        for helpful, label in ((True, "Helpful"), (False, "Not helpful")):
                            if feedback_cols[0 if helpful else 1].button(
                                label,
                                key=f"feedback-{message.get('message_id')}-{helpful}",
                            ):
                                api(
                                    "POST",
                                    f"/v1/messages/{message['message_id']}/feedback",
                                    json={
                                        "helpful": helpful,
                                        "chunk_ids": [
                                            source["id"]
                                            for source in message.get("sources", [])
                                            if source.get("id") != "ticket"
                                        ],
                                    },
                                )
                                st.rerun()

        suggestions = []
        if st.session_state.flights and st.session_state.flights.get("flights"):
            suggestions.extend(["Which is cheapest?", "Which flight is fastest?"])
        if st.session_state.get("ticket"):
            suggestions.extend([
                "What is my seat number?",
                "What baggage allowance is on my ticket?",
            ])
        for start in range(0, min(len(suggestions), 3), 2):
            suggestion_cols = st.columns(2)
            for offset, suggestion in enumerate(suggestions[start:start + 2]):
                with suggestion_cols[offset]:
                    if st.button(
                        suggestion,
                        key=f"suggested-question-{start + offset}",
                        use_container_width=True,
                    ):
                        reply = api(
                            "POST",
                            f"/v1/sessions/{st.session_state.session['session_id']}/messages",
                            json={
                                "content": suggestion,
                                "airlines": selected_airlines,
                            },
                        )
                        if reply:
                            st.rerun()

        st.caption("Your question")
        prompt = st.chat_input(
            "Type your question",
            max_chars=500,
            key="initial_question",
        )
        if prompt:
            reply = api(
                "POST",
                f"/v1/sessions/{st.session_state.session['session_id']}/messages",
                json={"content": prompt, "airlines": selected_airlines},
            )
            if reply:
                st.rerun()

with st.container(key="ticket-section"):
    st.markdown('<span id="ticket-section" class="aa-anchor"></span>', unsafe_allow_html=True)
    ticket_copy, ticket_details = st.columns([1, 1], gap="large", vertical_alignment="top")
    with ticket_copy:
        st.markdown(
            '<div class="aa-ticket-heading"><h2>Already booked? Bring your ticket.</h2>'
            '<p>Upload a PDF or photo, check the details, then ask about your flight.</p></div>',
            unsafe_allow_html=True,
        )
        with st.container(key="ticket-upload-controls"):
            if not st.session_state.session:
                st.caption("The service is unavailable right now. Refresh the page to try again.")
            else:
                st.markdown(
                    "Before upload: the PDF or image is read locally, and the original file is "
                    "discarded after extraction. Only the ticket fields you confirm (with "
                    "sensitive booking references excluded) and your question may be sent to "
                    "Groq. Confirmed fields and chat messages are deleted after 24 hours or "
                    "when you choose **Delete my data**."
                )
                uploaded = st.file_uploader(
                    "Upload a PDF or photo",
                    type=["pdf", "png", "jpg", "jpeg"],
                    key=f"ticket_upload_{st.session_state.ticket_upload_version}",
                )
                consent = st.checkbox(
                    "I consent to local processing of this ticket",
                    key="ticket_consent",
                )
                if uploaded and consent and st.button("Read ticket", key="read_ticket"):
                    ticket_result = api(
                        "POST",
                        f"/v1/sessions/{st.session_state.session['session_id']}/ticket",
                        files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type)},
                        data={"consent": "true"},
                    )
                    if ticket_result:
                        st.session_state.ticket = ticket_result
                        st.session_state.ticket_read_failed = False
                    else:
                        st.session_state.ticket = {
                            "fields": {
                                "airline_name": None,
                                "airline_code": None,
                                "flight_number": None,
                                "origin_iata": None,
                                "destination_iata": None,
                                "departure_local": None,
                                "arrival_local": None,
                                "cabin_class": None,
                                "fare_type": None,
                                "baggage_allowance": None,
                                "seat": None,
                                "booking_reference": None,
                            },
                            "segments": [],
                        }
                        st.session_state.ticket_read_failed = True
                    st.session_state.clear_ticket_upload = True
                    st.session_state.pop("saved_ticket", None)
                    for key in TICKET_EDITOR_KEYS:
                        st.session_state.pop(key, None)
                    st.rerun()

    with ticket_details:
        if st.session_state.get("ticket"):
            with st.container(key="ticket-boarding-pass"):
                st.markdown(
                    '<span class="aa-ticket-label">Your ticket</span>',
                    unsafe_allow_html=True,
                )
                if st.session_state.ticket_read_failed:
                    st.warning(
                        "We couldn't extract the ticket details. Enter them below, "
                        "or continue to chat without a ticket."
                    )
                fields = st.session_state.ticket["fields"]
                departure_local = fields.get("departure_local")
                details = [
                    ("Airline", fields.get("airline_name") or fields.get("airline_code")),
                    ("Flight", fields.get("flight_number")),
                    ("From", fields.get("origin_iata")),
                    ("To", fields.get("destination_iata")),
                    ("Date", display_date(departure_local) if departure_local else None),
                    ("Departure", display_time(departure_local) if departure_local else None),
                    ("Arrival", display_time(fields.get("arrival_local")) if fields.get("arrival_local") else None),
                    ("Seat", fields.get("seat")),
                    ("Cabin", fields.get("cabin_class")),
                    ("Fare type", fields.get("fare_type")),
                    ("Baggage", fields.get("baggage_allowance")),
                ]
                detail_columns = st.columns(2)
                for index, (label, value) in enumerate(details):
                    with detail_columns[index % 2]:
                        st.caption(label)
                        st.text(value or "Not found")

                with st.container(key="ticket-corrections"):
                    st.markdown("#### Confirm or correct ticket details")
                    left, right = st.columns(2)
                    fields["airline_name"] = left.text_input(
                        "Airline", fields.get("airline_name") or "", key="ticket_airline_name"
                    )
                    fields["airline_code"] = right.text_input(
                        "Airline code", fields.get("airline_code") or "", key="ticket_airline_code"
                    )
                    fields["flight_number"] = left.text_input(
                        "Flight number", fields.get("flight_number") or "", key="ticket_flight_number"
                    )
                    fields["seat"] = right.text_input(
                        "Seat", fields.get("seat") or "", key="ticket_seat"
                    )
                    fields["origin_iata"] = left.text_input(
                        "Origin IATA", fields.get("origin_iata") or "", key="ticket_origin"
                    )
                    fields["destination_iata"] = right.text_input(
                        "Destination IATA", fields.get("destination_iata") or "", key="ticket_destination"
                    )
                    fields["departure_local"] = left.text_input(
                        "Scheduled departure (local)", fields.get("departure_local") or "",
                        key="ticket_departure",
                    )
                    fields["arrival_local"] = right.text_input(
                        "Scheduled arrival (local)", fields.get("arrival_local") or "",
                        key="ticket_arrival",
                    )
                    cabin_options = ["", "economy", "premium_economy", "business", "first"]
                    current_cabin = fields.get("cabin_class") or ""
                    fields["cabin_class"] = left.selectbox(
                        "Cabin class",
                        cabin_options,
                        index=cabin_options.index(current_cabin)
                        if current_cabin in cabin_options else 0,
                        key="ticket_cabin",
                    ) or None
                    fields["fare_type"] = right.text_input(
                        "Fare type", fields.get("fare_type") or "", key="ticket_fare_type"
                    )
                    fields["baggage_allowance"] = left.text_input(
                        "Baggage allowance", fields.get("baggage_allowance") or "",
                        key="ticket_baggage",
                    )
                    fields["booking_reference"] = right.text_input(
                        "Booking reference (kept on this server only)",
                        fields.get("booking_reference") or "",
                        key="ticket_booking_reference",
                    )

                    search_route = st.session_state.get("search_route") or {}
                    search_origin = search_route.get("origin")
                    search_destination = search_route.get("destination")
                    ticket_origin = (fields.get("origin_iata") or "").strip().upper()
                    ticket_destination = (fields.get("destination_iata") or "").strip().upper()
                    route_differs = (
                        search_origin
                        and search_destination
                        and ticket_origin
                        and ticket_destination
                        and (
                            search_origin != ticket_origin
                            or search_destination != ticket_destination
                        )
                    )
                    route_confirmation = (
                        "ticket"
                        if not search_origin and ticket_origin and ticket_destination
                        else "search"
                    )
                    if route_differs:
                        st.warning(
                            f"Search route: {search_origin} to {search_destination}. "
                            f"Ticket route: {ticket_origin} to {ticket_destination}. "
                            "Choose which route is correct; the app will not choose silently."
                        )
                        route_choice = st.radio(
                            "Which route should AeroAssist use?",
                            [
                                "Choose a route",
                                "Use the search route",
                                "Use the ticket route",
                            ],
                            key="ticket_route_choice",
                        )
                        if route_choice == "Use the ticket route":
                            route_confirmation = "ticket"
                        elif route_choice == "Choose a route":
                            route_confirmation = None

                    confirmed = {key: value or None for key, value in fields.items()}
                    confirmed["airline_code"] = (
                        confirmed.get("airline_code") or ""
                    ).strip().upper() or None
                    confirmed["origin_iata"] = ticket_origin or None
                    confirmed["destination_iata"] = ticket_destination or None
                    confirm_clicked = st.button("Confirm ticket details")
                    # Hidden again once a field is edited, because the edit is not saved yet.
                    if not confirm_clicked and st.session_state.get("saved_ticket") == confirmed:
                        st.success("Ticket saved. You can now ask about it in the chat.")
                    if confirm_clicked:
                        if route_confirmation is None:
                            st.error("Choose which route is correct before continuing.")
                            st.stop()
                        saved = api(
                            "PUT",
                            f"/v1/sessions/{st.session_state.session['session_id']}/ticket",
                            json={
                                "fields": confirmed,
                                "segments": [],
                                "route_confirmation": route_confirmation,
                            },
                        )
                        if saved:
                            st.session_state.ticket["fields"] = confirmed
                            st.session_state.saved_ticket = dict(confirmed)
                            st.session_state.ticket_read_failed = False
                            if route_confirmation == "ticket":
                                origin_option = next(
                                    (
                                        option for option in airport_options
                                        if option.startswith(ticket_origin + " —")
                                    ),
                                    f"{ticket_origin} — Ticket airport",
                                )
                                destination_option = next(
                                    (
                                        option for option in airport_options
                                        if option.startswith(ticket_destination + " —")
                                    ),
                                    f"{ticket_destination} — Ticket airport",
                                )
                                st.session_state.ticket_route_options = [
                                    origin_option,
                                    destination_option,
                                ]
                                st.session_state.route_override = {
                                    "origin": origin_option,
                                    "destination": destination_option,
                                    "travel_date": st.session_state.get(
                                        "travel_date", date.today() + timedelta(days=7)
                                    ),
                                }
                                st.session_state.flights = None
                                st.session_state.search_route = {
                                    "origin": ticket_origin,
                                    "destination": ticket_destination,
                                    "travel_date": st.session_state.get(
                                        "travel_date", date.today() + timedelta(days=7)
                                    ),
                                }
                            st.rerun()
        else:
            st.markdown(
                '<div class="aa-boarding-pass"><span class="aa-ticket-label">Sample ticket</span>'
                '<span class="aa-sample-note">Example only · fictional details</span>'
                '<div class="aa-ticket-route"><span>DEL</span><i></i><span>BOM</span></div>'
                '<div class="aa-ticket-sample-grid">'
                '<div><small>Passenger</small><strong>Alex Morgan</strong></div>'
                '<div><small>Flight</small><strong>DEMO-204</strong></div>'
                '<div><small>Date</small><strong>18 Oct 2026</strong></div>'
                '<div><small>Seat</small><strong>12A</strong></div>'
                '</div></div>',
                unsafe_allow_html=True,
            )

st.markdown(
    '<footer class="aa-footer">Flight information and prices can change. '
    'AeroAssist AI is not affiliated with any airline. '
    'Confirm important details and prices with your airline.</footer>',
    unsafe_allow_html=True,
)
