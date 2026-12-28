import io

import pdfplumber
import pytesseract
from PIL import Image, UnidentifiedImageError


def detect_type(file_bytes: bytes, filename: str) -> str:
    if file_bytes.startswith(b"%PDF"):
        return "pdf"
    try:
        image = Image.open(io.BytesIO(file_bytes))
    except (UnidentifiedImageError, OSError):
        return "unsupported"
    if image.format not in {"PNG", "JPEG"}:
        return "unsupported"
    try:
        image.verify()
    except OSError:
        return "unsupported"
    return "image"


def extract_ticket_text(file_bytes: bytes, filename: str) -> str:
    kind = detect_type(file_bytes, filename)
    if kind == "pdf":
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            if len(pdf.pages) > 5:
                raise ValueError("A ticket may contain at most 5 pages")
            digital = "\n".join((page.extract_text() or "") for page in pdf.pages)
            if digital.strip():
                return digital
            try:
                return "\n".join(
                    pytesseract.image_to_string(
                        page.to_image(resolution=300).original
                    )
                    for page in pdf.pages
                )
            except pytesseract.TesseractNotFoundError as error:
                raise RuntimeError("Local OCR is not installed") from error
            except pytesseract.TesseractError as error:
                raise ValueError("The scanned ticket could not be read") from error
    if kind == "image":
        image = Image.open(io.BytesIO(file_bytes))
        try:
            return pytesseract.image_to_string(image)
        except pytesseract.TesseractNotFoundError as error:
            raise RuntimeError("Local OCR is not installed") from error
        except pytesseract.TesseractError as error:
            raise ValueError("The ticket image could not be read") from error
    raise ValueError("Unsupported ticket file")
