import csv
import hashlib
import re
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pdfplumber
from qdrant_client.models import FieldCondition, Filter, MatchValue, PointIdsList, PointStruct

from ingest.library_version import update_library_version
from src.rag.airlines import airline_name
from src.rag.embedder import embed, get_embedder
from src.rag.store import ensure_collection, get_qdrant

ROOT = Path(__file__).resolve().parents[1]
POLICY_DIR = ROOT / "data" / "policies"
COLLECTION = "airline_policies"
CHUNK_SIZE = 350
CHUNK_OVERLAP = 50
UPSERT_BATCH_SIZE = 64
SOURCE_CSV = ROOT / "ingest" / "sources.csv"


def split_token_chunks(text: str, tokenizer, chunk_size: int = CHUNK_SIZE,
                       overlap: int = CHUNK_OVERLAP) -> list[str]:
    if chunk_size <= overlap or overlap < 0:
        raise ValueError("chunk_size must be greater than a non-negative overlap")
    # Slice the original text by token position: decoding an uncased tokenizer's IDs
    # would lowercase the policy wording and change its spacing.
    offsets = tokenizer(
        text, add_special_tokens=False, return_offsets_mapping=True, verbose=False
    )["offset_mapping"]
    step = chunk_size - overlap
    chunks = []
    for start in range(0, len(offsets), step):
        window = offsets[start:start + chunk_size]
        if start and len(window) <= overlap:
            break
        first, last = window[0][0], window[-1][1]
        # A word can span several tokens, so widen to whole words.
        while first > 0 and not text[first - 1].isspace():
            first -= 1
        while last < len(text) and not text[last].isspace():
            last += 1
        chunk_text = text[first:last].strip()
        if chunk_text:
            chunks.append(chunk_text)
    return chunks


def policy_metadata(pdf_path: Path) -> dict[str, str]:
    parts = pdf_path.stem.split("__", maxsplit=1)
    if len(parts) != 2:
        raise ValueError(
            f"{pdf_path.name} must use the '<AIRLINE_CODE>__<topic>.pdf' filename format"
        )
    airline_code = parts[0].strip().upper()
    topic = re.sub(r"[_-]+", " ", parts[1]).strip().lower()
    if not re.fullmatch(r"(?:ALL|[A-Z0-9]{2,3})", airline_code) or not topic:
        raise ValueError(f"{pdf_path.name} has an invalid airline code or empty topic")
    metadata = {
        "file_name": pdf_path.name,
        "airline": airline_code,
        "airline_code": airline_code,
        "topic": topic,
        "source_title": pdf_path.name,
        "source_url": "",
        "region": "global",
        "trip_type": "any",
        "source_type": "policy",
    }
    if SOURCE_CSV.is_file():
        with SOURCE_CSV.open(encoding="utf-8-sig", newline="") as file:
            for source in csv.DictReader(file):
                if Path(source.get("path", "")).name == pdf_path.name:
                    metadata.update(
                        {
                            "airline": airline_name(airline_code),
                            "topic": source.get("topic") or topic,
                            "source_title": source.get("title") or pdf_path.name,
                            "source_url": source.get("url") or "",
                            "region": source.get("region") or "global",
                            "trip_type": source.get("trip_type") or "any",
                            "last_checked": source.get("last_checked") or "",
                            "section": source.get("section") or "",
                            "source_type": source.get("source_type") or "policy",
                        }
                    )
                    break
    metadata["airline"] = airline_name(airline_code)
    return metadata


def _existing_file_ids(client, file_name: str) -> set[str]:
    point_ids = set()
    offset = None
    source_filter = Filter(
        must=[FieldCondition(key="file_name", match=MatchValue(value=file_name))]
    )
    while True:
        records, offset = client.scroll(
            collection_name=COLLECTION,
            scroll_filter=source_filter,
            limit=256,
            offset=offset,
            with_payload=False,
            with_vectors=False,
        )
        point_ids.update(str(record.id) for record in records)
        if offset is None:
            return point_ids


def _index_pdf(client, tokenizer, pdf_path: Path) -> int:
    metadata = policy_metadata(pdf_path)
    old_ids = _existing_file_ids(client, pdf_path.name)
    points = []
    with pdfplumber.open(pdf_path) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            page_text = (page.extract_text() or "").strip()
            for chunk_number, chunk_text in enumerate(
                split_token_chunks(page_text, tokenizer)
            ):
                point_id = str(
                    uuid5(NAMESPACE_URL, f"aeroassist-policy:{pdf_path.name}:{page_number}:{chunk_number}")
                )
                payload = {
                    **metadata,
                    "page_number": page_number,
                    "text": chunk_text,
                    "content_hash": hashlib.sha256(chunk_text.encode("utf-8")).hexdigest(),
                }
                points.append(
                    PointStruct(
                        id=point_id,
                        vector={"dense": embed(chunk_text)},
                        payload=payload,
                    )
                )
    if not points:
        raise ValueError(f"No extractable text found in {pdf_path.name}")

    new_ids = {str(point.id) for point in points}
    for start in range(0, len(points), UPSERT_BATCH_SIZE):
        client.upsert(
            collection_name=COLLECTION,
            points=points[start:start + UPSERT_BATCH_SIZE],
        )
    stale_ids = old_ids - new_ids
    if stale_ids:
        client.delete(
            collection_name=COLLECTION,
            points_selector=PointIdsList(points=sorted(stale_ids)),
        )
    return len(points)


def build_index(policy_dir: Path = POLICY_DIR) -> int:
    if not policy_dir.is_dir():
        raise FileNotFoundError(f"Policy PDF directory does not exist: {policy_dir}")
    pdf_files = sorted(policy_dir.glob("*.pdf"))
    if not pdf_files:
        raise FileNotFoundError(f"No policy PDFs found in {policy_dir}")

    ensure_collection()
    client = get_qdrant()
    tokenizer = get_embedder().tokenizer
    if tokenizer is None:
        raise RuntimeError("The BGE embedding model did not provide a tokenizer")

    chunk_count = sum(_index_pdf(client, tokenizer, pdf_path) for pdf_path in pdf_files)
    update_library_version()
    return chunk_count


if __name__ == "__main__":
    print(f"Indexed {build_index()} policy chunks")
