"""Local guild-scoped member XP and tags; no unscoped reads."""
from contextlib import closing
import hashlib
import json
import logging
import os
from pathlib import Path
import sqlite3
import time

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "config" / "guild_data.sqlite3"
LEGACY_TAGS_PATH = ROOT / "config" / "tags.json"
MAX_CUSTOM_TRIVIA = 200
logger = logging.getLogger(__name__)


def archive_legacy_tags(path=LEGACY_TAGS_PATH):
    """Retain legacy bytes without exposing unscoped tags to any Discord server.

    Ownership cannot be inferred from an old name -> content map. An operator
    can review the archive locally and re-create entries in their correct guild.
    """
    path = Path(path)
    if not path.is_file():
        return None
    raw = path.read_bytes()
    if raw.strip() in (b"", b"{}"):
        return None
    digest = hashlib.sha256(raw).hexdigest()
    archive = path.with_name(f"tags.legacy-{digest}.local.json")
    try:
        with archive.open("xb") as file:
            file.write(raw)
    except FileExistsError:
        if archive.read_bytes() != raw:
            raise RuntimeError("Legacy tag archive differs; original was preserved.")
    else:
        if os.name != "nt":
            archive.chmod(0o600)
        logger.warning("Legacy global tags archived locally; no guild was assigned.")
    return archive


class GuildData:
    """A private SQLite store with composite guild/member or guild/name keys."""

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else DB_PATH
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("""
                CREATE TABLE IF NOT EXISTS xp (
                    guild_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    score INTEGER NOT NULL CHECK (score >= 0),
                    last_awarded REAL,
                    PRIMARY KEY (guild_id, user_id)
                )
            """)
            if "last_awarded" not in {row[1] for row in con.execute("PRAGMA table_info(xp)")}:
                con.execute("ALTER TABLE xp ADD COLUMN last_awarded REAL")
            con.execute("""
                CREATE TABLE IF NOT EXISTS tags (
                    guild_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    content TEXT NOT NULL,
                    PRIMARY KEY (guild_id, name)
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS trivia (
                    guild_id TEXT NOT NULL,
                    question TEXT NOT NULL,
                    answers TEXT NOT NULL,
                    PRIMARY KEY (guild_id, question)
                )
            """)

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.path, timeout=5)
        if os.name != "nt":
            self.path.chmod(0o600)
        return con

    def add_xp(self, guild_id, user_id, now=None, cooldown=30):
        """Atomically award at most one point per cooldown across events/restarts."""
        now = time.time() if now is None else now
        with closing(self._connect()) as con, con:
            return con.execute("""
                INSERT INTO xp (guild_id, user_id, score, last_awarded) VALUES (?, ?, 1, ?)
                ON CONFLICT (guild_id, user_id) DO UPDATE SET score = score + 1, last_awarded = excluded.last_awarded
                WHERE xp.last_awarded IS NULL OR excluded.last_awarded >= xp.last_awarded + ?
            """, (str(guild_id), str(user_id), now, cooldown)).rowcount > 0

    def get_xp(self, guild_id, user_id):
        with closing(self._connect()) as con:
            row = con.execute("SELECT score FROM xp WHERE guild_id = ? AND user_id = ?",
                              (str(guild_id), str(user_id))).fetchone()
            return row[0] if row else 0

    def leaderboard(self, guild_id):
        with closing(self._connect()) as con:
            return con.execute("""
                SELECT user_id, score FROM xp WHERE guild_id = ?
                ORDER BY score DESC, user_id ASC LIMIT 5
            """, (str(guild_id),)).fetchall()

    def get_tag(self, guild_id, name):
        with closing(self._connect()) as con:
            row = con.execute("SELECT content FROM tags WHERE guild_id = ? AND name = ?",
                              (str(guild_id), name.lower())).fetchone()
            return row[0] if row else None

    def set_tag(self, guild_id, name, content):
        with closing(self._connect()) as con, con:
            con.execute("""
                INSERT INTO tags (guild_id, name, content) VALUES (?, ?, ?)
                ON CONFLICT (guild_id, name) DO UPDATE SET content = excluded.content
            """, (str(guild_id), name.lower(), content))

    def delete_tag(self, guild_id, name):
        with closing(self._connect()) as con, con:
            return con.execute("DELETE FROM tags WHERE guild_id = ? AND name = ?",
                               (str(guild_id), name.lower())).rowcount > 0

    def list_tags(self, guild_id):
        with closing(self._connect()) as con:
            return [row[0] for row in con.execute(
                "SELECT name FROM tags WHERE guild_id = ? ORDER BY name", (str(guild_id),)
            )]

    def save_trivia(self, guild_id, question, answers):
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            guild_id = str(guild_id)
            exists = con.execute("SELECT 1 FROM trivia WHERE guild_id=? AND question=?", (guild_id, question)).fetchone()
            count = con.execute("SELECT COUNT(*) FROM trivia WHERE guild_id=?", (guild_id,)).fetchone()[0]
            # Preserve legacy rows (including older, larger libraries), but do not accumulate newly.
            if not exists and count >= MAX_CUSTOM_TRIVIA:
                return False
            con.execute("""
                INSERT INTO trivia (guild_id, question, answers) VALUES (?, ?, ?)
                ON CONFLICT (guild_id, question) DO UPDATE SET answers = excluded.answers
            """, (guild_id, question, json.dumps(answers)))
            return True

    def trivia_questions(self, guild_id):
        with closing(self._connect()) as con:
            return [{"question": q, "answers": json.loads(a)} for q, a in con.execute(
                "SELECT question, answers FROM trivia WHERE guild_id = ? ORDER BY question",
                (str(guild_id),)
            )]
