import csv
from pathlib import Path

from src.rag.airlines import AIRLINE_NAMES, find_airline_codes, select_airlines


def test_airline_aliases_include_short_names_and_codes():
    assert find_airline_codes("Akasa and SpiceJet") == ["QP", "SG"]
    assert find_airline_codes("What does DGCA require?") == ["ALL"]
    assert find_airline_codes("What is IndiGo's baggage limit?") == ["6E"]
    assert find_airline_codes("Compare Air India with Indigo") == ["AI", "6E"]


def test_default_selection_uses_ticket_or_all_library_airlines():
    available = ["DL", "QP", "SG"]

    assert select_airlines("How much baggage?", "QP", available) == ["QP"]
    assert select_airlines("How much baggage?", None, available) == ["DL", "QP", "SG"]


def test_general_documents_answer_when_no_airline_is_covered():
    assert select_airlines("How much baggage?", None, ["ALL"]) == ["ALL"]
    assert select_airlines("How much baggage?", None, ["ALL", "QP"]) == ["QP"]
    assert select_airlines("How much baggage?", None, []) == []


def test_followup_reuses_airlines_from_previous_comparison():
    history = [
        {
            "role": "assistant",
            "content": "Akasa Air: one item. SpiceJet: two items.",
            "sources": [
                {"airline_code": "QP"},
                {"airline_code": "SG"},
            ],
        }
    ]

    assert select_airlines(
        "What about on international flights?",
        None,
        ["DL", "QP", "SG"],
        history,
    ) == ["QP", "SG"]


def test_every_listed_source_exists_and_its_airline_is_recognised():
    root = Path(__file__).resolve().parents[1]
    with (root / "ingest" / "sources.csv").open(encoding="utf-8-sig", newline="") as file:
        sources = list(csv.DictReader(file))
    for source in sources:
        assert (root / source["path"]).is_file()
        assert source["airline_code"] in AIRLINE_NAMES
        assert source["region"]
