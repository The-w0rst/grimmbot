"""Private SQLite state for scheduled DMs and idempotent Starboard posts."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import sqlite3
import uuid

DB_PATH = Path(__file__).resolve().parents[1] / "config" / "durable_events.sqlite3"
MAX_PENDING_REMINDERS = 10
MAX_ATTEMPTS = 5
LEASE_SECONDS = 180
RETRY_SECONDS = 300


@dataclass(frozen=True)
class Reminder:
    id: str
    guild_id: int
    user_id: int
    text: str
    due_at: float
    attempts: int
    lease: str


class DurableEvents:
    """Store identifiers and reminder content locally; never retain Starboard text."""

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else DB_PATH
        with self._db() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS reminders (
                    id TEXT PRIMARY KEY,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    text TEXT,
                    due_at REAL NOT NULL,
                    next_attempt REAL NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    lease TEXT,
                    lease_until REAL,
                    failed INTEGER NOT NULL DEFAULT 0
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS reminders_due ON reminders(failed, next_attempt)
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS starboard (
                    guild_id INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    posted_id INTEGER,
                    PRIMARY KEY (guild_id, message_id)
                )
            """)

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            if os.name != "nt":
                self.path.chmod(0o600)
            yield db

    def schedule(self, guild_id, user_id, text, due_at):
        # A globally unique nonce is reused if a leased DM needs retrying.
        ident = uuid.uuid4().hex[:24]
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            pending = db.execute("SELECT COUNT(*) FROM reminders WHERE user_id = ? AND failed = 0",
                                 (user_id,)).fetchone()[0]
            if pending >= MAX_PENDING_REMINDERS:
                return None
            db.execute("INSERT INTO reminders(id, guild_id, user_id, text, due_at, next_attempt) VALUES (?, ?, ?, ?, ?, ?)",
                       (ident, guild_id, user_id, text, due_at, due_at))
        return ident

    def reminders_for(self, guild_id, user_id):
        with self._db() as db:
            return db.execute(
                "SELECT id, due_at, failed FROM reminders WHERE guild_id = ? AND user_id = ? ORDER BY due_at",
                (guild_id, user_id),
            ).fetchall()

    def cancel(self, guild_id, user_id, ident, now):
        with self._db() as db:
            return db.execute("""
                DELETE FROM reminders WHERE guild_id = ? AND user_id = ? AND id = ?
                AND (lease IS NULL OR lease_until <= ?)
            """, (guild_id, user_id, ident, now)).rowcount > 0

    def claim_due(self, now):
        token = uuid.uuid4().hex
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            # A crash during the last possible attempt may leave a lease.
            # Stop retrying after that lease ends and scrub expired content.
            db.execute("""
                UPDATE reminders SET failed = 1, text = NULL, lease = NULL, lease_until = NULL
                WHERE failed = 0 AND attempts >= ? AND lease_until <= ?
            """, (MAX_ATTEMPTS, now))
            db.execute("DELETE FROM reminders WHERE failed = 1 AND next_attempt < ?", (now - 7 * 86400,))
            row = db.execute("""
                SELECT id, guild_id, user_id, text, due_at, attempts FROM reminders
                WHERE failed = 0 AND next_attempt <= ? AND (lease IS NULL OR lease_until <= ?)
                ORDER BY next_attempt, id LIMIT 1
            """, (now, now)).fetchone()
            if row is None:
                return None
            db.execute("UPDATE reminders SET lease = ?, lease_until = ?, attempts = attempts + 1 WHERE id = ?",
                       (token, now + LEASE_SECONDS, row[0]))
            return Reminder(*row[:5], row[5] + 1, token)

    def complete(self, reminder):
        with self._db() as db:
            db.execute("DELETE FROM reminders WHERE id = ? AND lease = ?", (reminder.id, reminder.lease))

    def retry(self, reminder, now):
        with self._db() as db:
            if reminder.attempts >= MAX_ATTEMPTS:
                db.execute("""
                    UPDATE reminders SET failed = 1, text = NULL, lease = NULL, lease_until = NULL, next_attempt = ?
                    WHERE id = ? AND lease = ?
                """, (now, reminder.id, reminder.lease))
            else:
                db.execute("""
                    UPDATE reminders SET lease = NULL, lease_until = NULL, next_attempt = ?
                    WHERE id = ? AND lease = ?
                """, (now + RETRY_SECONDS, reminder.id, reminder.lease))

    def reserve_star(self, guild_id, channel_id, message_id):
        """Persist an at-most-once reservation before making the Discord POST."""
        with self._db() as db:
            return db.execute("""
                INSERT OR IGNORE INTO starboard (guild_id, channel_id, message_id) VALUES (?, ?, ?)
            """, (guild_id, channel_id, message_id)).rowcount == 1

    def star_known(self, guild_id, message_id):
        with self._db() as db:
            return db.execute("SELECT 1 FROM starboard WHERE guild_id = ? AND message_id = ?",
                              (guild_id, message_id)).fetchone() is not None

    def complete_star(self, guild_id, message_id, posted_id):
        with self._db() as db:
            db.execute("UPDATE starboard SET posted_id = ? WHERE guild_id = ? AND message_id = ?",
                       (posted_id, guild_id, message_id))

    def release_star(self, guild_id, message_id):
        """Release only after a definite, unsuccessful Discord POST."""
        with self._db() as db:
            db.execute("DELETE FROM starboard WHERE guild_id = ? AND message_id = ? AND posted_id IS NULL",
                       (guild_id, message_id))
