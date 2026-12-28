"""Small, local, opt-in server challenges with durable per-guild state.

No external services, message collection, user-supplied announcement text,
roles, moderation, or permission changes. A scheduled announcement is
claimed before sending (at most once, not retried after uncertain delivery).
"""

from contextlib import closing, contextmanager
from dataclasses import dataclass
import os
import random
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
    Challenge("grimm", "Reaper's Trial", "Three skulls guard the crypt's snack cabinet. Which trial will you tackle?",
              ("Solve a riddle", "Match the spooky noises", "Challenge the guard to a staring contest"),
              ("The riddle reveals a forgotten key.", "A squeaky door wins the sound contest.",
               "The skull blinks first. Grimm insists that was impossible."), (3, 2, 1)),
    Challenge("bloom", "Midnight Bazaar", "Bloom's tiny merchant stall needs a special attraction. Pick one.",
              ("Make mystery bags", "Sort the flower charms", "Hand out tiny flyers"),
              ("A customer discovers a glittery charm.", "The roses form a perfect display.",
               "Curse eats a flyer. Traffic increases anyway."), (2, 3, 1)),
    Challenge("curse", "Cat Burglar", "A suspicious cat has borrowed the server's fictional trophy.",
              ("Follow paw prints", "Offer a cardboard fish", "Put the snack cabinet on trial"),
              ("A trail of crumbs leads to the trophy.", "Curse agrees to a trade under protest.",
               "The snack cabinet is found guilty of being delicious."), (3, 2, 1)),
    Challenge("grimm", "Ominous Omen", "Grimm predicts an unusually dramatic lunchtime.",
              ("Consult a crystal ball", "Rattle the bone chimes", "Prepare a sandwich"),
              ("The crystal reveals a forecast of mild inconvenience.", "The chimes spell out a mysterious clue.",
               "Grimm declares your sandwich preparedness admirable."), (1, 3, 2)),
    Challenge("bloom", "Emergency Picnic", "A picnic basket appears in the garden. Help Bloom make it memorable.",
              ("Arrange the blanket", "Make flower-shaped snacks", "Invite the tiny paper animals"),
              ("The blanket becomes a cozy stage.", "Your snack display wins the imaginary picnic contest.",
               "The paper animals receive tiny place settings."), (1, 3, 2)),
    Challenge("curse", "Sushi Tax", "Curse requests tribute in the form of pretend sushi. What will you offer?",
              ("Fold an origami roll", "Draw a cartoon tuna", "Present a ceremonial empty plate"),
              ("Curse examines your origami with suspicious admiration.", "The tuna receives a royal portrait.",
               "The cat declares the empty plate a profound statement."), (2, 3, 1)),
    Challenge("grimm", "Midnight Patrol", "An odd sound echoes through the crypt's hallway.",
              ("Investigate the lantern", "Follow the echo", "Ask Bloom to bring a flashlight"),
              ("The lantern was making shadow puppets.", "A hidden bell is discovered.",
               "Bloom's flashlight reveals Grimm's squeaky boots."), (2, 3, 1)),
    Challenge("bloom", "Karaoke Ambush", "Bloom has a pretend stage and three wonderfully ridiculous acts.",
              ("Imitate a trumpet", "Tell a tiny dramatic story", "Perform a flower dance"),
              ("The imaginary trumpet solo earns applause.", "The dramatic story gets a standing ovation.",
               "The flower dance leaves glitter everywhere."), (2, 3, 1)),
    Challenge("curse", "Glitch Portal", "A tiny portal opens inside a vending machine, leading to a harmless pocket realm.",
              ("Look through the portal", "Offer it a sticker", "Ask the vending machine its name"),
              ("You discover a miniature hologram of a fish.", "The portal returns your sticker in a new color.",
               "The machine introduces itself as Kevin."), (3, 2, 1)),
    Challenge("grimm", "Family Feud", "Bloom wants to decorate the crypt, while Grimm calls it a sacred place.",
              ("Offer a compromise", "Suggest a tiny flower for the skull", "Ask Curse to judge"),
              ("A single decorative ribbon ends the debate.", "Grimm admits the skull looks distinguished.",
               "Curse judges both sides guilty of insufficient sushi."), (3, 2, 1)),
    Challenge("bloom", "Lost Companion", "A little holographic moth has wandered away from her garden.",
              ("Follow its glow", "Leave out a painted flower", "Make a tiny moth shelter"),
              ("The glow leads right to the moth.", "The moth flutters over to investigate.",
               "The shelter becomes a cozy home for two moths."), (3, 1, 2)),
    Challenge("curse", "The Great Vending Machine Mystery", "The squad's fictional snack machine emits a mysterious beep.",
              ("Investigate the receipt", "Inspect the cartoon controls", "Ask the cat what he did"),
              ("The receipt reveals a clue to the snack vault.", "You choose the secret bonus snack.",
               "Curse pleads the fifth, then produces a toy fish."), (2, 3, 1)),
    Challenge("grimm", "Midnight Heist", "The squad plans a pretend expedition to recover a misplaced skull from a cardboard castle.",
              ("Scout the drawbridge", "Decode the paper map", "Negotiate with the stuffed raven"),
              ("The drawbridge yields an exciting detour.", "The map leads to the long-lost skull.",
               "The raven requests a merit badge for its assistance."), (2, 3, 1)),
    Challenge("bloom", "Squad Festival", "Bloom wants a memorable community celebration without disturbing the rest of the server.",
              ("Design the imaginary mascot", "Build a paper flower arch", "Prepare the group game"),
              ("Curse appoints the mascot honorary chef.", "The arch becomes the festival's centerpiece.",
               "Grimm reluctantly volunteers for the group game."), (1, 3, 2)),
    Challenge("curse", "Wandering World Boss", "An oversized cardboard dragon blocks the imaginary snack aisle.",
              ("Challenge it to a riddle", "Distract it with a toy fish", "Offer to share the snacks"),
              ("The dragon forgets its own riddle.", "The dragon chases the toy fish into a cardboard box.",
               "The dragon turns out to be a hungry friend."), (2, 3, 1)),
)

