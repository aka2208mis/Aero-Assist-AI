import pytest

import src.api.app  # noqa: F401  (loads the modules in the order the app does)
from src.ticket.extractor import extract_fields


@pytest.mark.parametrize(
    ("text", "code", "number"),
    [
        ("Flight 6E 2134 DEL to BOM", "6E", "6E 2134"),
        ("Flight 6E-204 DEL to BOM", "6E", "6E 204"),
        ("Flight AI 805 DEL to BOM", "AI", "AI 805"),
        ("Seat 16E 2027-01-18T09:30 QP 1102", "QP", "QP 1102"),
    ],
)
def test_flight_code_is_read_from_the_ticket(text, code, number):
    fields = extract_fields(text)

    assert fields.airline_code == code
    assert fields.flight_number == number
