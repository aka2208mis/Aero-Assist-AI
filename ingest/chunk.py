import re


def split_markdown(text: str, source: dict, chunk_size: int = 350, overlap: int = 50) -> list[dict]:
    if chunk_size <= overlap or overlap < 0:
        raise ValueError("chunk_size must be greater than a non-negative overlap")
    sections = []
    current_heading = source.get("section", "")
    current_lines = []
    for line in text.splitlines():
        heading = re.match(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$", line)
        if heading:
            if current_lines:
                sections.append((current_heading, "\n".join(current_lines)))
            current_heading = heading.group(2).strip()
            current_lines = []
        else:
            current_lines.append(line)
    if current_lines:
        sections.append((current_heading, "\n".join(current_lines)))

    chunks = []
    for section, content in sections:
        words = re.findall(r"\S+", content)
        header_words = re.findall(r"\S+", section)[: chunk_size - overlap]
        window_size = chunk_size - len(header_words)
        for start in range(0, len(words), window_size - overlap):
            chunk_words = words[start:start + window_size]
            if not chunk_words:
                break
            chunks.append(
                {
                    "text": " ".join(header_words + chunk_words),
                    "airline": source.get("airline", source.get("airline_code", "ALL")),
                    "airline_code": source.get("airline_code", "ALL"),
                    "topic": source.get("topic", "general"),
                    "region": source.get("region", "global"),
                    "trip_type": source.get("trip_type", "any"),
                    "source_title": source["title"],
                    "source_url": source.get("url", ""),
                    "section": section,
                    "last_checked": source.get("last_checked"),
                    "source_type": source.get("source_type", "policy"),
                    "page_number": source.get("page_number"),
                }
            )
    return chunks
