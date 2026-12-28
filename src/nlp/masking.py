import re

PATTERNS = {
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "phone": re.compile(r"(?<!\d)(?:\+\d{1,3}[\s-]?)?(?:\(?\d{2,4}\)?[\s-]?){2,4}\d{3,4}(?!\d)"),
    "passport": re.compile(r"\b[A-Z]{1,2}\d{6,9}\b"),
    "card": re.compile(r"\b(?:\d[ -]*?){13,19}\b"),
    "eticket": re.compile(r"\b(?:e-?ticket|ticket)\s*[:#]?\s*[A-Z0-9-]{6,20}\b", re.IGNORECASE),
}


def mask_text(text: str) -> str:
    masked = text
    for name, pattern in PATTERNS.items():
        masked = pattern.sub(f"[{name.upper()}_REDACTED]", masked)
    return masked
