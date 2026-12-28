import re

_BOOKING_WORDS = re.compile(
    r"\b(book|booking|reserve|reservation|hold|payment)\b", re.IGNORECASE
)
_BOOKING_COMMAND = re.compile(
    r"^\W*(?:(?:please|can you|could you|would you)\s+)*(?:book|reserve)\b", re.IGNORECASE
)
_EXISTING_BOOKING_OR_POLICY = re.compile(
    r"\b(?:my|our|existing)\s+(?:booking|reservation|payment)\b|"
    r"\b(?:cancel\w*|refund\w*|chang(?:e|es|ing)|reschedul\w*|baggage|luggage|bags?|"
    r"check[- ]?in|boarding|missed|delay(?:s|ed)?|compensation|polic(?:y|ies)|rules?|"
    r"allowance)\b",
    re.IGNORECASE,
)


def is_booking_request(text: str) -> bool:
    """True when the user wants to make a booking, not ask about one or its rules."""
    if _BOOKING_COMMAND.search(text):
        return True
    return bool(_BOOKING_WORDS.search(text)) and not _EXISTING_BOOKING_OR_POLICY.search(text)


def classify_route(text: str) -> str:
    flight_words = r"\b(flight|flights|price|fare|cheap|cheapest|cost|non[- ]?stop|departure|arrival)\b"
    flight_intent = r"\b(price|fare|cheap|cheapest|cost|non[- ]?stop|available flights)\b"
    policy_words = (
        r"\b(baggage|luggage|bags?|check[- ]?in|boarding|refund|ticket|seat|cabin|miss|missed|"
        r"chang(?:e|es|ing)|pets?|dogs?|cats?|infants?|unaccompanied|alone|pregnan(?:t|cy)|"
        r"wheelchairs?|overbooked|no[- ]?show|"
        r"compensation|delay|delayed|cancel(?:led|ed)?|cancellation|airline rule|policy)\b"
    )
    ticket_reference = r"\b(?:my|this)\s+(?:ticket|flight(?: number| time)?|seat|baggage|cabin)\b"
    unsupported_flight = (
        r"\b(flight status|live status|gate number|delayed right now|"
        r"predict(?:ion)?|drop next week|future price)\b|"
        r"\b(?:price|fare).{0,30}\bdrop\b|\bdrop.{0,30}\b(?:price|fare)\b"
    )
    greeting = r"\b(hi|hello|hey|thanks|thank you)\b"
    text_lower = text.lower()
    if re.search(greeting, text_lower):
        return "template"
    if is_booking_request(text_lower):
        return "template"
    if re.search(unsupported_flight, text_lower) or re.search(
        r"\b(discount code|who won|weather)\b", text_lower
    ):
        return "policy"
    has_policy = bool(re.search(policy_words, text_lower))
    has_flight_intent = bool(re.search(flight_intent, text_lower))
    if re.search(ticket_reference, text_lower) and not has_flight_intent:
        return "policy"
    if has_policy and has_flight_intent:
        return "both"
    if has_policy:
        return "policy"
    if re.search(flight_words, text_lower):
        return "flight"
    return "policy"
