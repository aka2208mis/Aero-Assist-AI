from src.flights.service import (
    clean_response,
    describe_flight,
    describe_flights,
    filter_flights,
    sample_response,
)


def test_describe_flights_names_the_cheapest_with_details():
    result = filter_flights(
        sample_response("DEL", "BOM", "2027-02-14", "economy"), sort="price"
    )
    answer = describe_flights(result, "price")
    assert answer.startswith(
        "Cheapest: Example Air (XA 123): DEL 14 Feb 09:30 to BOM 14 Feb 11:40, "
        "2h 10m, non-stop, INR 5,400"
    )
    assert "- Sample Airways (SA 451)" in answer
    assert "Sample data, not live prices" in answer


def test_describe_flights_does_not_claim_a_winner_without_data():
    result = sample_response("DEL", "BOM", "2027-02-14", "economy")
    for flight in result["flights"]:
        flight.update(price=None, duration_minutes=0, departure_local=None)
    for sort in ("price", "duration", "departure"):
        answer = describe_flights(filter_flights(result, sort=sort), sort)
        assert answer.startswith("Matching flights:")
        assert "price not available" in answer


def test_describe_flights_limits_long_lists():
    result = sample_response("DEL", "BOM", "2027-02-14", "economy")
    result["flights"] *= 4
    answer = describe_flights(result)
    assert answer.count("\n- ") == 5
    assert "Showing 5 of 8 matching flights." in answer


def test_describe_flight_marks_missing_values_unavailable():
    answer = describe_flight({})

    assert "Airline not available" in answer
    assert "Departure airport not available time not available" in answer
    assert "Arrival airport not available time not available" in answer
    assert "duration not available" in answer
    assert "stops not available" in answer
    assert "price not available" in answer


def test_filter_flights_sorts_missing_durations_and_departures_last():
    result = {"flights": [
        {"option_id": "missing", "duration_minutes": None, "departure_local": None},
        {"option_id": "available", "duration_minutes": 120,
         "departure_local": "2027-02-14T09:30"},
        {"option_id": "zero", "duration_minutes": 0, "departure_local": ""},
        {"option_id": "empty", "duration_minutes": "", "departure_local": None},
    ]}

    by_duration = filter_flights(result, sort="duration")["flights"]
    by_departure = filter_flights(result, sort="departure")["flights"]

    assert [flight["option_id"] for flight in by_duration] == [
        "available", "missing", "zero", "empty"
    ]
    assert [flight["option_id"] for flight in by_departure] == [
        "available", "missing", "zero", "empty"
    ]


def test_clean_response_drops_booking_tokens():
    payload = {
        "best_flights": [{
            "total_duration": 130,
            "price": 5400,
            "booking_token": "secret",
            "flights": [{
                "airline": "Example Air",
                "flight_number": "XA 123",
                "departure_airport": {"id": "DEL", "time": "2027-02-14T09:30"},
                "arrival_airport": {"id": "BOM", "time": "2027-02-14T11:40"},
            }],
        }],
        "search_parameters": {"currency": "INR"},
    }
    result = clean_response(payload, "DEL", "BOM", "2027-02-14", "economy")
    assert "booking_token" not in str(result)
    assert result["flights"][0]["price"] == 5400


def test_filter_flights_sorts_missing_prices_last():
    result = {"flights": [
        {"option_id": "a", "price": None, "duration_minutes": 100, "stops": 1, "departure_local": "x",
         "airlines": ["A"], "flight_numbers": [], "departure_airport": "DEL", "arrival_airport": "BOM",
         "arrival_local": "x", "currency": "INR"},
        {"option_id": "b", "price": 3000, "duration_minutes": 200, "stops": 0, "departure_local": "y",
         "airlines": ["B"], "flight_numbers": [], "departure_airport": "DEL", "arrival_airport": "BOM",
         "arrival_local": "y", "currency": "INR"},
    ]}
    filtered = filter_flights(result, sort="price")
    assert filtered["flights"][0]["option_id"] == "b"
