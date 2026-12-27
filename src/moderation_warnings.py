"""Private, durable moderation warnings scoped to a single Discord guild/member."""
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).resolve().parents[1] / "config" / "moderation_warnings.sqlite3"
MAX_REASON = 500


def valid_reason(value):
    """Return a bounded single-line reason, or None if the input is invalid."""
    if not isinstance(value, str):
        return None
    reason = " ".join(value.split())
    if not reason or len(reason) > MAX_REASON or any(ord(char) < 32 or ord(char) == 127 for char in reason):
        return None
    return reason


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class WarningStore:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else DB_PATH

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path)
        if os.name != "nt":
            self.path.chmod(0o600)
        db.execute("""
            CREATE TABLE IF NOT EXISTS warnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                member_id INTEGER NOT NULL,
                actor_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL,
                cleared_at TEXT,
                cleared_by INTEGER,
                clear_reason TEXT
            )
        """)
        return db

    @staticmethod
    def _count(db, guild_id, member_id):
        return db.execute(
            "SELECT COUNT(*) FROM warnings WHERE guild_id = ? AND member_id = ? AND cleared_at IS NULL",
            (guild_id, member_id),
        ).fetchone()[0]

    def add(self, guild_id, member_id, actor_id, reason):
        reason = valid_reason(reason)
        if reason is None:
            raise ValueError("A valid warning reason is required.")
        with closing(self._connect()) as db, db:
            warning_id = db.execute(
                "INSERT INTO warnings (guild_id, member_id, actor_id, reason, created_at) VALUES (?, ?, ?, ?, ?)",
                (guild_id, member_id, actor_id, reason, now()),
            ).lastrowid
            return warning_id, self._count(db, guild_id, member_id)

    def active(self, guild_id, member_id, limit=10):
        if not 1 <= limit <= 20:
            raise ValueError("Show between 1 and 20 warnings.")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN")
            rows = db.execute(
                "SELECT id, actor_id, reason, created_at FROM warnings "
                "WHERE guild_id = ? AND member_id = ? AND cleared_at IS NULL "
                "ORDER BY id DESC LIMIT ?", (guild_id, member_id, limit),
            ).fetchall()
            return self._count(db, guild_id, member_id), rows

    def clear(self, guild_id, member_id, actor_id, reason):
        reason = valid_reason(reason)
        if reason is None:
            raise ValueError("A valid warning clearance reason is required.")
        with closing(self._connect()) as db, db:
            return db.execute(
                "UPDATE warnings SET cleared_at = ?, cleared_by = ?, clear_reason = ? "
                "WHERE guild_id = ? AND member_id = ? AND cleared_at IS NULL",
                (now(), actor_id, reason, guild_id, member_id),
            ).rowcount
