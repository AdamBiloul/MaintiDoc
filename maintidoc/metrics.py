"""Mesures des analyses authentifiées, sans contenu documentaire."""
from contextlib import closing
import hashlib
import sqlite3
import time

CHANNELS = ("Streamlit", "Telegram", "API")
PERIODS = {1: 3600, 7: 86400, 30: 86400}


def connect(root):
    path = root / "data/runtime/metrics.sqlite3"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink():
        raise PermissionError("Registre de mesures invalide")
    path.touch(mode=0o600, exist_ok=True)
    db = sqlite3.connect(path, timeout=1)
    try:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS events (
                owner TEXT NOT NULL, finished INTEGER NOT NULL, channel TEXT NOT NULL,
                route TEXT NOT NULL, photo INTEGER NOT NULL, outcome TEXT NOT NULL,
                elapsed_ms INTEGER NOT NULL, status INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS events_owner_time ON events(owner, finished);
            CREATE INDEX IF NOT EXISTS events_time ON events(finished);
        """)
    except sqlite3.Error:
        db.close()
        raise
    return db


def owner_key(user_id):
    return hashlib.sha256(user_id.encode()).hexdigest()


def record(root, user_id, channel, route, photo, outcome, elapsed_ms, status):
    now = int(time.time())
    if channel not in CHANNELS:
        channel = "API"
    with closing(connect(root)) as db, db:
        db.execute("DELETE FROM events WHERE finished < ?", (now - 30 * 86400,))
        db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?,?)",
                   (owner_key(user_id), now, channel, route, photo, outcome, elapsed_ms, status))


def summary(root, user_id, days, channel):
    now = int(time.time())
    bucket = PERIODS[days]
    where = "owner = ? AND finished BETWEEN ? AND ?"
    params = [owner_key(user_id), now - days * 86400, now]
    if channel:
        where += " AND channel = ?"
        params.append(channel)
    with closing(connect(root)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        groups = db.execute(f"""
            SELECT finished / ? AS slot, photo, outcome, COUNT(*) AS n, SUM(elapsed_ms) AS ms
            FROM events WHERE {where} GROUP BY slot, photo, outcome ORDER BY slot
        """, [bucket, *params]).fetchall()
        recent = db.execute(f"""
            SELECT finished, channel, route, photo, outcome, elapsed_ms, status
            FROM events WHERE {where} ORDER BY finished DESC, rowid DESC LIMIT 15
        """, params).fetchall()
    return {"as_of": now, "bucket": bucket, "groups": [dict(r) for r in groups],
            "recent": [dict(r) for r in recent]}
