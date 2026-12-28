import re

from src.nlp.classifier import classify_route, is_booking_request
from src.rag.gates import FALLBACK

BOOKING_TEMPLATE = "I can show flights and prices, but booking is not available here."
_UNSUPPORTED_RE = re.compile(
    r"\b(flight status|live status|gate number|delayed right now|"
    r"predict(?:ion)?|drop next week|future price)\b|"
    r"\b(?:price|fare).{0,30}\bdrop\b|\bdrop.{0,30}\b(?:price|fare)\b",
    re.IGNORECASE,
)


def template_reply(question: str) -> str | None:
    text = question.lower().strip()
    if _UNSUPPORTED_RE.search(text):
        return FALLBACK
    if is_booking_request(text):
        return BOOKING_TEMPLATE
    if re.search(r"^(hi|hello|hey|good (morning|afternoon|evening))[!. ]*$", text):
        return "Hello! How can I help with your ticket or flight policy?"
    if re.search(r"\b(thanks|thank you)\b", text):
        return "You're welcome."
    return None


def route_question(question: str) -> str:
    template = template_reply(question)
    if template:
        return "template"
    return classify_route(question)
