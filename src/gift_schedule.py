"""Durable, per-guild claims for scheduled character gifts and daily curses.

Claim before any Discord side effect. A crash after a claim might miss that
occurrence; retrying an uncertain delivery could grant a second gift instead.
The next occurrence remains scheduled. Dry runs never claim or write anything.
"""

from contextlib import closing
import datetime as dt
import hashlib
import logging
from pathlib import Path
import random
import secrets
import sqlite3

import discord

from src.role_safety import SENSITIVE_ROLE_FLAGS, privileged
from src.server_layout import public_announcement_channel


DB_PATH = Path(__file__).resolve().parents[1] / "config" / "gift_schedule.sqlite3"
DAY = 24 * 60 * 60
PERSONAS = ("grimm", "bloom", "curse")
COLLECTION_SOURCES = (*PERSONAS, "cyber", "owner")
RARITIES = ("common", "rare", "legendary")
logger = logging.getLogger(__name__)


def _timestamp(now=None):
    return dt.datetime.now(dt.timezone.utc).timestamp() if now is None else float(now)


def noon_bounds(now):
    """Noon UTC today and tomorrow (seconds since epoch)."""
    today = dt.datetime.fromtimestamp(now, dt.timezone.utc).replace(
        hour=12, minute=0, second=0, microsecond=0
    ).timestamp()
    return today, today + DAY


