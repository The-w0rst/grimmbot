"""Curse-owned, restart-safe quickstart for the confirmed campaign channel."""
import asyncio
from contextlib import closing
from dataclasses import dataclass
import json
import logging
from pathlib import Path
import secrets
import sqlite3

import discord
from discord.ext import commands, tasks

from src.campaign import CLASSES, MAX_PARTY, QUESTS, DB_PATH as CAMPAIGN_DB
from src.server_layout import read_state


logger = logging.getLogger(__name__)
DB_PATH = Path(__file__).resolve().parents[1] / "config" / "campaign_welcome.sqlite3"
HEADER = "**Neon Goon City | Start Here**"
CARD = (
    f"{HEADER}\n"
    "Welcome to my city, mortal. I'm Curse, your cat-shaped dungeon master. "
    "Adventure with Grimm and Bloom, tackle cyberpunk missions, and roll for loot. Keep your paws off my sushi.\n\n"
    f"**Party:** Play solo or with up to {MAX_PARTY} active players. Progress saves between sessions.\n"
    "**1. Start a campaign:** `?cyberstart medium medium`\n"
    "Choose easy, medium or hard, and short, medium or long. "
    "Use `?cyberstart` alone to resume an existing campaign; it does not reset your save.\n"
    "**2. Join the adventure:** `?cybercreate solo` (each player chooses their own class).\n"
    f"Classes: {', '.join(CLASSES)}. Add an optional background after the class.\n"
    "**3. Find your next move:** `?cyberquest` or `?cyberhelp` for the complete gameplay menu.\n"
    "`?cyberparty` shows the party and turn order. Use `?cybertactics` to preview combat choices.\n\n"
    "**Finished a campaign?** A server manager or owner can begin a fresh adventure with "
    "`?cybernew medium medium CONFIRM` after the finale. This does not erase the old chat."
)


def lifecycle(path, guild_id, channel_id):
    """Read committed completion/reset identities, never modifying campaign data."""
    path = Path(path)
    if not path.exists():
        return None, None
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.execute("BEGIN")
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        key = (str(guild_id), str(channel_id))
        completion = reset = None
        reset_time = float("-inf")
        if "campaigns" in tables:
            row = db.execute("SELECT data FROM campaigns WHERE guild=? AND channel=?", key).fetchone()
            if row:
                data = json.loads(row[0])
                if not isinstance(data, dict):
                    raise ValueError("Invalid campaign state")
                if (data.get("chapter", 0) >= len(QUESTS) and data.get("ending")
                        and isinstance(data.get("campaign_id"), str) and data["campaign_id"]):
                    completion = data["campaign_id"]
        if "campaign_reset_archive" in tables:
            row = db.execute("SELECT reset_id, archived_at FROM campaign_reset_archive WHERE guild=? AND channel=? "
                             "ORDER BY archived_at DESC, reset_id DESC LIMIT 1", key).fetchone()
            if row:
                reset, reset_time = row
        if completion is None and "campaign_completed_archive" in tables:
            # A completed campaign may already have been replaced when Curse
            # reconnects. The completed-only archive proves its identity without
            # treating that ordinary new-campaign operation as a cleanup.
            row = db.execute("SELECT campaign_id, archived_at FROM campaign_completed_archive "
                             "WHERE guild=? AND channel=? ORDER BY archived_at DESC,campaign_id DESC LIMIT 1", key).fetchone()
            if row and row[1] > reset_time:
                completion = row[0]
        return completion, reset


@dataclass(frozen=True)
class Binding:
    nonce: str
    message_id: int | None
    generation: str
    seen_reset: str | None
    floor: int | None
    retire_pending: bool


