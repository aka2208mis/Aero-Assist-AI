import csv
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path
from typing import ClassVar
from uuid import NAMESPACE_URL, uuid5

import pdfplumber
from qdrant_client.models import PointIdsList, PointStruct

from ingest.build_index import POLICY_DIR, policy_metadata, split_token_chunks
from ingest.chunk import split_markdown
from ingest.library_version import update_library_version
from src.rag.embedder import embed, get_embedder
from src.rag.store import ensure_collection, get_qdrant

ROOT = Path(__file__).resolve().parents[1]
BATCH_SIZE = 64


class _VisibleText(HTMLParser):
    _ignored: ClassVar[set[str]] = {
        "script",
        "style",
        "nav",
        "footer",
        "header",
        "noscript",
    }

    def __init__(self) -> None:
        super().__init__()
        self._ignored_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._ignored:
            self._ignored_depth += 1
        elif tag in {"p", "br", "li", "h1", "h2", "h3", "h4", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._ignored and self._ignored_depth:
            self._ignored_depth -= 1
        elif tag in {"p", "li", "h1", "h2", "h3", "h4", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._ignored_depth:
            self.parts.append(data)


def _read_document(path: Path) -> list[tuple[int | None, str]]:
    suffix = path.suffix.casefold()
    if suffix == ".pdf":
        with pdfplumber.open(path) as pdf:
            return [
                (page_number, page.extract_text() or "")
                for page_number, page in enumerate(pdf.pages, start=1)
            ]
    text = path.read_text(encoding="utf-8")
    if suffix in {".html", ".htm"}:
        parser = _VisibleText()
        parser.feed(text)
        text = "".join(parser.parts)
    elif suffix != ".md":
        raise ValueError(f"Unsupported source file type: {path.name}")
    return [(None, text)]


def _sources() -> list[dict]:
    sources = []
    json_path = ROOT / "ingest" / "sources.json"
    if json_path.exists():
        sources.extend(json.loads(json_path.read_text(encoding="utf-8")))
    csv_path = ROOT / "ingest" / "sources.csv"
    if csv_path.exists():
        with csv_path.open(encoding="utf-8-sig", newline="") as file:
            sources.extend(dict(row) for row in csv.DictReader(file) if row.get("path"))
    known_paths = {
        str((ROOT / source["path"]).resolve())
        for source in sources
        if source.get("path")
    }
    if POLICY_DIR.is_dir():
        for pdf_path in sorted(POLICY_DIR.glob("*.pdf")):
            if str(pdf_path.resolve()) in known_paths:
                continue
            metadata = policy_metadata(pdf_path)
            sources.append(
                {
                    "title": metadata["source_title"],
                    "url": metadata["source_url"],
                    "path": str(pdf_path),
                    "airline": metadata["airline"],
                    "airline_code": metadata["airline_code"],
                    "topic": metadata["topic"],
                    "region": metadata["region"],
                    "trip_type": metadata["trip_type"],
                    "last_checked": metadata.get("last_checked", ""),
                    "section": metadata.get("section", ""),
                    "source_type": metadata["source_type"],
                }
            )
    unique = {}
    for source in sources:
        source["path"] = str((ROOT / source["path"]).resolve())
        unique[(source.get("url", ""), source["path"])] = source
    return list(unique.values())


def _indexed_ids(client) -> set[str]:
    points = set()
    offset = None
    while True:
        batch, offset = client.scroll(
            collection_name="airline_policies",
            limit=256,
            offset=offset,
            with_payload=False,
            with_vectors=False,
        )
        points.update(str(point.id) for point in batch)
        if offset is None:
            return points


def _build_source(client, source: dict) -> set[str]:
    path = Path(source["path"])
    if not path.is_file():
        raise FileNotFoundError(f"Configured library source is missing: {path}")
    points = []
    tokenizer = get_embedder().tokenizer if path.suffix.casefold() == ".pdf" else None
    for page_number, page_text in _read_document(path):
        page_source = {**source, "page_number": page_number}
        if tokenizer is not None:
            chunks = [
                {
                    "text": text,
                    **page_source,
                    "source_title": source["title"],
                    "source_url": source.get("url", ""),
                    "airline_code": source.get("airline_code", "ALL"),
                    "airline": source.get("airline", source.get("airline_code", "ALL")),
                }
                for text in split_token_chunks(page_text, tokenizer)
            ]
        else:
            chunks = split_markdown(page_text, page_source)
        for chunk in chunks:
            text = chunk["text"].strip()
            if not text:
                continue
            content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
            chunk["content_hash"] = content_hash
            point_id = str(
                uuid5(
                    NAMESPACE_URL,
                    f"aeroassist-library:{source.get('url', '')}:{source['title']}:{page_number}:{content_hash}",
                )
            )
            points.append(
                PointStruct(
                    id=point_id,
                    vector={"dense": embed(text)},
                    payload=chunk,
                )
            )
    if not points:
        raise ValueError(f"No text could be extracted from library source {path.name}")

    for start in range(0, len(points), BATCH_SIZE):
        client.upsert(
            collection_name="airline_policies",
            points=points[start : start + BATCH_SIZE],
        )
    return {str(point.id) for point in points}


def build_library() -> int:
    sources = _sources()
    if not sources:
        raise FileNotFoundError("No library sources are configured in ingest/sources.json or ingest/sources.csv")
    ensure_collection()
    client = get_qdrant()
    current_ids: set[str] = set()
    for source in sources:
        current_ids |= _build_source(client, source)
    # Drop text from edited documents and from sources that are no longer listed.
    stale = _indexed_ids(client) - current_ids
    if stale:
        client.delete(
            collection_name="airline_policies",
            points_selector=PointIdsList(points=sorted(stale)),
        )
    update_library_version()
    return len(current_ids)


if __name__ == "__main__":
    print(f"Indexed {build_library()} policy chunks")
