from functools import lru_cache
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from src.core.config import get_settings


@lru_cache(maxsize=1)
def get_qdrant() -> QdrantClient:
    settings = get_settings()
    mode = settings.qdrant_mode.strip().lower()
    if mode == "cloud":
        if not settings.qdrant_url or not settings.qdrant_api_key:
            raise ValueError("QDRANT_URL and QDRANT_API_KEY are required for cloud mode")
        return QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)
    if mode == "server":
        if not settings.qdrant_url:
            raise ValueError("QDRANT_URL is required for server mode")
        return QdrantClient(url=settings.qdrant_url)
    if mode == "local":
        Path(settings.qdrant_path).mkdir(parents=True, exist_ok=True)
        return QdrantClient(path=settings.qdrant_path)
    raise ValueError(f"Unsupported QDRANT_MODE: {settings.qdrant_mode}")


def ensure_collection() -> None:
    client = get_qdrant()
    if not client.collection_exists("airline_policies"):
        client.create_collection(
            "airline_policies",
            vectors_config={"dense": VectorParams(size=384, distance=Distance.COSINE)},
        )