class WelcomeStore:
    """Local channel-scoped bindings and lifecycle identities, not player data."""

    def __init__(self, path=DB_PATH):
        self.path = Path(path)

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path)
        db.execute("CREATE TABLE IF NOT EXISTS campaign_welcome ("
                   "guild_id TEXT NOT NULL, channel_id TEXT NOT NULL, "
                   "nonce TEXT NOT NULL, message_id TEXT, PRIMARY KEY (guild_id, channel_id))")
        # In-place upgrade of the initial card registry, preserving its exact ID.
        current = {row[1] for row in db.execute("PRAGMA table_info(campaign_welcome)")}
        for name, spec in (
            ("generation", "TEXT NOT NULL DEFAULT 'initial'"),
            ("seen_reset", "TEXT"),
            ("floor", "TEXT DEFAULT '0'"),
            ("retire_pending", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if name not in current:
                db.execute(f"ALTER TABLE campaign_welcome ADD COLUMN {name} {spec}")
        return db

    @staticmethod
    def _row(db, key):
        row = db.execute("SELECT nonce,message_id,generation,seen_reset,floor,retire_pending "
                         "FROM campaign_welcome WHERE guild_id=? AND channel_id=?", key).fetchone()
        if row:
            nonce, message_id, generation, reset, floor, retire = row
            return Binding(nonce, int(message_id) if message_id else None,
                           generation, reset, int(floor) if floor is not None else None, bool(retire))
        return None

    def prepare(self, guild_id, channel_id, completion=None, reset=None):
        key = (str(guild_id), str(channel_id))
        with closing(self._connect()) as db, db:
            current = self._row(db, key)
            if current is None:
                # With an observed completion/reset, publish a fresh card at the
                # bottom even when a legacy quickstart already exists.
                generation = f"completed:{completion}" if completion else f"reset:{reset}" if reset else "initial"
                db.execute("INSERT INTO campaign_welcome "
                           "(guild_id,channel_id,nonce,message_id,generation,seen_reset,floor,retire_pending) "
                           "VALUES (?,?,?,?,?,?,?,?)",
                           (*key, secrets.token_hex(10), None, generation, reset,
                            "0" if generation == "initial" else None, int(generation != "initial")))
            else:
                generation = current.generation
                if completion:
                    generation = f"completed:{completion}"
                elif reset and current.seen_reset != reset:
                    generation = f"reset:{reset}"
                if generation != current.generation:
                    # Preserve the previous Discord pin until the replacement is
                    # confirmed pinned. Establish a new history floor before send.
                    db.execute("UPDATE campaign_welcome SET nonce=?,message_id=NULL,generation=?,"
                               "seen_reset=?,floor=NULL,retire_pending=1 WHERE guild_id=? AND channel_id=?",
                               (secrets.token_hex(10), generation, reset or current.seen_reset, *key))
                elif reset and reset != current.seen_reset:
                    db.execute("UPDATE campaign_welcome SET seen_reset=? WHERE guild_id=? AND channel_id=?",
                               (reset, *key))
            return self._row(db, key)

    def binding(self, guild_id, channel_id):
        result = self.prepare(guild_id, channel_id)
        return result.nonce, result.message_id

    def remember(self, guild_id, channel_id, message_id):
        with closing(self._connect()) as db, db:
            db.execute("UPDATE campaign_welcome SET message_id=? WHERE guild_id=? AND channel_id=?",
                       (str(message_id), str(guild_id), str(channel_id)))

    def set_floor(self, guild_id, channel_id, floor):
        with closing(self._connect()) as db, db:
            db.execute("UPDATE campaign_welcome SET floor=? WHERE guild_id=? AND channel_id=?",
                       (str(floor), str(guild_id), str(channel_id)))

    def renew(self, guild_id, channel_id, floor):
        with closing(self._connect()) as db, db:
            nonce = secrets.token_hex(10)
            db.execute("UPDATE campaign_welcome SET nonce=?,message_id=NULL,floor=? WHERE guild_id=? AND channel_id=?",
                       (nonce, str(floor), str(guild_id), str(channel_id)))
            return nonce

    def retired(self, guild_id, channel_id):
        with closing(self._connect()) as db, db:
            db.execute("UPDATE campaign_welcome SET retire_pending=0 WHERE guild_id=? AND channel_id=?",
                       (str(guild_id), str(channel_id)))


def is_card(message, bot_id, channel_id):
    return (getattr(message.author, "id", None) == bot_id
            and message.channel.id == channel_id
            and message.content.startswith(HEADER + "\n"))


class CampaignWelcomeCog(commands.Cog):
    """Only Curse posts and maintains the pinned gameplay introduction."""

    def __init__(self, bot, store=None, campaign_db=CAMPAIGN_DB):
        self.bot = bot
        self.store = store if store is not None else WelcomeStore()
        self.lock = asyncio.Lock()
        self.campaign_db = campaign_db

    async def cog_load(self):
        self.reconcile.start()

    async def cog_unload(self):
        self.reconcile.cancel()

    async def ensure(self, guild, channel):
        async with self.lock:
            if guild.me is None or channel.guild.id != guild.id or channel.type != discord.ChannelType.text:
                return
            permissions = channel.permissions_for(guild.me)
            can_pin = getattr(permissions, "pin_messages", getattr(permissions, "manage_messages", False))
            if not (permissions.view_channel and permissions.read_message_history and permissions.send_messages
                    and can_pin):
                return
            bot_id = self.bot.user.id
            completion, reset = await asyncio.to_thread(lifecycle, self.campaign_db, guild.id, channel.id)
            record = await asyncio.to_thread(self.store.prepare, guild.id, channel.id, completion, reset)
            nonce, saved_id, floor = record.nonce, record.message_id, record.floor
            if floor is None:
                # New generation: snapshot the newest message BEFORE sending.
                # A later retry may only adopt a card posted after this boundary.
                floor = 0
                async for newest in channel.history(limit=1):
                    floor = newest.id
                await asyncio.to_thread(self.store.set_floor, guild.id, channel.id, floor)
            existing = None
            if saved_id:
                try:
                    candidate = await channel.fetch_message(saved_id)
                    if is_card(candidate, bot_id, channel.id):
                        existing = candidate
                except discord.NotFound:
                    pass
            if existing is None:
                if saved_id:
                    # A deleted/invalid current card must not resurrect any
                    # retired historical card, even if old chat remains.
                    floor = max(floor, saved_id)
                    nonce = await asyncio.to_thread(self.store.renew, guild.id, channel.id, floor)
                existing = next((m for m in await channel.pins()
                                 if m.id > floor and is_card(m, bot_id, channel.id)), None)
                if existing is None:
                    async for candidate in channel.history(limit=100):
                        if candidate.id > floor and is_card(candidate, bot_id, channel.id):
                            existing = candidate
                            break
            if existing is None:
                # discord.py enforces supplied nonces on send. A lost response
                # cannot create a second post on the next immediate retry.
                existing = await channel.send(CARD, nonce=nonce, allowed_mentions=discord.AllowedMentions.none())
            if not is_card(existing, bot_id, channel.id):
                return
            # Commit before pinning: partial pin failures retry the same message.
            if existing.id != saved_id:
                await asyncio.to_thread(self.store.remember, guild.id, channel.id, existing.id)
            if existing.content != CARD:
                await existing.edit(content=CARD, allowed_mentions=discord.AllowedMentions.none())
            if not existing.pinned:
                await existing.pin(reason="Neon Goon City campaign quickstart")
            if record.retire_pending:
                # Only retire Curse's older exact quickstart posts, only after
                # the replacement is pinned. Never delete an old message.
                for old in await channel.pins():
                    if old.id != existing.id and is_card(old, bot_id, channel.id):
                        await old.unpin(reason="Neon Goon City campaign quickstart superseded")
                await asyncio.to_thread(self.store.retired, guild.id, channel.id)

    async def reconcile_once(self, only_guild_id=None):
        # Goon atomically saves the channel mapping after successful setup.
        # Read only that mapping; do not act on a coincidentally named channel.
        try:
            mapping = await asyncio.to_thread(read_state)
            if not isinstance(mapping, dict):
                return
        except (OSError, ValueError):
            return
        for guild in self.bot.guilds:
            if only_guild_id is not None and guild.id != only_guild_id:
                continue
            record = mapping.get(str(guild.id), {})
            channels = record.get("channels", {}) if isinstance(record, dict) else {}
            channel_id = channels.get("campaign") if isinstance(channels, dict) else None
            if not isinstance(channel_id, int):
                continue
            channel = guild.get_channel(channel_id)
            if channel is None or channel not in guild.text_channels:
                continue
            try:
                await self.ensure(guild, channel)
            except (discord.HTTPException, OSError, sqlite3.Error, ValueError, TypeError):
                logger.warning("Could not reconcile campaign quickstart for guild %s; retrying later.", guild.id)

    @tasks.loop(seconds=60)
    async def reconcile(self):
        await self.reconcile_once()

    @reconcile.before_loop
    async def before_reconcile(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(CampaignWelcomeCog(bot))
