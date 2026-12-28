from src.nlp.masking import mask_text

SENSITIVE_FIELD_NAMES = (
    "email", "phone", "passport", "payment card", "card", "e-ticket", "booking_reference"
)


def mask_ticket_text(text: str) -> str:
    return mask_text(text)
