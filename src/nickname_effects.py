"""One reversible, local nickname effect per guild/member across character processes."""
import asyncio
from contextlib import closing, contextmanager
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import sqlite3
import time
import uuid

import discord

from src.cosmetic_roles import cosmetic_role
from src.role_safety import safe_fun_role, target_allowed

ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "config" / "nickname_effects.sqlite3"
LEGACY_PATH = ROOT / "config" / "curse_effects.json"
DURATION = 24 * 60 * 60
LEASE_SECONDS = 5 * 60
logger = logging.getLogger(__name__)


GRIMM_NICKNAMES = [
    'Bone-for-brains',
    'Lopsided bonehead',
    'Spineless clank',
    'Gloomy goon',
    'Dusty dingbat',
    'Clattering fool',
    'Creaky numbskull',
    'Rattle-boned scatterbrain',
    'Moldy misfit',
    'Walking pile of leftovers',
    'Half-baked horror',
    'Crooked cranium',
    'Shaky shinbone',
    'Dust-covered dunce',
    'Wobbly wishbone',
]

BLOOM_NICKNAMES = [
    'Sunshine Sprout',
    'Glitterbug',
    'Petal Pal',
    'Boba Buddy',
    'Daisy Darling',
    'Sparkle Sprite',
    'Sweet Pea',
    'Confetti Cutie',
    'Bloom Buddy',
    'Rainbow Bean',
    'Peach Puff',
    'Honey Blossom',
    'Cosmic Flower',
    'Starshine',
    'Marshmallow',
]

CURSE_NAMES = [
    'Fish-Breath',
    'Glitter-Paws',
    'Captain Hairball',
    'Tuna Breath',
    'Sir Whiskers',
    'Meow Master',
    'Sneaky Paws',
    'Fuzzy Brain',
    'Noodle Cat',
    'Sock Stealer',
    'Pillow Hog',
    'Dust Bunny',
    'Lint Licker',
    'Yarn Chaser',
    'Biscuit Bandit',
    'Cranky Claws',
    'Fent Sniffer',
    'Sardine Breath',
    'Laser Dodger',
    'Couch Shredder',
    'Midnight Muncher',
    'Ghost Whisperer',
    'Soggy Paws',
    'Sleepy Tail',
    'Glitter Magnet',
    'Tuna Troublemaker',
    'Whisker Wiggler',
    'Sock Nibbler',
    'Furball Frenzy',
    'Shadow Sneaker',
    'Yawn Master',
    'Snack Thief',
    'Paw Licker',
    'Cuddle Dodger',
    'Dream Chaser',
    'Purr Monster',
    'Tail Biter',
    'Glitter Dodger',
    'Scarf Snuggler',
    'Crate Hider',
    'Nap Champ',
    'Spooky Snoozer',
    'Bacon Beggar',
    'Puzzle Whiskers',
    'Nickname Nuisance',
    'Whisker Wizard',
    'Sleepy Sprite',
    'Fancy Fangs',
    'Cloud Hopper',
    'Soft Stepper',
]

CURSE_BLOCK_ROLES = ("Grimm's Shield", "Bloom's Blessing")


def curse_protected(member):
    return any(role.name in CURSE_BLOCK_ROLES for role in member.roles)


@dataclass
class Lease:
    guild_id: str
    member_id: str
    token: str
    previous: dict | None


