from datetime import date, timedelta

from src.rag.airlines import airline_name
from src.rag.store import get_qdrant


def stale_sources(days: int = 90) -> list[dict]:
    threshold = date.today() - timedelta(days=days)
    client = get_qdrant()
    if not client.collection_exists("airline_policies"):
        return []
    sources = {}
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name="airline_policies",
            limit=512,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        for point in points:
            payload = point.payload or {}
            source_url = payload.get("source_url", "")
            title = payload.get("source_title") or payload.get("file_name", "Unknown source")
            code = str(payload.get("airline_code") or "ALL").upper()
            key = (source_url, title, code)
            sources[key] = {
                "source_url": source_url,
                "source_title": title,
                "airline_code": code,
                "airline_name": airline_name(code),
                "last_checked": payload.get("last_checked"),
            }
        if offset is None:
            break
    stale = []
    for source in sources.values():
        checked = source.get("last_checked")
        if not checked:
            stale.append({**source, "reason": "missing last-checked date"})
            continue
        try:
            if date.fromisoformat(str(checked)[:10]) < threshold:
                stale.append({**source, "reason": "older than retention threshold"})
        except ValueError:
            stale.append({**source, "reason": "invalid last-checked date"})
    return stale


if __name__ == "__main__":
    for source in stale_sources():
        print(
            f"{source['airline_name']} ({source['airline_code']}): "
            f"{source['reason']} — {source['last_checked'] or 'date not recorded'}"
        )
