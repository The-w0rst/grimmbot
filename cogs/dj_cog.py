"""Opt-in resident DJ for audio supplied in the authorized local library."""
import asyncio
from dataclasses import dataclass, field
import logging

import discord
from discord.ext import commands

from src import dj_preferences as prefs

COG_VERSION = "1.0"
logger = logging.getLogger(__name__)

PERSONAS = {
    "grimm": "Grimm's pick",
    "bloom": "Bloom's pick",
    "curse": "Curse's pick",
}


@dataclass
class Session:
    voice: discord.VoiceClient
    channel: discord.TextChannel
    personas: tuple = ("grimm", "bloom", "curse")
    current: str | None = None
    voted: set = field(default_factory=set)
    index: int = 0


class DJCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.sessions = {}
        self.locks = {}

    async def cog_unload(self):
        for guild_id in list(self.sessions):
            await self.end_session(guild_id)

    def active(self, guild_id):
        return guild_id in self.sessions

    async def end_session(self, guild_id, expected=None):
        if expected is not None and self.sessions.get(guild_id) is not expected:
            return
        session = self.sessions.pop(guild_id, None)
        if session:
            await session.voice.disconnect()

    async def advance(self, guild_id, session):
        lock = self.locks.setdefault(guild_id, asyncio.Lock())
        async with lock:
            if self.sessions.get(guild_id) is not session:
                return
            voice = session.voice
            if not voice.is_connected():
                self.sessions.pop(guild_id, None)
                return
            if not any(not member.bot for member in voice.channel.members):
                await self.end_session(guild_id)
                await session.channel.send("DJ stopped because the voice channel is empty.")
                return
            if voice.is_playing() or voice.is_paused():
                return
            try:
                path = prefs.recommend(prefs.tracks(), prefs.preferences(guild_id))
                if path is None:
                    await self.end_session(guild_id)
                    await session.channel.send("DJ library is empty. Add authorized local audio to localtracks/dj.")
                    return
                source = await discord.FFmpegOpusAudio.from_probe(str(path))
                session.current = prefs.track_key(path)
                session.voted.clear()

                def after(error):
                    if error:
                        logger.error("DJ playback stopped: %s", error)
                        asyncio.run_coroutine_threadsafe(self.end_session(guild_id, session), self.bot.loop)
                    else:
                        asyncio.run_coroutine_threadsafe(self.advance(guild_id, session), self.bot.loop)

                voice.play(source, after=after)
                prefs.record(guild_id, session.current, "plays")
                persona = session.personas[session.index % len(session.personas)]
                session.index += 1
                await session.channel.send(
                    f"🎧 {PERSONAS[persona]}: **{path.stem}**",
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except (OSError, ValueError, RuntimeError, discord.DiscordException) as exc:
                logger.exception("DJ could not play a local track")
                await self.end_session(guild_id)
                await session.channel.send(f"DJ stopped: {exc}")

    @commands.group(name="dj", invoke_without_command=True)
    @commands.guild_only()
    async def dj(self, ctx):
        await ctx.send(
            "DJ commands: start [grimm|bloom|curse|rotate], stop, like, dislike, skip, history. "
            "The DJ plays only audio added to localtracks/dj by your server operator."
        )

    @dj.command(name="start")
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def start(self, ctx, persona: str = "rotate"):
        if persona != "rotate" and persona not in PERSONAS:
            await ctx.send("Choose grimm, bloom, curse or rotate.")
            return
        voice_state = ctx.author.voice
        if not voice_state or not voice_state.channel:
            await ctx.send("Join a voice channel first.")
            return
        if not prefs.tracks():
            await ctx.send("Add authorized audio files to localtracks/dj first.")
            return
        guild_id = ctx.guild.id
        lock = self.locks.setdefault(guild_id, asyncio.Lock())
        async with lock:
            if self.active(guild_id):
                await ctx.send("DJ is already active in this server.")
                return
            voice = ctx.voice_client
            music = self.bot.get_cog("MusicCog")
            if music and music.queues.get(guild_id):
                await ctx.send("Clear the existing music queue before starting DJ.")
                return
            if voice and (voice.is_playing() or voice.is_paused() or voice.channel != voice_state.channel):
                await ctx.send("The bot is busy in a voice session. Stop that session first.")
                return
            try:
                voice = voice or await voice_state.channel.connect()
            except discord.DiscordException as exc:
                await ctx.send(f"Could not connect to voice: {exc}")
                return
            session = Session(
                voice, ctx.channel, tuple(PERSONAS) if persona == "rotate" else (persona,)
            )
            self.sessions[guild_id] = session
        await self.advance(guild_id, session)

    @dj.command(name="stop")
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def stop(self, ctx):
        if not self.active(ctx.guild.id):
            await ctx.send("DJ is not active.")
            return
        await self.end_session(ctx.guild.id)
        await ctx.send("DJ stopped. Listening preferences are saved.")

    def listening_session(self, ctx):
        session = self.sessions.get(ctx.guild.id)
        if session and ctx.author.voice and ctx.author.voice.channel == session.voice.channel:
            return session
        return None

    async def vote(self, ctx, event):
        session = self.listening_session(ctx)
        if not session or not session.current:
            await ctx.send("Join the active DJ voice channel first.")
            return
        if ctx.author.id in session.voted:
            await ctx.send("You've already voted on this track.")
            return
        session.voted.add(ctx.author.id)
        prefs.record(ctx.guild.id, session.current, event)
        await ctx.send("Preference saved for this server's DJ.")

    @dj.command(name="like")
    @commands.guild_only()
    async def like(self, ctx):
        await self.vote(ctx, "likes")

    @dj.command(name="dislike")
    @commands.guild_only()
    async def dislike(self, ctx):
        await self.vote(ctx, "dislikes")

    @dj.command(name="skip")
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def skip(self, ctx):
        session = self.listening_session(ctx)
        if not session or not session.current:
            await ctx.send("Join the active DJ voice channel first.")
            return
        prefs.record(ctx.guild.id, session.current, "skips")
        session.voice.stop()
        await ctx.send("Skipped; the DJ will remember that.")

    @dj.command(name="history")
    @commands.guild_only()
    async def history(self, ctx):
        data = prefs.preferences(ctx.guild.id)
        recent = data["recent"]
        message = "\n".join(recent) if recent else "No local DJ history yet."
        await ctx.send(message[:1900], allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(DJCog(bot))
