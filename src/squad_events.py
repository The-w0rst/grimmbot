"""Bounded, short-lived inter-bot scenes and shared passive chatter pacing.

No model loops, stored messages or user identifiers. A scene is claimed before
sending, never retried after uncertain delivery, and advances only after the
previous turn is confirmed sent. Explicit commands remain responsive.
"""
import asyncio
import logging
from pathlib import Path
import random
import sqlite3
import time
from contextlib import closing

import discord
from src import personality
from src.custom_emoji import character_line

DB_PATH = Path(__file__).resolve().parents[1] / "config" / "squad_events.sqlite3"
SCENE_COOLDOWN = 60
SCENE_DURATION = 30
PASSIVE_COOLDOWN = 120
logger = logging.getLogger(__name__)

# Curated conversations have coherent call-and-response rather than three
# unrelated quips. All are work-safe and need no AI, media or external data.
SCENES = (
    (
        "Someone moved the crypt's ceremonial skull. I have questions.",
        "I decorated it for our little festival! Look, it has a flower crown.",
        "I sold tickets. The skull is famous now. You're welcome.",
    ),
    (
        "Tonight's mission: recover the missing lantern. Keep it quiet.",
        "I've packed a snack and a spare lantern, just in case!",
        "The missing lantern was behind your backpack. That's five credits for my detective work.",
    ),
    (
        "Family council is now in session. Who ate my last cookie?",
        "I brought more cookies! We can all have one!",
        "There is no evidence that a cat was involved. Especially not the crumbs on my whiskers.",
    ),
    (
        "A giant cardboard dragon has invaded the marketplace.",
        "That's my parade float! It has a glitter cannon!",
        "I defeated it by asking nicely for sushi. Ancient cat technique.",
    ),
    (
        "Bloom insists we're having karaoke. I'll be supervising.",
        "First challenge: invent the silliest original song title possible!",
        "Mine is 'The Tuna That Got Away.' I demand a standing ovation.",
    ),
    (
        "The tiny vault is secure. No unauthorized visitors.",
        "I left a welcome basket for the vault's very hard-working guardian.",
        "The guardian appreciates the basket. Pay no attention to the suspicious paw prints.",
    ),
)


def db():
    DB_PATH.parent.mkdir(exist_ok=True, parents=True)
    con = sqlite3.connect(DB_PATH, timeout=5)
    con.execute("""
        CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY, guild_id INTEGER, channel_id INTEGER,
            persona TEXT, line TEXT, due REAL, expires REAL, claimed INTEGER DEFAULT 0,
            created REAL
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS passive_cooldown (
            guild_id INTEGER PRIMARY KEY, available_at REAL NOT NULL
        )
    """)
    return con