class NicknameLedger:
    """Short SQLite transactions reserve a member before any asynchronous Discord edit."""

    def __init__(self, path=None, legacy_path=None):
        self.path = Path(path) if path is not None else STATE_PATH
        self.legacy_path = Path(legacy_path) if legacy_path is not None else (LEGACY_PATH if path is None else None)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                CREATE TABLE IF NOT EXISTS nickname_effects (
                    guild_id TEXT NOT NULL, member_id TEXT NOT NULL,
                    record TEXT, expires REAL NOT NULL,
                    lease TEXT, lease_until REAL NOT NULL DEFAULT 0,
                    PRIMARY KEY(guild_id, member_id)
                )
            """)
            db.execute("CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY)")
            self._migrate(db)

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            if os.name != "nt":
                self.path.chmod(0o600)
            db.row_factory = sqlite3.Row
            yield db

    def _migrate(self, db):
        if db.execute("SELECT 1 FROM metadata WHERE key='legacy_curse_imported'").fetchone():
            return
        if self.legacy_path is not None and self.legacy_path.exists():
            try:
                legacy = json.loads(self.legacy_path.read_text(encoding="utf-8"))
                if not isinstance(legacy, dict):
                    raise ValueError("legacy state is not a mapping")
            except (ValueError, OSError):
                logger.warning("Legacy Curse undo file could not be read; it was preserved.")
                return
            expires = time.time() + DURATION
            for guild, members in legacy.items():
                if not str(guild).isdigit() or not isinstance(members, dict):
                    continue
                for member, old in members.items():
                    if not str(member).isdigit() or not isinstance(old, dict):
                        continue
                    original, applied = old.get("original_nick"), old.get("applied_nick")
                    if ((original is not None and not isinstance(original, str))
                            or (applied is not None and not isinstance(applied, str))
                            or not isinstance(old.get("curse"), str)
                            or not isinstance(old.get("display_name"), str)):
                        continue
                    record = {"persona": "curse", "label": old["curse"], "original_nick": original,
                              "display_name": old["display_name"], "applied_nick": applied,
                              "owned_nicks": [applied] if applied is not None else [],
                              "role_id": None, "expires_at": expires}
                    db.execute("INSERT OR IGNORE INTO nickname_effects(guild_id,member_id,record,expires) VALUES (?,?,?,?)",
                               (str(guild), str(member), json.dumps(record), expires))
        db.execute("INSERT INTO metadata VALUES ('legacy_curse_imported')")

    def get(self, guild, member, *, persona=None, now=None):
        now = time.time() if now is None else now
        with self._db() as db:
            row = db.execute("SELECT record FROM nickname_effects WHERE guild_id=? AND member_id=? AND expires>?",
                             (str(guild), str(member), now)).fetchone()
        record = json.loads(row["record"]) if row and row["record"] else None
        return record if record and (persona is None or record["persona"] == persona) else None

    def list(self, guild, *, persona=None, now=None):
        now = time.time() if now is None else now
        with self._db() as db:
            rows = db.execute("SELECT record FROM nickname_effects WHERE guild_id=? AND record IS NOT NULL AND expires>?",
                              (str(guild), now)).fetchall()
        records = [json.loads(row["record"]) for row in rows]
        return [record for record in records if persona is None or record["persona"] == persona]

    def expired(self, *, now=None, limit=50):
        now = time.time() if now is None else now
        with self._db() as db:
            rows = db.execute("""
                SELECT guild_id, member_id, record FROM nickname_effects
                WHERE record IS NOT NULL AND expires<=? AND lease_until<=?
                ORDER BY expires LIMIT ?
            """, (now, now, limit)).fetchall()
        return [(int(row["guild_id"]), int(row["member_id"]), json.loads(row["record"])) for row in rows]

    def claim(self, guild, member, persona, *, operation="apply", now=None):
        """Reserve an operation; return (lease, conflict/status) without holding a DB lock during I/O."""
        now = time.time() if now is None else now
        guild, member = str(guild), str(member)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM nickname_effects WHERE guild_id=? AND member_id=?", (guild, member)).fetchone()
            if row and row["lease_until"] > now:
                return None, "busy"
            previous = json.loads(row["record"]) if row and row["record"] else None
            if operation != "apply" and previous is None:
                return None, "missing"
            if previous and operation != "expire" and previous["persona"] != persona:
                return None, previous["persona"]
            if operation == "expire" and previous["expires_at"] > now:
                return None, "not_due"
            token = uuid.uuid4().hex
            db.execute("""
                INSERT INTO nickname_effects(guild_id,member_id,record,expires,lease,lease_until)
                VALUES(?,?,?,?,?,?) ON CONFLICT(guild_id,member_id)
                DO UPDATE SET lease=excluded.lease,lease_until=excluded.lease_until
            """, (guild, member, None, now + DURATION, token, now + LEASE_SECONDS))
            return Lease(guild, member, token, previous), None

    def save(self, lease, record):
        """Persist the intended undo information before contacting Discord."""
        with self._db() as db:
            updated = db.execute("""
                UPDATE nickname_effects SET record=?,expires=?
                WHERE guild_id=? AND member_id=? AND lease=?
            """, (json.dumps(record), record["expires_at"], lease.guild_id, lease.member_id, lease.token))
            if updated.rowcount != 1:
                raise RuntimeError("Nickname operation lease lost")

    def finish(self, lease, record=None):
        with self._db() as db:
            if record is not None:
                db.execute("""
                    UPDATE nickname_effects SET record=?,expires=?,lease=NULL,lease_until=0
                    WHERE guild_id=? AND member_id=? AND lease=?
                """, (json.dumps(record), record["expires_at"], lease.guild_id, lease.member_id, lease.token))
            else:
                db.execute("DELETE FROM nickname_effects WHERE guild_id=? AND member_id=? AND lease=?",
                           (lease.guild_id, lease.member_id, lease.token))


def target_authorized(guild, actor, member):
    """A member opts in for themselves; other targets require an actual server admin."""
    if guild is None or getattr(member, "bot", False):
        return False
    member_guild = getattr(member, "guild", guild)
    if getattr(member_guild, "id", None) != guild.id:
        return False
    if actor.id == member.id:
        return True
    return bool(getattr(getattr(actor, "guild_permissions", None), "administrator", False)
                and guild.me is not None and target_allowed(guild, actor, member))


def can_manage_member(guild, member):
    return bool(guild.me is not None and not member.bot and member.id != guild.owner_id
                and member.id != guild.me.id and member.top_role < guild.me.top_role)


def can_rename(guild, member):
    return bool(can_manage_member(guild, member) and guild.me.guild_permissions.manage_nicknames)


def safely_cosmetic_role(guild, role):
    """A cosmetic role must grant or deny no server or channel permissions."""
    if not safe_fun_role(guild, role) or role.permissions.value:
        return False
    return all(channel.overwrites_for(role).is_empty() for channel in guild.channels)


def nickname_text(label, display_name):
    """Keep the original visible name under Discord's 32-character nickname limit."""
    # Prefer the actual display name over a long title. Reserve room for
    # both components even when the display name already fills the limit.
    display_name = display_name[:24]
    label = label[:31 - len(display_name)]
    return f"{label} {display_name}"