class GiftSchedule:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else DB_PATH

    def _connect(self):
        self.path.parent.mkdir(exist_ok=True, parents=True)
        con = sqlite3.connect(self.path, timeout=5)
        con.execute("""
            CREATE TABLE IF NOT EXISTS gift_schedule (
                guild_id INTEGER NOT NULL,
                event TEXT NOT NULL,
                next_due REAL NOT NULL,
                member_id INTEGER,
                display_name TEXT,
                curse_name TEXT,
                PRIMARY KEY (guild_id, event)
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS gift_collection (
                guild_id INTEGER NOT NULL,
                event TEXT NOT NULL,
                occurrence REAL NOT NULL,
                member_id INTEGER NOT NULL,
                gift_id TEXT NOT NULL UNIQUE,
                persona TEXT NOT NULL,
                item TEXT NOT NULL,
                rarity TEXT NOT NULL,
                positive INTEGER NOT NULL,
                PRIMARY KEY (guild_id, event, occurrence)
            )
        """)
        con.execute("""
            CREATE INDEX IF NOT EXISTS gift_collection_owner
            ON gift_collection(guild_id, member_id, persona)
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS gift_trade (
                trade_id TEXT PRIMARY KEY,
                guild_id INTEGER NOT NULL,
                maker_id INTEGER NOT NULL,
                taker_id INTEGER NOT NULL,
                offered TEXT NOT NULL,
                requested TEXT NOT NULL,
                expires REAL NOT NULL,
                status TEXT NOT NULL
            )
        """)
        return con

    def claim(self, guild_id, event, *, noon=False, daily_curse=None, award=None, now=None):
        now = _timestamp(now)
        if noon:
            due, next_due = noon_bounds(now)
            if now < due:
                # No missed-event catch-up before today's noon.
                return False
        else:
            next_due = now + DAY

        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                "SELECT next_due FROM gift_schedule WHERE guild_id=? AND event=?",
                (guild_id, event),
            ).fetchone()
            if row is not None and row[0] > now:
                return False
            member_id, display_name, curse_name = daily_curse or (None, None, None)
            con.execute("""
                INSERT INTO gift_schedule
                    (guild_id, event, next_due, member_id, display_name, curse_name)
                VALUES (?,?,?,?,?,?)
                ON CONFLICT(guild_id, event) DO UPDATE SET
                    next_due=excluded.next_due, member_id=excluded.member_id,
                    display_name=excluded.display_name, curse_name=excluded.curse_name
            """, (guild_id, event, next_due, member_id, display_name, curse_name))
            if award is not None:
                recipient_id, persona, item, rarity, positive = award
                if (persona not in PERSONAS or event != f"{persona}-gift"
                        or rarity not in RARITIES or not item):
                    raise ValueError("Invalid collectible gift")
                con.execute("""
                    INSERT INTO gift_collection
                        (guild_id, event, occurrence, member_id, gift_id, persona, item, rarity, positive)
                    VALUES (?,?,?,?,?,?,?,?,?)
                """, (guild_id, event, next_due, recipient_id, secrets.token_hex(8), persona, item, rarity, int(positive)))
            return True

    def get(self, guild_id, *, now=None):
        """Read-only view of the current daily curse; expired selections are ignored."""
        if not self.path.exists():
            return None
        try:
            with closing(sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)) as con:
                return con.execute("""
                    SELECT member_id, display_name, curse_name FROM gift_schedule
                    WHERE guild_id=? AND event='daily-curse' AND next_due>?
                        AND member_id IS NOT NULL
                """, (guild_id, _timestamp(now))).fetchone()
        except (sqlite3.Error, OSError):
            logger.warning("Daily curse state unavailable; skipping daily effect.")
            return None

    def collection(self, guild_id, member_id, persona=None):
        """Read only this member's collectible gifts in this guild."""
        if not self.path.exists():
            return []
        with closing(sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)) as con:
            if not con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='gift_collection'"
            ).fetchone():
                return []
            return con.execute("""
                SELECT persona, item, rarity, positive, MIN(gift_id), COUNT(*) FROM gift_collection
                WHERE guild_id=? AND member_id=? AND (? IS NULL OR persona=?)
                GROUP BY persona, item, rarity, positive
                ORDER BY persona, item, rarity, positive
            """, (guild_id, member_id, persona, persona)).fetchall()

    def award_campaign(self, guild_id, member_id, event_id, item, rarity="rare"):
        """Grant a persistent campaign souvenir exactly once, including after a trade."""
        if not event_id or not item or rarity not in RARITIES:
            raise ValueError("Invalid campaign reward")
        key = hashlib.sha256(f"{member_id}:{event_id}".encode("utf-8")).hexdigest()
        event = f"campaign:{key}"
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            existing = con.execute("""
                SELECT persona, item, rarity, positive FROM gift_collection
                WHERE guild_id=? AND event=? AND occurrence=0
            """, (guild_id, event)).fetchone()
            if existing is not None:
                if existing != ("cyber", item, rarity, 1):
                    raise ValueError("Campaign reward event conflicts with its earlier award")
                return True
            con.execute("""
                INSERT INTO gift_collection
                    (guild_id, event, occurrence, member_id, gift_id, persona, item, rarity, positive)
                VALUES (?,?,0,?,?,?,?,?,1)
            """, (guild_id, event, member_id, secrets.token_hex(8), "cyber", item, rarity))
            return True

    def grant_owner(self, guild_id, member_id, grant_id, item, rarity="rare"):
        """Grant one owner-authored collectible per authorized Discord command."""
        if not grant_id or not item.strip() or len(item) > 65 or not item.isprintable() or rarity not in RARITIES:
            raise ValueError("Invalid owner gift")
        event = "owner-gift:" + hashlib.sha256(str(grant_id).encode("utf-8")).hexdigest()
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            return con.execute("""
                INSERT INTO gift_collection
                    (guild_id, event, occurrence, member_id, gift_id, persona, item, rarity, positive)
                VALUES (?,?,0,?,?,?,?,?,1)
                ON CONFLICT(guild_id, event, occurrence) DO NOTHING
            """, (guild_id, event, member_id, secrets.token_hex(8), "owner", item, rarity)).rowcount == 1

    def offer_trade(self, guild_id, maker, taker, offered, requested, now=None):
        """Create a private, expiring offer without transferring either item."""
        now = _timestamp(now)
        if maker == taker or offered == requested:
            return None
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("UPDATE gift_trade SET status='expired' WHERE status='pending' AND expires<=?", (now,))
            # Completed/expired offers are no longer actionable; keep one week of receipts.
            con.execute("DELETE FROM gift_trade WHERE status<>'pending' AND expires<=?", (now - 7 * DAY,))
            count = con.execute("""
                SELECT COUNT(*) FROM gift_trade WHERE guild_id=? AND maker_id=? AND status='pending'
            """, (guild_id, maker)).fetchone()[0]
            if count >= 3:
                return None
            rows = []
            for owner, code in ((maker, offered), (taker, requested)):
                row = con.execute("""
                    SELECT item, rarity FROM gift_collection WHERE guild_id=? AND member_id=? AND gift_id=?
                """, (guild_id, owner, code)).fetchone()
                if row is None:
                    return None
                rows.append(row)
            token = secrets.token_hex(6)
            con.execute("""
                INSERT INTO gift_trade VALUES (?,?,?,?,?,?,?,'pending')
            """, (token, guild_id, maker, taker, offered, requested, now + DAY))
            return token, rows[0], rows[1]

    def resolve_trade(self, guild_id, actor, token, action, now=None):
        """Only the actual participants can act. Accept transfers both items atomically."""
        now = _timestamp(now)
        if action not in {"accept", "decline", "cancel"}:
            return "unavailable"
        with closing(self._connect()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("""
                SELECT maker_id, taker_id, offered, requested, expires, status FROM gift_trade
                WHERE guild_id=? AND trade_id=?
            """, (guild_id, token)).fetchone()
            if row is None:
                return "unavailable"
            maker, taker, offered, requested, expires, status = row
            if actor != (maker if action == "cancel" else taker):
                return "unavailable"
            if status != "pending":
                return status
            if expires <= now:
                result = "expired"
            elif action != "accept":
                result = "declined" if action == "decline" else "cancelled"
            else:
                offered_owner = con.execute(
                    "SELECT member_id FROM gift_collection WHERE guild_id=? AND gift_id=?", (guild_id, offered)
                ).fetchone()
                requested_owner = con.execute(
                    "SELECT member_id FROM gift_collection WHERE guild_id=? AND gift_id=?", (guild_id, requested)
                ).fetchone()
                if offered_owner != (maker,) or requested_owner != (taker,):
                    result = "unavailable"
                else:
                    con.execute("UPDATE gift_collection SET member_id=? WHERE guild_id=? AND gift_id=?",
                                (taker, guild_id, offered))
                    con.execute("UPDATE gift_collection SET member_id=? WHERE guild_id=? AND gift_id=?",
                                (maker, guild_id, requested))
                    result = "accepted"
            con.execute("UPDATE gift_trade SET status=? WHERE trade_id=?", (result, token))
            return result


def choose_rarity():
    """Rarity is independent of the good/mischievous outcome."""
    draw = random.random()
    return "common" if draw < 0.70 else "rare" if draw < 0.95 else "legendary"


def gift_badge(gift):
    if gift.get("rarity") in RARITIES:
        return f" **[{gift['rarity'].title()} collectible]**"
    return ""


def eligible_members(guild):
    """Every human can receive a purely cosmetic gift or daily prank."""
    return [member for member in guild.members if not member.bot]


def _privileged_for_gift_effect(guild, role):
    """An ordinary default mention permission isn't staff-level trust."""
    if getattr(role, "id", None) == guild.id or role.name == "@everyone":
        return any(getattr(role.permissions, flag, False)
                   for flag in SENSITIVE_ROLE_FLAGS if flag != "mention_everyone")
    return privileged(role)


def eligible_role_effect_members(guild):
    """Keep real role grants/removals separate from cosmetic eligibility."""
    me = guild.me
    if me is None:
        return []
    return [
        m for m in eligible_members(guild)
        if m.id != guild.owner_id and m.top_role < me.top_role
        and not any(_privileged_for_gift_effect(guild, role) for role in m.roles)
    ]


async def run_gifts(bot, persona, deliver, *, schedule=None, select=None):
    """Poll all guilds; a durable claim prevents duplicates after any restart."""
    await bot.wait_until_ready()
    schedule = schedule or GiftSchedule()
    for guild in bot.guilds:
        try:
            channel = public_announcement_channel(guild)
            members = eligible_members(guild) if channel is not None else []
            if not members:
                continue
            recipient = random.choice(members)
            if select is None:
                if not schedule.claim(guild.id, f"{persona}-gift", noon=(persona == "curse")):
                    continue
                await deliver(guild, channel, recipient)
                continue
            gift = dict(select(guild, recipient))
            gift["rarity"] = choose_rarity()
            award = (recipient.id, persona, gift["name"], gift["rarity"], gift["positive"])
            if not schedule.claim(guild.id, f"{persona}-gift", noon=(persona == "curse"), award=award):
                continue
            await deliver(guild, channel, recipient, gift=gift)
        except (discord.HTTPException, sqlite3.Error, OSError):
            # One inaccessible server must not disable future gifts in others.
            logger.warning("%s scheduled gift could not be delivered to one server.", persona)


async def run_daily_curses(bot, choose_name, protected, *, schedule=None):
    await bot.wait_until_ready()
    schedule = schedule or GiftSchedule()
    now = _timestamp()
    if now < noon_bounds(now)[0]:
        return
    for guild in bot.guilds:
        try:
            if schedule.get(guild.id, now=now):
                continue
            channel = public_announcement_channel(guild)
            members = [
                m for m in eligible_members(guild) if not protected(m)
            ] if channel is not None else []
            if not members:
                continue
            chosen = random.choice(members)
            daily_name = choose_name(guild)
            if not schedule.claim(
                guild.id, "daily-curse", noon=True,
                daily_curse=(chosen.id, chosen.display_name, daily_name), now=now
            ):
                continue
            await channel.send(
                f"😼 Daily cosmetic curse: {chosen.display_name} — **{daily_name}** until noon UTC tomorrow. "
                "Only playful banter; no nickname or role change.",
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (discord.HTTPException, sqlite3.Error, OSError):
            logger.warning("Daily curse could not be delivered to one server.")


async def gift_preview(ctx, persona, gifts, *, curse_names=None, protected=None):
    """Administrator-only dry run. Never changes a nickname, role or schedule."""
    guild = ctx.guild
    channel = public_announcement_channel(guild)
    members = eligible_members(guild)
    gift = random.choice(gifts)
    effect = "favorable" if gift["positive"] else "mischievous"
    cadence = "noon UTC" if persona == "curse" else "once every 24 hours"
    destination = f"#{channel.name}" if channel is not None else "unavailable"
    lines = [
        f"**{persona.title()} gift dry run** — no gift sent or role changed.",
        f"Cadence: {cadence}; destination: {destination}; eligible members: {len(members)}.",
        f"Sample: {gift['name']} ({effect}).",
    ]
    if curse_names:
        eligible_curses = sum(not protected(member) for member in members)
        lines.append(f"Sample daily cosmetic curse: {random.choice(curse_names)} "
                     f"(eligible members: {eligible_curses}).")
    await ctx.send("\n".join(lines), allowed_mentions=discord.AllowedMentions.none())