def publish(guild_id, channel_id, now=None):
    """One explicitly requested scene per guild per minute, exactly 3 scripted turns."""
    now = time.time() if now is None else now
    with closing(db()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        con.execute("DELETE FROM events WHERE created<?", (now - SCENE_COOLDOWN,))
        if con.execute("SELECT 1 FROM events WHERE guild_id=? AND created>?",
                       (guild_id, now - SCENE_COOLDOWN)).fetchone():
            return False
        for index, (name, line) in enumerate(zip(personality.NAMES, random.choice(SCENES))):
            con.execute(
                """INSERT INTO events(guild_id, channel_id, persona, line, due, expires, created)
                VALUES(?,?,?,?,?,?,?)""",
                (guild_id, channel_id, name, line, now + index * 2, now + SCENE_DURATION, now),
            )
        return True


# Existing schema uses claimed=0 (pending) and 1 (claimed, result uncertain).
# Value 2 marks confirmed successful delivery, 3 marks a terminal failure.
# An old or interrupted claim remains uncertain and blocks later turns safely.
_NEXT = """
    SELECT e.guild_id,e.channel_id,e.line,e.id,e.created FROM events AS e
    WHERE e.persona=? AND e.claimed=0 AND e.due<=? AND e.expires>?
    AND NOT EXISTS (
        SELECT 1 FROM events AS prior
        WHERE prior.guild_id=e.guild_id AND prior.created=e.created
        AND prior.id<e.id AND prior.claimed!=2
    )
    ORDER BY e.due LIMIT 1
"""


def claim(name, now=None):
    now = time.time() if now is None else now
    with closing(db()) as con, con:
        old = now - SCENE_COOLDOWN
        if con.execute("SELECT 1 FROM events WHERE created<?", (old,)).fetchone():
            con.execute("DELETE FROM events WHERE created<?", (old,))
            con.commit()
        # Idle polls do not write; take a lock only if a turn is ready.
        if not con.execute(_NEXT, (name, now, now)).fetchone():
            return None
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(_NEXT, (name, now, now)).fetchone()
        if row:
            con.execute("UPDATE events SET claimed=1 WHERE id=?", (row[3],))
        return row


def finish(event_id, guild_id, created, delivered, now=None):
    """Complete the claim once and delay the following turn after real delivery."""
    now = time.time() if now is None else now
    with closing(db()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            "SELECT guild_id,created FROM events WHERE id=? AND guild_id=? AND created=? AND claimed=1",
            (event_id, guild_id, created),
        ).fetchone()
        if row is None:
            return False
        con.execute("UPDATE events SET claimed=? WHERE id=?", (2 if delivered else 3, event_id))
        if delivered:
            con.execute("""
                UPDATE events SET due=MAX(due,?)
                WHERE guild_id=? AND created=? AND id>? AND claimed=0
            """, (now + 2, *row, event_id))
        return True


def claim_ambient(guild_id, now=None):
    """One passive chatter response across all bots per guild per two minutes."""
    now = time.time() if now is None else now

    def available(con):
        # Keep the channel quiet while a requested squad scene is active.
        return not (con.execute(
            "SELECT 1 FROM passive_cooldown WHERE guild_id=? AND available_at>?",
            (guild_id, now),
        ).fetchone() or con.execute(
            "SELECT 1 FROM events WHERE guild_id=? AND expires>?",
            (guild_id, now),
        ).fetchone())

    with closing(db()) as con, con:
        if not available(con):
            return False
        con.execute("BEGIN IMMEDIATE")
        if not available(con):
            return False
        con.execute("DELETE FROM passive_cooldown WHERE available_at<=?", (now,))
        con.execute("INSERT INTO passive_cooldown(guild_id,available_at) VALUES(?,?)",
                    (guild_id, now + PASSIVE_COOLDOWN))
        return True


def scene_channel(channel):
    """Only the verified, member-safe Bot Playground permits squad scenes."""
    from cogs.local_events_cog import event_channel
    guild = getattr(channel, "guild", None)
    if guild is None:
        return False
    designated = event_channel(guild)
    return designated is not None and designated.id == channel.id


async def listen(bot, name):
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            row = await asyncio.to_thread(claim, name) if bot.is_ready() else None
            if row:
                guild_id, channel_id, line, event_id, created = row
                channel = bot.get_channel(channel_id)
                if (channel and getattr(getattr(channel, "guild", None), "id", None) == guild_id
                        and scene_channel(channel)):
                    try:
                        await channel.send(character_line(channel.guild, name, line),
                                           allowed_mentions=discord.AllowedMentions.none())
                    except discord.HTTPException:
                        await asyncio.to_thread(finish, event_id, guild_id, created, False)
                    else:
                        await asyncio.to_thread(finish, event_id, guild_id, created, True)
                else:
                    await asyncio.to_thread(finish, event_id, guild_id, created, False)
        except (sqlite3.Error, OSError, discord.HTTPException):
            logger.warning("Squad scene could not be delivered.")
        await asyncio.sleep(2)


def start_listener(bot, name):
    # Only started by the actual standalone persona process, never on import.
    bot.loop.create_task(listen(bot, name))
