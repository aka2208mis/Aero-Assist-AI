import sqlite3
from contextlib import contextmanager
from pathlib import Path

from src.core.config import get_settings


def init_db() -> None:
    path = Path(get_settings().database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as db:
        db.executescript(
            """
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY, token TEXT NOT NULL, name TEXT NOT NULL,
                origin_iata TEXT, destination_iata TEXT, travel_date TEXT,
                ticket_json TEXT, flight_json TEXT, created_at TEXT,
                expires_at TEXT
            );
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY, session_id TEXT NOT NULL, role TEXT NOT NULL,
                content TEXT NOT NULL, status TEXT, sources_json TEXT,
                created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS flight_cache (
                cache_key TEXT PRIMARY KEY, response_json TEXT NOT NULL,
                checked_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ratings (
                message_id TEXT PRIMARY KEY, helpful INTEGER NOT NULL,
                chunk_ids TEXT NOT NULL, created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS usage (
                session_id TEXT, kind TEXT, search_count INTEGER DEFAULT 0,
                day TEXT, PRIMARY KEY (session_id, kind, day)
            );
            CREATE TABLE IF NOT EXISTS request_usage (
                session_id TEXT NOT NULL, kind TEXT NOT NULL,
                bucket TEXT NOT NULL, request_count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (session_id, kind, bucket)
            );
            CREATE TABLE IF NOT EXISTS flight_search_usage (
                bucket TEXT PRIMARY KEY, search_count INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS policy_answer_cache (
                cache_key TEXT PRIMARY KEY, response_json TEXT NOT NULL,
                expires_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions(expires_at);
            CREATE INDEX IF NOT EXISTS idx_messages_session_created
                ON messages(session_id, created_at);
            """
        )


def purge_expired_sessions() -> int:
    init_db()
    with sqlite3.connect(get_settings().database_path) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            "SELECT id FROM sessions WHERE datetime(expires_at) <= datetime('now')"
        ).fetchall()
        if not rows:
            return 0
        ids = [row["id"] for row in rows]
        placeholders = ",".join("?" for _ in ids)
        db.execute(
            f"DELETE FROM ratings WHERE message_id IN "
            f"(SELECT id FROM messages WHERE session_id IN ({placeholders}))",
            ids,
        )
        db.execute(f"DELETE FROM messages WHERE session_id IN ({placeholders})", ids)
        db.execute(f"DELETE FROM request_usage WHERE session_id IN ({placeholders})", ids)
        db.execute(f"DELETE FROM usage WHERE session_id IN ({placeholders})", ids)
        db.execute(f"DELETE FROM sessions WHERE id IN ({placeholders})", ids)
        return len(ids)


def purge_retained_data() -> None:
    init_db()
    settings = get_settings()
    with sqlite3.connect(get_settings().database_path) as db:
        db.execute(
            "DELETE FROM ratings WHERE datetime(created_at) < datetime('now', '-30 days')"
        )
        db.execute(
            "DELETE FROM flight_cache "
            "WHERE datetime(checked_at) < datetime('now', ?)",
            (f"-{settings.flight_cache_hours} hours",),
        )
        db.execute(
            "DELETE FROM policy_answer_cache "
            "WHERE datetime(expires_at) <= datetime('now')"
        )
        db.execute(
            "DELETE FROM flight_search_usage "
            """WHERE (bucket LIKE 'month:%'
                    AND substr(bucket,7,7) < strftime('%Y-%m','now','-2 months'))
               OR (bucket LIKE 'hour:%'
                    AND substr(bucket,6,13) < strftime('%Y-%m-%dT%H','now','-2 months'))"""
        )
        db.execute(
            """DELETE FROM request_usage
               WHERE bucket < strftime('%Y-%m-%dT%H','now','-2 hours')"""
        )


@contextmanager
def get_db():
    init_db()
    db = sqlite3.connect(get_settings().database_path)
    db.row_factory = sqlite3.Row
    try:
        yield db
    finally:
        db.close()