async def _request(awaitable):
    return await asyncio.wait_for(awaitable, timeout=30)


async def fresh_member(guild, member):
    """Cached member nicknames may be stale across independent bot processes."""
    if hasattr(guild, "fetch_member"):
        return await _request(guild.fetch_member(member.id))
    return member


def _conflict(status):
    if status == "busy":
        return "A nickname effect is being changed right now. Please try again shortly."
    if status == "missing":
        return "No saved nickname effect to remove."
    names = {"grimm": "!unnickname", "bloom": "*unnickname", "curse": "?uncurse_me"}
    return f"A temporary {status.title()} effect already owns this nickname. Use `{names.get(status, 'the undo command')}` first or wait for expiry."


class NicknameEffects:
    def __init__(self, ledger=None):
        self._ledger = ledger

    @property
    def ledger(self):
        if self._ledger is None:
            self._ledger = NicknameLedger()
        return self._ledger

    async def apply(self, guild, actor, member, persona, label, *, grant_cursed_role=False):
        """Record undo intent first. Never stack or steal another character's effect.

        grant_cursed_role is retained for older callers; every confirmed nickname
        now attempts its matching cosmetic role, including pet and manual curses.
        """
        if not target_authorized(guild, actor, member):
            return "That target is outside your moderation hierarchy; only self or an authorized administrator can apply an effect."
        lease, conflict = self.ledger.claim(guild.id, member.id, persona)
        if lease is None:
            return _conflict(conflict)
        record = lease.previous
        try:
            member = await fresh_member(guild, member)
            if not target_authorized(guild, actor, member):
                return "That target is outside your moderation hierarchy."
            if persona == "curse" and curse_protected(member):
                return f"{member.display_name} is protected from curses."
            rename = can_rename(guild, member)
            # Curse may still give an opted-in member a banter-only curse when Discord
            # prevents a nickname edit (e.g. a server owner).
            if not rename and (persona != "curse" or actor.id != member.id):
                return "Your nickname stays unchanged (Discord role hierarchy or permissions). No new effect was applied."
            owned = record["owned_nicks"] if record else []
            if record and member.nick in owned:
                original, base = record["original_nick"], record["display_name"]
            else:
                original, base, owned = member.nick, member.display_name, []
            nickname = nickname_text(label, base) if rename else None
            role_id = record.get("role_id") if record else None
            record = {"persona": persona, "label": label, "original_nick": original, "display_name": base,
                      "applied_nick": nickname, "owned_nicks": list(dict.fromkeys(owned + ([nickname] if nickname else []))),
                      "role_id": role_id, "expires_at": time.time() + DURATION}
            self.ledger.save(lease, record)
            confirmed = False
            if nickname is not None:
                try:
                    await _request(member.edit(nick=nickname, reason=f"{persona.title()} temporary cosmetic nickname"))
                except (discord.HTTPException, asyncio.TimeoutError):
                    # The request may have reached Discord; preserve both possible
                    # bot-owned nicknames for conditional undo rather than guessing.
                    pass
                else:
                    record["owned_nicks"] = [nickname]
                    confirmed = True
                    self.ledger.save(lease, record)
            role_name = None
            if confirmed:
                role_name = await self._sync_cosmetic_role(guild, member, lease, record)
            undo = {"grimm": "!unnickname", "bloom": "*unnickname", "curse": "?uncurse_me"}[persona]
            if confirmed:
                role_note = (f" Your cosmetic role is **{role_name}**."
                             if role_name else " No cosmetic role change was confirmed.")
                return (f"{persona.title()} gives **{base}** the nickname **{nickname}** for 24 hours!"
                        f"{role_note} Use `{undo}` to undo.")
            if nickname is None:
                return (f"Curse rolls **{label}** for {base}! Your nickname stays unchanged (Discord hierarchy or permissions). "
                        f"This banter-only curse expires in 24 hours; use `{undo}` to remove it.")
            return (f"{persona.title()} rolled **{label}**, but Discord did not confirm the nickname change. "
                    f"Undo details are saved for 24-hour recovery; use `{undo}` to clear them.")
        except (discord.HTTPException, asyncio.TimeoutError):
            return "Discord could not verify this member. No new effect was applied."
        finally:
            self.ledger.finish(lease, record)

    async def _sync_cosmetic_role(self, guild, member, lease, record):
        """Keep one bot-owned cosmetic role synchronized with a confirmed nickname."""
        name = cosmetic_role(record["persona"], record["label"])
        matches = [role for role in guild.roles if role.name.casefold() == name.casefold()]
        # Provision through managed server setup, not concurrent gameplay workers.
        # Missing/ambiguous roles or unsafe manual settings must not block nicknames.
        role = matches[0] if len(matches) == 1 else None
        # Even a zero-permission role can alter moderation hierarchy if it is
        # higher than the member's existing role. Only grant below that role.
        safe = bool(role and can_manage_member(guild, member) and safely_cosmetic_role(guild, role)
                    and (role in member.roles or role < member.top_role))
        old_id = record["role_id"]
        if old_id is not None and (not safe or old_id != str(role.id)):
            if not await self._clear_role(guild, member, record):
                return None
            self.ledger.save(lease, record)
        if not safe:
            return None
        if role in member.roles:
            # Do not claim roles assigned independently or before this effect.
            return role.name if record["role_id"] == str(role.id) else None
        record["role_id"] = str(role.id)
        self.ledger.save(lease, record)
        try:
            await _request(member.add_roles(role, reason="Temporary persona cosmetic role"))
        except (discord.Forbidden, discord.NotFound):
            # A definite rejection did not grant a role; never claim it.
            record["role_id"] = None
            self.ledger.save(lease, record)
            return None
        except (discord.HTTPException, asyncio.TimeoutError):
            # Ambiguous delivery may have applied the role. Preserve recovery
            # information, but do not announce an unconfirmed grant.
            logger.warning("Temporary cosmetic role could not be confirmed.")
            return None
        return role.name

    async def clear(self, guild, actor, member, persona, *, expired=False):
        if not expired and not target_authorized(guild, actor, member):
            return "That target is outside your moderation hierarchy."
        lease, conflict = self.ledger.claim(guild.id, member.id, persona, operation="expire" if expired else "clear")
        if lease is None:
            return "" if expired else _conflict(conflict)
        record = lease.previous
        try:
            try:
                member = await fresh_member(guild, member)
            except discord.NotFound:
                # A member no longer in this guild has no live guild nickname/roles.
                record = None
                return "Member left; saved effect removed."
            if not expired and not target_authorized(guild, actor, member):
                return "That target is outside your moderation hierarchy."
            nick_restored = True
            if member.nick in record["owned_nicks"] and member.nick != record["original_nick"]:
                if not can_rename(guild, member):
                    nick_restored = False
                else:
                    try:
                        await _request(member.edit(nick=record["original_nick"], reason="Restore previous nickname"))
                    except (discord.HTTPException, asyncio.TimeoutError):
                        nick_restored = False
            if nick_restored:
                # A later independent member/staff edit is intentionally left untouched.
                record["owned_nicks"] = []
                record["applied_nick"] = None
                self.ledger.save(lease, record)
            role_cleared = await self._clear_role(guild, member, record)
            if nick_restored and role_cleared:
                record = None
                return "The temporary nickname effect has been lifted. Independent edits were left unchanged."
            return "Discord would not let me restore the nickname or role yet. The undo record remains for retry."
        except (discord.HTTPException, asyncio.TimeoutError):
            return "Discord could not verify this member; the undo record remains for retry."
        finally:
            self.ledger.finish(lease, record)

    async def _clear_role(self, guild, member, record):
        if record["role_id"] is None:
            return True
        role = guild.get_role(int(record["role_id"]))
        if role is None or role not in member.roles:
            record["role_id"] = None
            return True
        if not can_manage_member(guild, member) or not safely_cosmetic_role(guild, role):
            return False
        try:
            await _request(member.remove_roles(role, reason="Expire or undo temporary persona cosmetic role"))
        except (discord.HTTPException, asyncio.TimeoutError):
            return False
        record["role_id"] = None
        return True

    async def expire_due(self, bot):
        """Any available squad bot may retry expiry; the shared lease prevents duplicate edits."""
        for guild_id, member_id, record in self.ledger.expired():
            guild = bot.get_guild(guild_id)
            if guild is None or getattr(guild, "unavailable", False):
                continue
            member = guild.get_member(member_id)
            # A cache miss isn't evidence the member left; clear() verifies via REST.
            if member is None:
                member = discord.Object(id=member_id)
            await self.clear(guild, None, member, record["persona"], expired=True)
