import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from src.core.config import get_settings
from src.core.database import get_db

ROOT = Path(__file__).resolve().parents[2]
PROMPT_VERSION = "v2"


def _library_version() -> str:
    version_path = ROOT / "data" / "library_version.txt"
    if version_path.is_file():
        return version_path.read_text(encoding="utf-8").strip()
    return "unversioned"


def _key(question: str, codes: list[str], region: str | list[str] | None) -> str:
    material = json.dumps(
        {
            "question": question.casefold().strip(),
            "airlines": sorted(codes),
            "region": sorted(region) if isinstance(region, list) else region,
            "prompt": PROMPT_VERSION,
            "library": _library_version(),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def get_cached_answer(
    question: str,
    codes: list[str],
    region: str | list[str] | None,
) -> dict | None:
    cache_key = _key(question, codes, region)
    with get_db() as db:
        row = db.execute(
            "SELECT response_json,expires_at FROM policy_answer_cache WHERE cache_key=?",
            (cache_key,),
        ).fetchone()
        if not row:
            return None
        if datetime.fromisoformat(row["expires_at"]) <= datetime.now(UTC):
            db.execute("DELETE FROM policy_answer_cache WHERE cache_key=?", (cache_key,))
            db.commit()
            return None
        return json.loads(row["response_json"])


def cache_answer(
    question: str,
    codes: list[str],
    region: str | list[str] | None,
    response: dict,
) -> None:
    cache_key = _key(question, codes, region)
    now = datetime.now(UTC)
    with get_db() as db:
        db.execute(
            """INSERT OR REPLACE INTO policy_answer_cache(cache_key,response_json,expires_at)
               VALUES(?,?,?)""",
            (
                cache_key,
                json.dumps(response, ensure_ascii=False),
                (now + timedelta(hours=get_settings().policy_answer_cache_hours)).isoformat(),
            ),
        )
        db.commit()