# Indices are durable, so append rather than reorder or remove challenge entries.
LEGACY_CHALLENGE_COUNT = 6


def challenge_index(guild_id, number):
    """Stable, shuffled rotation within each character, with no repeats per cycle."""
    if number <= LEGACY_CHALLENGE_COUNT:
        return (number - 1) % LEGACY_CHALLENGE_COUNT
    persona_index = (number - 1) % 3
    persona = ("grimm", "bloom", "curse")[persona_index]
    pool = [index for index, item in enumerate(CHALLENGES) if item.persona == persona]
    position = (number - LEGACY_CHALLENGE_COUNT - 1) // 3
    cycle, slot = divmod(position, len(pool))
    random.Random(f"local-event:{guild_id}:{persona}:{cycle}").shuffle(pool)
    return pool[slot]


@dataclass(frozen=True)
class LiveEvent:
    guild_id: int
    number: int
    channel_id: int
    opens_at: float
    closes_at: float
    challenge_id: int = -1

    @property
    def challenge(self):
        index = self.challenge_id if self.challenge_id >= 0 else (self.number - 1) % LEGACY_CHALLENGE_COUNT
        return CHALLENGES[index]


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
            db.execute("BEGIN IMMEDIATE")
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
                    closes_at REAL NOT NULL,
                    challenge_id INTEGER NOT NULL DEFAULT -1
                )
            """)
            columns = {row[1] for row in db.execute("PRAGMA table_info(local_event_current)")}
            if "challenge_id" not in columns:
                db.execute("ALTER TABLE local_event_current ADD COLUMN challenge_id INTEGER NOT NULL DEFAULT -1")
            db.execute("UPDATE local_event_current SET challenge_id=(number-1)%? WHERE challenge_id < 0",
                       (LEGACY_CHALLENGE_COUNT,))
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
            event = LiveEvent(guild_id, number, channel_id, now, now + EVENT_DURATION, challenge_index(guild_id, number))
            db.execute("""
                UPDATE local_event_settings SET next_due=?, number=? WHERE guild_id=?
            """, (now + DAY, number, guild_id))
            db.execute("""
                INSERT INTO local_event_current (guild_id, number, channel_id, opens_at, closes_at, challenge_id)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET
                    number=excluded.number, channel_id=excluded.channel_id,
                    opens_at=excluded.opens_at, closes_at=excluded.closes_at, challenge_id=excluded.challenge_id
            """, (event.guild_id, event.number, event.channel_id, event.opens_at, event.closes_at, event.challenge_id))
            # Keep only current-event participation; cumulative scores persist.
            db.execute("DELETE FROM local_event_participation WHERE guild_id=?", (guild_id,))
            return event

    def current(self, guild_id, channel_id, now):
        with self._db() as db:
            return self._current(db, guild_id, channel_id, now)

    @staticmethod
    def _current(db, guild_id, channel_id, now):
        row = db.execute("""
            SELECT c.guild_id, c.number, c.channel_id, c.opens_at, c.closes_at, c.challenge_id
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
