from src.chat.router import FALLBACK, route_question


def test_ticket_fields_route_to_ticket_handling():
    assert route_question("What is my flight number?") == "policy"
    assert route_question("When does my flight leave?") == "policy"


def test_flight_price_and_policy_intents_stay_separate():
    assert route_question("Which flight is cheapest?") == "flight"
    assert route_question("Which is the cheapest flight?") == "flight"
    assert route_question("How much cabin baggage can I take?") == "policy"
    assert route_question("Can I cancel my flight?") == "policy"
    assert route_question("What if I miss my IndiGo flight?") == "policy"
    assert route_question("How much does it cost to change my booking?") == "both"
    assert route_question("What if my cheap flight is cancelled?") == "both"
    assert route_question("Can my child fly alone and what does it cost?") == "both"
    assert route_question("What is the price for extra luggage?") == "both"
    assert route_question("My flight was overbooked") == "policy"
    assert route_question("Will this fare drop next month?") == "template"
    assert route_question("Is my flight delayed right now?") == "template"


def test_booking_requests_are_separate_from_questions_about_bookings():
    from src.chat.router import BOOKING_TEMPLATE, template_reply

    for request in (
        "Book this flight",
        "Can I book a ticket?",
        "Please reserve a seat with extra baggage",
        "Is booking available?",
    ):
        assert template_reply(request) == BOOKING_TEMPLATE
        assert route_question(request) == "template"
    for question in (
        "Can I cancel my booking and get a refund?",
        "Can I change my reservation?",
        "How much hold baggage can I take?",
        "What is the refund policy if I book today?",
    ):
        assert template_reply(question) is None
        assert route_question(question) == "policy"


def test_unavailable_flight_status_returns_fixed_refusal():
    from src.chat.router import template_reply

    assert template_reply("Is my flight delayed right now?") == FALLBACK
