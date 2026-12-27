"""Small, local, opt-in server challenges with durable per-guild state.

No external services, message collection, user-supplied announcement text,
roles, moderation, or permission changes. A scheduled announcement is
claimed before sending (at most once, not retried after uncertain delivery).
"""

from contextlib import closing, contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).resolve().parents[1] / "config" / "local_events.sqlite3"
DAY = 24 * 60 * 60
EVENT_DURATION = DAY


@dataclass(frozen=True)
class Challenge:
    persona: str
    title: str
    prompt: str
    choices: tuple[str, str, str]
    outcomes: tuple[str, str, str]
    points: tuple[int, int, int]


# All copy is original, short, work-safe, and character-specific.
CHALLENGES = (
    Challenge(
        "grimm", "Crypt courier",
        "A misplaced skull charm needs a quick escort home. Pick a route.",
        ("Follow the lanterns", "Take the mossy shortcut", "Consult the grumpy raven"),
        ("The lanterns lead straight home. Grimm approves of your punctuality.",
         "A detour yields a shiny button. The charm still gets home!",
         "The raven insists on an unnecessary lecture, then finds a secret passage."),
        (2, 1, 3),
    ),
    Challenge(
        "bloom", "Glitter garden",
        "Bloom is setting up a tiny garden of good vibes. Pick a decoration.",
        ("Paint a welcome sign", "Plant a flower", "Build a miniature boba stand"),
        ("Your sign makes every visitor smile.",
         "The flower blooms in a spectacular shower of color!",
         "The tiny boba stand becomes the garden's official meeting spot."),
        (1, 3, 2),
    ),
    Challenge(
        "curse", "The sacred sushi vault",
        "Curse has misplaced a tiny toy tuna. Search one spot to find it.",
        ("Under the cushion", "Behind the snack box", "Inside the empty scratching post"),
        ("You recover a crinkly wrapper. Curse reluctantly calls it treasure.",
         "The toy tuna was behind the snacks all along! Curse is impressed.",
         "A hidden bell jingles. Curse claims it as a consolation prize."),
        (1, 3, 2),
    ),
    Challenge(
        "grimm", "Bone-chime workshop",
        "The crypt needs a wind chime. Pick one material from Grimm's collection.",
        ("Polished pebbles", "Silver ribbon", "A tiny wooden skull"),
        ("The pebbles knock together in a peaceful clatter.",
         "A breeze turns your ribbon into an unexpectedly elegant decoration.",
         "The skull swings proudly. Grimm names it honorary apprentice."),
        (3, 1, 2),
    ),
    Challenge(
        "bloom", "Cloud café",
        "Bloom opens a pretend café in the sky. Pick a special to serve.",
        ("Cloud-shaped cookie", "Rainbow lemonade", "A little cup of kindness"),
        ("The cookie floats away and returns with two friends.",
         "The lemonade is the café's most colorful creation.",
         "Every visitor leaves feeling a little brighter."),
        (2, 1, 3),
    ),
    Challenge(
        "curse", "Paw-print parade",
        "Curse insists on the tiniest parade ever. Pick the finale.",
        ("Tiny paper flags", "A cardboard fish float", "A ceremonial nap"),
        ("The flags survive exactly one enthusiastic paw swipe.",
         "The fish float wins the parade. Curse demands a miniature crown.",
         "The crowd agrees that a nap is the superior finale."),
        (2, 3, 1),
    ),
)


@dataclass(frozen=True)
class LiveEvent:
    guild_id: int
    number: int
    channel_id: int
    opens_at: float
    closes_at: float

    @property
    def challenge(self):
        return CHALLENGES[(self.number - 1) % len(CHALLENGES)]


@dataclass(frozen=True)
class Settings:
    enabled: bool
    next_due: float
    number: int


@dataclass(frozen=True)
class Participation:
    accepted: bool
    points: int = 0
    total: int = 0
    outcome: str = ""


