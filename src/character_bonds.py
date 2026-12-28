"""Private, opt-in, bounded character affinity; no message content or API calls."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import math
import os
from pathlib import Path
import sqlite3
import time

from src.character_social import SCENES, branch_progress, get_branch, get_scene, persona_title

STATE_PATH = Path(__file__).resolve().parents[1] / "config" / "character_bonds.sqlite3"
PERSONAS = ("grimm", "bloom", "curse")
CATEGORIES = ("banter", "care", "play", "conversation")
MAX_AFFINITY = 100
DAILY_LIMIT = 6
CREDIT_COOLDOWN = 5 * 60
TALK_COOLDOWN = 60
BRANCH_UNLOCK = 15
SQUAD_FAMILY_AFFINITY = 70

# Only these direct, harmless personality commands earn credit. No messages,
# moderation, custom triggers, gifts, nicknames, campaign, or AI commands.
INTERACTIONS = {
    "grimm": {
        "banter": ("goon", "ominous", "grimm_bloom", "grimm_curse", "gloom", "lament", "brood"),
        "care": ("protectbloom",),
        "play": ("scythe", "shadow", "bone", "doom"),
    },
    "bloom": {
        "banter": ("bloom", "mood", "grimm", "curse_cat", "squad", "boba"),
        "care": ("hug", "cheer", "compliment", "flower", "comfort", "goodnight", "sunshine"),
        "play": ("sparkle", "improv", "story", "dance"),
    },
    "curse": {
        "banter": ("sushi", "insult", "hiss", "nap"),
        "play": ("hairball", "flick"),
    },
}

MILESTONES = (
    (1, "First interaction"),
    (5, "Familiar face"),
    (15, "Squad friend"),
    (35, "Trusted squadmate"),
    (70, "Squad veteran"),
    (100, "Squad legend"),
)


def interaction_category(persona, qualified_name):
    """Resolve a completed command name to a fixed category, never its arguments."""
    for category, names in INTERACTIONS.get(persona, {}).items():
        if qualified_name in names:
            return category
    return None


@dataclass(frozen=True)
class BondProfile:
    affinity: int
    counters: dict
    day: str
    day_count: int
    last_credit: float | None
    last_talk: float | None
    persona: str = ""
    branch: str | None = None
    completed_scenes: tuple[str, ...] = ()
    menu_epoch: str = ""
    menu_revision: int = 0

    @property
    def character_title(self):
        return persona_title(self.persona, self.affinity) if self.persona else self.tier

    @property
    def branch_badges(self):
        return branch_progress(self.persona, self.affinity, self.completed_scenes) if self.persona else {}

    @property
    def keepsakes(self):
        return tuple(scene.keepsake for scene in SCENES.get(self.persona, ()) if scene.slug in self.completed_scenes)

    @property
    def tier(self):
        return next((label for points, label in reversed(MILESTONES) if self.affinity >= points), "New acquaintance")

    @property
    def favorite(self):
        category = max(CATEGORIES, key=lambda name: self.counters[name])
        return category if self.counters[category] else None

    @property
    def achievements(self):
        badges = [name for points, name in MILESTONES if self.affinity >= points]
        if sum(bool(count) for count in self.counters.values()) >= 3:
            badges.append("Well-rounded")
        if self.counters["conversation"] >= 5:
            badges.append("Conversation regular")
        badges.extend(badge for names in self.branch_badges.values() for badge in names)
        if self.affinity == MAX_AFFINITY and self.persona:
            badges.append(self.character_title)
        return tuple(badges)


@dataclass(frozen=True)
class TalkResult:
    status: str
    profile: BondProfile | None
    credited: bool = False
    wait_seconds: int = 0


@dataclass(frozen=True)
class SceneResult:
    status: str
    profile: BondProfile | None
    credited: bool = False
    new_keepsake: bool = False
    wait_seconds: int = 0


class CharacterBonds:
    """A row exists only after a member explicitly joins this guild/persona."""

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else STATE_PATH
        with self._db() as db:
            # Concurrent persona processes may initialize the same legacy store.
            # Serialize schema inspection and the additive migration.
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                CREATE TABLE IF NOT EXISTS character_bonds (
                    guild_id TEXT NOT NULL,
                    member_id TEXT NOT NULL,
                    persona TEXT NOT NULL CHECK(persona IN ('grimm','bloom','curse')),
                    affinity INTEGER NOT NULL DEFAULT 0 CHECK(affinity BETWEEN 0 AND 100),
                    banter INTEGER NOT NULL DEFAULT 0,
                    care INTEGER NOT NULL DEFAULT 0,
                    play INTEGER NOT NULL DEFAULT 0,
                    conversation INTEGER NOT NULL DEFAULT 0,
                    day TEXT NOT NULL DEFAULT '',
                    day_count INTEGER NOT NULL DEFAULT 0,
                    last_credit REAL,
                    last_talk REAL,
                    active_branch TEXT,
                    scene_mask INTEGER NOT NULL DEFAULT 0,
                    menu_epoch TEXT NOT NULL DEFAULT '',
                    menu_revision INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(guild_id, member_id, persona)
                )
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(character_bonds)")}
            if "active_branch" not in columns:
                db.execute("ALTER TABLE character_bonds ADD COLUMN active_branch TEXT")
            if "scene_mask" not in columns:
                db.execute("ALTER TABLE character_bonds ADD COLUMN scene_mask INTEGER NOT NULL DEFAULT 0")
            if "menu_epoch" not in columns:
                db.execute("ALTER TABLE character_bonds ADD COLUMN menu_epoch TEXT NOT NULL DEFAULT ''")
            if "menu_revision" not in columns:
                db.execute("ALTER TABLE character_bonds ADD COLUMN menu_revision INTEGER NOT NULL DEFAULT 0")
            # Add an opaque generation to existing profiles, never resetting their progress.
            db.execute("UPDATE character_bonds SET menu_epoch=lower(hex(randomblob(16))) WHERE menu_epoch=''")

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            if os.name != "nt":
                self.path.chmod(0o600)
            db.execute("PRAGMA secure_delete=ON")
            db.row_factory = sqlite3.Row
            yield db

    @staticmethod
    def _key(guild, member, persona):
        if persona not in PERSONAS:
            raise ValueError("Unknown character")
        return str(guild), str(member), persona

    @staticmethod
    def _row(db, key):
        return db.execute("""
            SELECT persona, affinity, banter, care, play, conversation, day, day_count, last_credit, last_talk,
                   active_branch, scene_mask, menu_epoch, menu_revision
            FROM character_bonds WHERE guild_id=? AND member_id=? AND persona=?
        """, key).fetchone()

    @staticmethod
    def _profile(row):
        if row is None:
            return None
        persona = row["persona"]
        completed = tuple(scene.slug for index, scene in enumerate(SCENES[persona])
                          if row["scene_mask"] & (1 << index))
        return BondProfile(row["affinity"], {name: row[name] for name in CATEGORIES},
                           row["day"], row["day_count"], row["last_credit"], row["last_talk"],
                           persona, row["active_branch"], completed, row["menu_epoch"], row["menu_revision"])

    def join(self, guild, member, persona):
        """Return true only for a new opt-in. Rejoining never resets existing progress."""
        with self._db() as db:
            return db.execute("""
                INSERT OR IGNORE INTO character_bonds(guild_id,member_id,persona,menu_epoch) VALUES(?,?,?,lower(hex(randomblob(16))))
            """, self._key(guild, member, persona)).rowcount == 1

    def leave(self, guild, member, persona):
        """Delete exactly this member's guild/persona profile."""
        with self._db() as db:
            return db.execute("DELETE FROM character_bonds WHERE guild_id=? AND member_id=? AND persona=?",
                              self._key(guild, member, persona)).rowcount == 1

    def leave_guild(self, guild, persona):
        """Remove this character's profiles if its bot leaves the server."""
        if persona not in PERSONAS:
            raise ValueError("Unknown character")
        with self._db() as db:
            return db.execute("DELETE FROM character_bonds WHERE guild_id=? AND persona=?",
                              (str(guild), persona)).rowcount

    def get(self, guild, member, persona):
        with self._db() as db:
            return self._profile(self._row(db, self._key(guild, member, persona)))

    @staticmethod
    def _credit(db, key, row, category, now):
        # Cumulative affinity/counters and per-day rewards are bounded. A clock
        # correction backwards cannot reset the daily limit or bypass cooldown.
        day = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
        previous_day = row["day"]
        count = row["day_count"] if previous_day >= day else 0
        if (row["affinity"] >= MAX_AFFINITY or count >= DAILY_LIMIT
                or (row["last_credit"] is not None and now - row["last_credit"] < CREDIT_COOLDOWN)):
            return False
        db.execute(f"""
            UPDATE character_bonds SET affinity=affinity+1, {category}={category}+1,
                day=?, day_count=?, last_credit=?, menu_revision=menu_revision+1
            WHERE guild_id=? AND member_id=? AND persona=?
        """, (max(previous_day, day), count + 1, now, *key))
        return True

    def credit(self, guild, member, persona, category, *, now=None):
        """Credit an allowlisted interaction, never implicitly enroll a member."""
        if category not in CATEGORIES or category == "conversation":
            raise ValueError("Invalid direct interaction category")
        now = time.time() if now is None else now
        key = self._key(guild, member, persona)
        with self._db() as db:
            # Most members haven't opted in; an absent row needs no write lock.
            if self._row(db, key) is None:
                return False
            db.execute("BEGIN IMMEDIATE")
            row = self._row(db, key)
            return bool(row is not None and self._credit(db, key, row, category, now))

    def talk(self, guild, member, persona, *, now=None):
        """One scripted conversation per minute; credit uses the same reward limits."""
        now = time.time() if now is None else now
        key = self._key(guild, member, persona)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._row(db, key)
            if row is None:
                return TalkResult("not_joined", None)
            if row["last_talk"] is not None:
                remaining = TALK_COOLDOWN - (now - row["last_talk"])
                if remaining > 0:
                    return TalkResult("cooldown", self._profile(row), wait_seconds=min(TALK_COOLDOWN, math.ceil(remaining)))
            db.execute("UPDATE character_bonds SET last_talk=?, menu_revision=menu_revision+1 WHERE guild_id=? AND member_id=? AND persona=?",
                       (now, *key))
            credited = self._credit(db, key, row, "conversation", now)
            return TalkResult("ok", self._profile(self._row(db, key)), credited=credited)

    def choose_branch(self, guild, member, persona, branch):
        """Change a voluntary branch preference without granting or losing progress."""
        key = self._key(guild, member, persona)
        if branch is not None and get_branch(persona, branch) is None:
            return "invalid"
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._row(db, key)
            if row is None:
                return "not_joined"
            if branch is not None and row["affinity"] < BRANCH_UNLOCK:
                return "locked"
            if row["active_branch"] == branch:
                return "unchanged"
            db.execute("UPDATE character_bonds SET active_branch=?, menu_revision=menu_revision+1 WHERE guild_id=? AND member_id=? AND persona=?",
                       (branch, *key))
            return "ok"

    def scene(self, guild, member, persona, slug, choice, *, now=None, expected=None):
        """Play a fixed scene with one recorded keepsake; share talk/affinity limits."""
        now = time.time() if now is None else now
        key = self._key(guild, member, persona)
        scene = get_scene(persona, slug)
        if scene is None or choice not in ("a", "b"):
            return SceneResult("invalid", None)
        mask = 1 << SCENES[persona].index(scene)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._row(db, key)
            if row is None:
                return SceneResult("not_joined", None)
            if expected is not None and (row["menu_epoch"], row["menu_revision"]) != expected:
                return SceneResult("stale", self._profile(row))
            if row["affinity"] < scene.minimum:
                return SceneResult("locked", self._profile(row))
            if row["last_talk"] is not None:
                remaining = TALK_COOLDOWN - (now - row["last_talk"])
                if remaining > 0:
                    return SceneResult("cooldown", self._profile(row),
                                       wait_seconds=min(TALK_COOLDOWN, math.ceil(remaining)))
            first = not bool(row["scene_mask"] & mask)
            db.execute("""UPDATE character_bonds SET last_talk=?, scene_mask=scene_mask | ?, menu_revision=menu_revision+1
                          WHERE guild_id=? AND member_id=? AND persona=?""", (now, mask, *key))
            credited = self._credit(db, key, row, scene.categories[0 if choice == "a" else 1], now)
            return SceneResult("ok", self._profile(self._row(db, key)), credited, first)

    def squad_scores(self, guild, member):
        """Read only this member's opted-in characters in this guild."""
        with self._db() as db:
            rows = db.execute("SELECT persona, affinity FROM character_bonds WHERE guild_id=? AND member_id=?",
                              (str(guild), str(member)))
            return {row["persona"]: row["affinity"] for row in rows}
