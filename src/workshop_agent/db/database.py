import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from workshop_agent.config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS workshops (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    recording_path TEXT,
    scope_items TEXT DEFAULT '',
    status TEXT DEFAULT 'created',
    mode TEXT DEFAULT 'workshop',
    error TEXT DEFAULT '',
    meeting_date TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transcripts (
    workshop_id INTEGER PRIMARY KEY REFERENCES workshops(id),
    text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS analyses (
    workshop_id INTEGER PRIMARY KEY REFERENCES workshops(id),
    json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outputs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workshop_id INTEGER NOT NULL REFERENCES workshops(id),
    kind TEXT NOT NULL,
    path TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect():
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as c:
        c.executescript(SCHEMA)
        cols = [r[1] for r in c.execute("PRAGMA table_info(workshops)")]
        if "mode" not in cols:  # migrate databases created before modes existed
            c.execute("ALTER TABLE workshops ADD COLUMN mode TEXT DEFAULT 'workshop'")
        if "error" not in cols:  # ... and before failure reasons were stored
            c.execute("ALTER TABLE workshops ADD COLUMN error TEXT DEFAULT ''")
        if "meeting_date" not in cols:  # ... and before the meeting date was captured
            c.execute("ALTER TABLE workshops ADD COLUMN meeting_date TEXT DEFAULT ''")


def create_workshop(
    name: str, recording_path: str = "", scope_items: str = "", mode: str = "workshop",
    meeting_date: str = "",
) -> int:
    with connect() as c:
        cur = c.execute(
            "INSERT INTO workshops (name, recording_path, scope_items, mode, meeting_date, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (name, recording_path, scope_items, mode, meeting_date, _now()),
        )
        return cur.lastrowid


def set_error(workshop_id: int, message: str) -> None:
    with connect() as c:
        c.execute("UPDATE workshops SET error=? WHERE id=?", (message, workshop_id))


def set_status(workshop_id: int, status: str) -> None:
    with connect() as c:
        c.execute("UPDATE workshops SET status=? WHERE id=?", (status, workshop_id))


def save_transcript(workshop_id: int, text: str) -> None:
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO transcripts (workshop_id, text) VALUES (?,?)",
                  (workshop_id, text))


def get_transcript(workshop_id: int) -> str | None:
    with connect() as c:
        row = c.execute("SELECT text FROM transcripts WHERE workshop_id=?", (workshop_id,)).fetchone()
        return row["text"] if row else None


def save_analysis(workshop_id: int, analysis: dict) -> None:
    with connect() as c:
        c.execute(
            "INSERT OR REPLACE INTO analyses (workshop_id, json, created_at) VALUES (?,?,?)",
            (workshop_id, json.dumps(analysis, ensure_ascii=False), _now()),
        )


def get_analysis(workshop_id: int) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT json FROM analyses WHERE workshop_id=?", (workshop_id,)).fetchone()
        return json.loads(row["json"]) if row else None


def fail_interrupted() -> int:
    """Mark runs left in progress by a previous server process as failed."""
    with connect() as c:
        cur = c.execute(
            "UPDATE workshops SET status='failed' "
            "WHERE status IN ('created','transcribing','analysing','generating')"
        )
        return cur.rowcount


def delete_workshop(workshop_id: int) -> list[str]:
    """Delete a workshop and its data; returns the output file paths so the caller can remove them."""
    with connect() as c:
        paths = [r["path"] for r in c.execute("SELECT path FROM outputs WHERE workshop_id=?", (workshop_id,))]
        for table in ("outputs", "analyses", "transcripts"):
            c.execute(f"DELETE FROM {table} WHERE workshop_id=?", (workshop_id,))
        c.execute("DELETE FROM workshops WHERE id=?", (workshop_id,))
        return paths


def list_workshops() -> list[dict]:
    with connect() as c:
        rows = c.execute(
            "SELECT id, name, status, mode, scope_items, created_at FROM workshops ORDER BY id DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_workshop(workshop_id: int) -> dict | None:
    with connect() as c:
        row = c.execute(
            "SELECT id, name, status, mode, error, scope_items, meeting_date, created_at FROM workshops WHERE id=?",
            (workshop_id,),
        ).fetchone()
        return dict(row) if row else None


def list_outputs(workshop_id: int) -> list[dict]:
    with connect() as c:
        rows = c.execute(
            "SELECT id, kind, path FROM outputs WHERE workshop_id=? ORDER BY id", (workshop_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def add_output(workshop_id: int, kind: str, path: str) -> None:
    with connect() as c:
        c.execute("INSERT INTO outputs (workshop_id, kind, path, created_at) VALUES (?,?,?,?)",
                  (workshop_id, kind, str(path), _now()))