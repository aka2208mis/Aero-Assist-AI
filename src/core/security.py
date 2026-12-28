import secrets

from fastapi import Header, HTTPException

from src.core.database import get_db, purge_expired_sessions


def new_token() -> str:
    return secrets.token_urlsafe(32)


def require_session(session_id: str, authorization: str = Header(...)) -> dict:
    purge_expired_sessions()
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid bearer token")
    token = authorization[7:].strip()
    with get_db() as db:
        row = db.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
    if not row:
        raise HTTPException(401, "Missing or invalid bearer token")
    if not secrets.compare_digest(str(row["token"]), token):
        raise HTTPException(401, "Missing or invalid bearer token")
    return dict(row)
