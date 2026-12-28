import pytest

from src.api.app import _ticket_answer

TICKET = {
    "airline_code": "XBK",
    "flight_number": "XBK 204",
    "seat": "12A",
    "cabin_class": "economy",
    "baggage_allowance": "15 kg",
    "departure_local": "2027-01-18T09:30",
    "arrival_local": "2027-01-18T11:45",
}


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("What is my flight number?", "XBK 204"),
        ("What is my seat number?", "12A"),
        ("What cabin am I in?", "economy"),
        ("What class is my ticket?", "economy"),
        ("What baggage allowance is on my ticket?", "15 kg"),
        ("When does my flight leave?", "2027-01-18T09:30"),
        ("What time do I land?", "2027-01-18T11:45"),
    ],
)
def test_ticket_details_are_answered_from_the_ticket(question, expected):
    assert _ticket_answer(question, TICKET)["answer"] == expected


@pytest.mark.parametrize(
    "question",
    [
        "How much cabin baggage can I take?",
        "What is my cabin baggage allowance?",
        "How many minutes before departure does online check-in close?",
        "How much luggage is allowed in business class?",
        "Can I change my seat?",
        "What is the fee if my bag is overweight?",
        "What happens if I miss my departure?",
    ],
)
def test_policy_questions_are_not_answered_from_the_ticket(question):
    assert _ticket_answer(question, TICKET) is None
