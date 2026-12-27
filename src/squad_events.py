"""Bounded, short-lived scripted inter-bot events; no model-to-model loops."""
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
logger = logging.getLogger(__name__)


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
    return con


def publish(guild_id, channel_id, now=None):
    """One explicitly requested scene per guild per minute, exactly 3 scripted turns."""
    now = time.time() if now is None else now
    with closing(db()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        con.execute("DELETE FROM events WHERE created<?", (now - 60,))
        if con.execute("SELECT 1 FROM events WHERE guild_id=? AND created>?", (guild_id, now - 60)).fetchone():
            return False
        for index, name in enumerate(personality.NAMES):
            lines = personality.get(name)["banter"]
            line = random.choice(lines) if lines else f"{name.title()} has arrived."
            con.execute(
                "INSERT INTO events(guild_id, channel_id, persona, line, due, expires, created) VALUES(?,?,?,?,?,?,?)",
                (guild_id, channel_id, name, line, now + index * 2, now + 30, now),
            )
        return True


def claim(name, now=None):
    now = time.time() if now is None else now
    with closing(db()) as con, con:
        # Prune stale event rows only if they actually exist.
        if con.execute("SELECT 1 FROM events WHERE created<?", (now - 60,)).fetchone():
            con.execute("DELETE FROM events WHERE created<?", (now - 60,))
            con.commit()
        # Read before starting a write transaction: idle polling does not write.
        if not con.execute(
            "SELECT 1 FROM events WHERE persona=? AND claimed=0 AND due<=? AND expires>?", (name, now, now)
        ).fetchone():
            return None
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            "SELECT id,guild_id,channel_id,line FROM events WHERE persona=? AND claimed=0 AND due<=? AND expires>? ORDER BY due LIMIT 1",
            (name, now, now),
        ).fetchone()
        if row:
            con.execute("UPDATE events SET claimed=1 WHERE id=?", (row[0],))
        return row[1:] if row else None


async def listen(bot, name):
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            row = await asyncio.to_thread(claim, name)
            if row:
                guild_id, channel_id, line = row
                channel = bot.get_channel(channel_id)
                if channel and getattr(getattr(channel, "guild", None), "id", None) == guild_id:
                    member = channel.guild.me
                    if member and channel.permissions_for(member).send_messages:
                        await channel.send(character_line(channel.guild, name, line), allowed_mentions=discord.AllowedMentions.none())
        except (sqlite3.Error, OSError, discord.HTTPException):
            logger.warning("Squad scene could not be delivered.")
        await asyncio.sleep(2)


def start_listener(bot, name):
    # Only started by the actual standalone persona process, never on import.
    bot.loop.create_task(listen(bot, name))
