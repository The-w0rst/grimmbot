"""Opt-in, chapter-scoped fictional private hints; no AI or stored message text."""
import asyncio
from contextlib import closing
import os
from pathlib import Path
import sqlite3

import discord

from src.campaign_progression import ROUTES

# These are authored story details, not data discovered about a player. They
# never alter dice, combat, rewards or the saved campaign.
_CHAPTER_HINTS = (
    ("Grimm", "The blackout hit the clinic sign before the advertisements. Somebody chose whose lights survived."
     " Watch the power junctions, not the billboards."),
    ("Bloom", "The courier stitched a little paper star into their sleeve. I think it was a promise to get home,"
     " not a corporate badge. Listen before assuming they work for the relay."),
    ("Grimm", "A rehearsal cue is scratched into the stage door: 'Nobody leaves alone.'"
     " That sounds more like a rescue plan than a performance."),
    ("Curse", "The smell under the docks is old relay coolant, not tuna. Someone has been making the harbor"
     " smell like a fish market to disguise their work. Disgusting. Investigate carefully."),
    ("Bloom", "The old metro mural has handprints from every district. This city's network was built for people."
     " I hope whatever agreement we make remembers that."),
)

_BRANCH_HINTS = (
    {
        "community": ("Bloom", "Someone marked the clinic switch with a tiny heart. I think a local volunteer"
                      " wanted rescuers to find it even in the dark."),
        "broker": ("Curse", "The fixer's contract has two different corporate seals. That doesn't prove a betrayal,"
                   " but I wouldn't offer them my last sushi roll on credit."),
    },
    {
        "witness": ("Grimm", "The courier keeps checking the reflections behind them. Protect their exit before"
                    " interrogating them. Being terrified isn't evidence of guilt."),
        "splice": ("Curse", "I found a relay service diagram tucked into a vending machine sleeve. Corporations"
                   " hide their embarrassing maintenance habits in the strangest places."),
    },
    {
        "liberate": ("Bloom", "A chorus marker says 'full company.' The performers are leaving coded reminders"
                     " to keep each other together. Don't treat anyone as expendable."),
        "deal": ("Grimm", "The backstage negotiator is terrified of being left alone with the equipment. Ask"
                 " what they fear before trusting the price they quote."),
    },
    {
        "rescue": ("Bloom", "The dockworkers tied matching knots in their sleeves so they could recognize each"
                   " other in the blackout. They're already trying to organize their own rescue."),
        "hunt": ("Curse", "The transport route is painted over, but the old tuna-truck stop is still visible."
                 " A rival in a hurry tends to reuse familiar routes."),
    },
    {
        "commons": ("Grimm", "The network's old maintenance plaque names people from all five districts."
                    " Shared responsibility matters more than a shiny new badge."),
        "accord": ("Bloom", "There's a vacant nameplate on the meeting table. Someone expected a seat for"
                   " people who couldn't speak for themselves. Don't forget them in the negotiations."),
    },
)


def whisper_hint(state, user):
    """Only an active living participant with real story context can receive a hint."""
    if not state or not state.get("campaign_id"):
        return None
    chapter = state["chapter"]
    if not 0 <= chapter < len(_CHAPTER_HINTS):
        return None
    player = state.get("players", {}).get(str(user), {})
    if not player.get("active") or player.get("paused") or player.get("hp", 0) <= 0:
        return None
    if state.get("encounter"):
        return None  # No extra interruptions in combat.
    route = state.get("routes", {}).get(str(chapter))
    if route not in ROUTES[chapter] and not (state.get("scene") or state.get("progress")):
        return None  # Explore or choose a branch first.
    speaker, clue = _BRANCH_HINTS[chapter].get(route, _CHAPTER_HINTS[chapter])
    return (
        f"**Neon Goon City — Chapter {chapter + 1} private story whisper**\n"
        f"**{speaker}** (relayed by Curse): {clue}\n"
        "Story flavor only; no bonus, reward, or state change. Share with your party only if you choose."
    )


