"""Persist local reaction-role bindings without any Discord credentials or message content."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).resolve().parents[1] / "config" / "reaction_roles.sqlite3"


@dataclass(frozen=True)
class Binding:
    guild_id: int
    channel_id: int
    message_id: int
    role_id: int


class ReactionRoleStore:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else DB_PATH

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS reaction_roles (
                    guild_id INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL,
                    message_id INTEGER PRIMARY KEY,
                    role_id INTEGER NOT NULL
                )
            """)
            yield db

    def put(self, binding):
        with self._db() as db:
            db.execute(
                "INSERT INTO reaction_roles (guild_id, channel_id, message_id, role_id) VALUES (?, ?, ?, ?)",
                (binding.guild_id, binding.channel_id, binding.message_id, binding.role_id),
            )

    def get(self, guild_id, channel_id, message_id):
        if not self.path.exists():
            return None
        with self._db() as db:
            row = db.execute(
                "SELECT guild_id, channel_id, message_id, role_id FROM reaction_roles "
                "WHERE guild_id = ? AND channel_id = ? AND message_id = ?",
                (guild_id, channel_id, message_id),
            ).fetchone()
        return Binding(*row) if row else None

    def remove_messages(self, guild_id, channel_id, message_ids):
        if not self.path.exists():
            return
        with self._db() as db:
            db.executemany(
                "DELETE FROM reaction_roles WHERE guild_id = ? AND channel_id = ? AND message_id = ?",
                ((guild_id, channel_id, message_id) for message_id in message_ids),
            )

    def remove_role(self, guild_id, role_id):
        if not self.path.exists():
            return
        with self._db() as db:
            db.execute("DELETE FROM reaction_roles WHERE guild_id = ? AND role_id = ?", (guild_id, role_id))
