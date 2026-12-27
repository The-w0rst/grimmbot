"""Durable, per-guild claims for scheduled character gifts and daily curses.

Claim before any Discord side effect. A crash after a claim might miss that
occurrence; retrying an uncertain delivery could grant a second gift instead.
The next occurrence remains scheduled. Dry runs never claim or write anything.
"""

from contextlib import closing
import datetime as dt
import logging
from pathlib import Path
import random
import sqlite3

import discord

from src.role_safety import SENSITIVE_ROLE_FLAGS, privileged
from src.server_layout import public_announcement_channel


DB_PATH = Path(__file__).resolve().parents[1] / "config" / "gift_schedule.sqlite3"
DAY = 24 * 60 * 60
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
        return con

    def claim(self, guild_id, event, *, noon=False, daily_curse=None, now=None):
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


async def run_gifts(bot, persona, deliver, *, schedule=None):
    """Poll all guilds; a durable claim prevents duplicates after any restart."""
    await bot.wait_until_ready()
    schedule = schedule or GiftSchedule()
    for guild in bot.guilds:
        try:
            channel = public_announcement_channel(guild)
            members = eligible_members(guild) if channel is not None else []
            if not members:
                continue
            if not schedule.claim(guild.id, f"{persona}-gift", noon=(persona == "curse")):
                continue
            await deliver(guild, channel, random.choice(members))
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
