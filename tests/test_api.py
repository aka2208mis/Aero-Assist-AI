from fastapi.testclient import TestClient

from src.api.app import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_session_and_flight_flow():
    created = client.post("/v1/sessions", json={
        "name": "Test Traveller",
        "origin_iata": "DEL",
        "destination_iata": "BOM",
    })
    assert created.status_code == 201
    body = created.json()
    headers = {"Authorization": f"Bearer {body['session_token']}"}
    searched = client.post(
        f"/v1/sessions/{body['session_id']}/flight-searches",
        headers=headers,
        json={"origin_iata": "DEL", "destination_iata": "BOM",
              "travel_date": "2027-12-27", "cabin_class": "economy"},
    )
    assert searched.status_code == 200
    assert searched.json()["status"] in ("flights_found", "no_flights_found", "search_unavailable")
    asked = client.post(
        f"/v1/sessions/{body['session_id']}/messages",
        headers=headers,
        json={"content": "Which flight is cheapest?"},
    )
    assert asked.status_code == 200
    if searched.json()["flights"]:
        assert searched.json()["flights"][0]["flight_numbers"][0] in asked.json()["answer"]
    history = client.get(
        f"/v1/sessions/{body['session_id']}/messages",
        headers=headers,
    )
    assert [message["role"] for message in history.json()] == ["user", "assistant"]
