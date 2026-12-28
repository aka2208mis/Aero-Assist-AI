from datetime import UTC, datetime

from src.core.config import get_settings
from src.core.database import get_db


def reserve_session_flight_search(
    session_id: str,
    now: datetime | None = None,
) -> bool:
    now = now or datetime.now(UTC)
    day = now.date().isoformat()
    settings = get_settings()
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT search_count FROM usage WHERE session_id=? AND kind='flight' AND day=?",
            (session_id, day),
        ).fetchone()
        count = int(row["search_count"]) if row else 0
        if count >= settings.flight_session_daily_limit:
            return False
        db.execute(
            """INSERT INTO usage(session_id,kind,search_count,day) VALUES(?, 'flight', 1, ?)
               ON CONFLICT(session_id,kind,day)
               DO UPDATE SET search_count=search_count+1""",
            (session_id, day),
        )
        db.commit()
    return True


def reserve_global_flight_search(now: datetime | None = None) -> str | None:
    now = now or datetime.now(UTC)
    settings = get_settings()
    month_bucket = "month:" + now.strftime("%Y-%m")
    hour_bucket = "hour:" + now.strftime("%Y-%m-%dT%H")
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute(
            "SELECT bucket, search_count FROM flight_search_usage WHERE bucket IN (?, ?)",
            (month_bucket, hour_bucket),
        ).fetchall()
        counts = {row["bucket"]: int(row["search_count"]) for row in rows}
        if counts.get(month_bucket, 0) >= settings.flight_monthly_limit:
            return "monthly"
        if counts.get(hour_bucket, 0) >= settings.flight_hourly_limit:
            return "hourly"
        db.executemany(
            """INSERT INTO flight_search_usage(bucket,search_count) VALUES(?,1)
               ON CONFLICT(bucket) DO UPDATE SET search_count=search_count+1""",
            [(month_bucket,), (hour_bucket,)],
        )
        db.commit()
    return None


def reserve_chat_question(session_id: str, now: datetime | None = None) -> bool:
    now = now or datetime.now(UTC)
    settings = get_settings()
    bucket = now.strftime("%Y-%m-%dT%H")
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT request_count FROM request_usage "
            "WHERE session_id=? AND kind='chat' AND bucket=?",
            (session_id, bucket),
        ).fetchone()
        count = int(row["request_count"]) if row else 0
        if count >= settings.chat_session_hourly_limit:
            return False
        db.execute(
            """INSERT INTO request_usage(session_id,kind,bucket,request_count)
               VALUES(?, 'chat', ?, 1)
               ON CONFLICT(session_id,kind,bucket)
               DO UPDATE SET request_count=request_count+1""",
            (session_id, bucket),
        )
        db.commit()
    return True