class LocalEventStore:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else DB_PATH
        with self._db() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS local_event_settings (
                    guild_id INTEGER PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 0,
                    next_due REAL NOT NULL DEFAULT 0,
                    number INTEGER NOT NULL DEFAULT 0
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS local_event_current (
                    guild_id INTEGER PRIMARY KEY,
                    number INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL,
                    opens_at REAL NOT NULL,
                    closes_at REAL NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS local_event_participation (
                    guild_id INTEGER NOT NULL,
                    number INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    PRIMARY KEY (guild_id, number, user_id)
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS local_event_scores (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    points INTEGER NOT NULL DEFAULT 0,
                    played INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id)
                )
            """)

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            if os.name != "nt":
                self.path.chmod(0o600)
            yield db

    def settings(self, guild_id):
        with self._db() as db:
            row = db.execute("""
                SELECT enabled, next_due, number
                FROM local_event_settings WHERE guild_id=?
            """, (guild_id,)).fetchone()
            return Settings(bool(row[0]), row[1], row[2]) if row else Settings(False, 0, 0)

    def enable(self, guild_id, now):
        """Only an explicit administrator opt-in makes a new guild eligible."""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                INSERT INTO local_event_settings (guild_id, enabled, next_due) VALUES (?, 1, ?)
                ON CONFLICT(guild_id) DO UPDATE SET enabled=1
            """, (guild_id, now))
        return self.settings(guild_id)

    def disable(self, guild_id):
        """Close the current challenge but retain the next eligible posting time."""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE local_event_settings SET enabled=0 WHERE guild_id=?", (guild_id,))
            db.execute("DELETE FROM local_event_current WHERE guild_id=?", (guild_id,))
            db.execute("DELETE FROM local_event_participation WHERE guild_id=?", (guild_id,))

    def claim(self, guild_id, channel_id, now):
        """Create at most one new event per 24 hours, even after restart/concurrency."""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""
                SELECT enabled, next_due, number
                FROM local_event_settings WHERE guild_id=?
            """, (guild_id,)).fetchone()
            if not row or not row[0] or now < row[1]:
                return None
            number = row[2] + 1
            event = LiveEvent(guild_id, number, channel_id, now, now + EVENT_DURATION)
            db.execute("""
                UPDATE local_event_settings SET next_due=?, number=? WHERE guild_id=?
            """, (now + DAY, number, guild_id))
            db.execute("""
                INSERT INTO local_event_current (guild_id, number, channel_id, opens_at, closes_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET
                    number=excluded.number, channel_id=excluded.channel_id,
                    opens_at=excluded.opens_at, closes_at=excluded.closes_at
            """, (event.guild_id, event.number, event.channel_id, event.opens_at, event.closes_at))
            # Keep only current-event participation; cumulative scores persist.
            db.execute("DELETE FROM local_event_participation WHERE guild_id=?", (guild_id,))
            return event

    def current(self, guild_id, channel_id, now):
        with self._db() as db:
            return self._current(db, guild_id, channel_id, now)

    @staticmethod
    def _current(db, guild_id, channel_id, now):
        row = db.execute("""
            SELECT c.guild_id, c.number, c.channel_id, c.opens_at, c.closes_at
            FROM local_event_current c JOIN local_event_settings s ON c.guild_id=s.guild_id
            WHERE c.guild_id=? AND c.channel_id=? AND s.enabled=1
                AND c.opens_at<=? AND c.closes_at>?
        """, (guild_id, channel_id, now, now)).fetchone()
        return LiveEvent(*row) if row else None

    def participate(self, guild_id, channel_id, number, user_id, choice, now):
        """Record one explicit choice for this event and award bounded local fun points."""
        if type(choice) is not int or choice not in (0, 1, 2):
            return None
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            event = self._current(db, guild_id, channel_id, now)
            if event is None or event.number != number:
                return None
            inserted = db.execute("""
                INSERT OR IGNORE INTO local_event_participation (guild_id, number, user_id)
                VALUES (?, ?, ?)
            """, (guild_id, event.number, user_id)).rowcount == 1
            if not inserted:
                return Participation(False)
            challenge = event.challenge
            points = challenge.points[choice]
            db.execute("""
                INSERT INTO local_event_scores (guild_id, user_id, points, played)
                VALUES (?, ?, ?, 1)
                ON CONFLICT(guild_id, user_id) DO UPDATE SET
                    points=points+excluded.points, played=played+1
            """, (guild_id, user_id, points))
            total = db.execute("""
                SELECT points FROM local_event_scores WHERE guild_id=? AND user_id=?
            """, (guild_id, user_id)).fetchone()[0]
            return Participation(True, points, total, challenge.outcomes[choice])

    def score(self, guild_id, user_id):
        with self._db() as db:
            return db.execute("""
                SELECT points, played FROM local_event_scores WHERE guild_id=? AND user_id=?
            """, (guild_id, user_id)).fetchone() or (0, 0)