class WhisperStore:
    """Persist consent and a high-water chapter attempt; no hints or user content stored."""

    def __init__(self, path):
        self.path = Path(path)

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=10)
        try:
            conn.execute("""CREATE TABLE IF NOT EXISTS whisper_preferences (
                guild TEXT NOT NULL, channel TEXT NOT NULL, campaign TEXT NOT NULL,
                member TEXT NOT NULL, enabled INTEGER NOT NULL, last_chapter INTEGER NOT NULL DEFAULT -1,
                PRIMARY KEY(guild, channel, campaign, member))""")
            conn.commit()
            if os.name != "nt":
                self.path.chmod(0o600)
            return conn
        except BaseException:
            conn.close()
            raise

    def enabled(self, key):
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT enabled FROM whisper_preferences WHERE guild=? AND channel=? AND campaign=? AND member=?",
                key).fetchone()
            return bool(row and row[0])

    def can_attempt(self, key, chapter):
        with closing(self._connect()) as conn:
            row = conn.execute("""SELECT 1 FROM whisper_preferences
                WHERE guild=? AND channel=? AND campaign=? AND member=? AND enabled=1 AND last_chapter<?""",
                               (*key, chapter)).fetchone()
            return row is not None

    def set_enabled(self, key, enabled):
        with closing(self._connect()) as conn, conn:
            conn.execute("""INSERT INTO whisper_preferences(guild,channel,campaign,member,enabled)
                VALUES(?,?,?,?,?) ON CONFLICT(guild,channel,campaign,member)
                DO UPDATE SET enabled=excluded.enabled""", (*key, int(enabled)))

    def claim(self, key, chapter):
        """At-most-once attempt, committed before any Discord API call."""
        with closing(self._connect()) as conn, conn:
            changed = conn.execute("""UPDATE whisper_preferences SET last_chapter=?
                WHERE guild=? AND channel=? AND campaign=? AND member=? AND enabled=1 AND last_chapter<?""",
                                   (chapter, *key, chapter)).rowcount
            return changed == 1

    def forget_guild(self, guild_id):
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM whisper_preferences WHERE guild=?", (str(guild_id),))

    def forget_member(self, guild_id, member_id):
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM whisper_preferences WHERE guild=? AND member=?", (str(guild_id), str(member_id)))


def whisper_key(ctx, state):
    """Derive identity only from the guild-bound command author, never user-supplied IDs."""
    guild = getattr(ctx, "guild", None)
    channel = getattr(ctx, "channel", None)
    author = getattr(ctx, "author", None)
    if (guild is None or channel is None or author is None or getattr(author, "bot", True)
            or getattr(getattr(author, "guild", None), "id", None) != guild.id
            or getattr(getattr(channel, "guild", None), "id", None) != guild.id
            or not state or not state.get("campaign_id")):
        return None
    return (str(guild.id), str(channel.id), state["campaign_id"], str(author.id))


async def deliver_whisper(ctx, campaign_store, whispers, state):
    """Try one private delivery for the invoking member, never public fallback."""
    key = whisper_key(ctx, state)
    if not key or not whisper_hint(state, ctx.author.id):
        return
    try:
        if not await asyncio.to_thread(whispers.can_attempt, key, state["chapter"]):
            return
        # Verify the guild Member anew, not a globally cached Discord User.
        member = await asyncio.wait_for(ctx.guild.fetch_member(ctx.author.id), timeout=10)
        if (member.id != ctx.author.id or member.bot or member.guild.id != ctx.guild.id
                or not ctx.channel.permissions_for(member).view_channel):
            return
        # Check committed campaign and chapter again after the network await.
        current = await asyncio.to_thread(campaign_store.load, ctx.guild.id, ctx.channel.id)
        if (whisper_key(ctx, current) != key or current["chapter"] != state["chapter"]):
            return
        message = whisper_hint(current, member.id)
        if not message or not await asyncio.to_thread(whispers.claim, key, current["chapter"]):
            return
        # If a user opted out while the request was being prepared, suppress it.
        if not await asyncio.to_thread(whispers.enabled, key):
            return
        # The proven guild/channel location disambiguates concurrent campaigns.
        await asyncio.wait_for(member.send(
            message + f"\nCampaign: <#{ctx.channel.id}>.",
            allowed_mentions=discord.AllowedMentions.none()), timeout=15)
    except (discord.HTTPException, asyncio.TimeoutError, OSError, sqlite3.Error):
        # Closed DMs, ambiguous request delivery or storage failures never
        # reveal the hint publicly and never interrupt a saved game action.
        return
