"""Opt-in resident DJ for audio supplied in the authorized local library."""
import asyncio
from dataclasses import dataclass, field
import logging

import discord
from discord.ext import commands

from src import dj_preferences as prefs, local_audio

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
    generation: object = None
    view: object = None
    message: object = None
    skipping: bool = False


class NowPlayingView(discord.ui.View):
    """Bound to an exact track generation and accepted only in the listening room."""
    def __init__(self, cog, guild_id, session, generation):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild_id = guild_id
        self.session = session
        self.generation = generation

    async def press(self, interaction, event):
        await interaction.response.defer(ephemeral=True, thinking=True)
        message = await self.cog.button_action(interaction, self.guild_id, self.session, self.generation, event)
        await interaction.followup.send(message, ephemeral=True)

    @discord.ui.button(label="Like", emoji="👍", style=discord.ButtonStyle.success)
    async def like(self, interaction, button):
        await self.press(interaction, "likes")

    @discord.ui.button(label="Dislike", emoji="👎", style=discord.ButtonStyle.secondary)
    async def dislike(self, interaction, button):
        await self.press(interaction, "dislikes")

    @discord.ui.button(label="Skip", style=discord.ButtonStyle.primary)
    async def skip(self, interaction, button):
        await self.press(interaction, "skips")

    @discord.ui.button(label="Stop", style=discord.ButtonStyle.danger)
    async def stop_dj(self, interaction, button):
        await self.press(interaction, "stop")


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

    async def end_session(self, guild_id, expected=None, locked=False):
        if not locked:
            async with local_audio.voice_lock(self.bot, guild_id, self.locks):
                await self.end_session(guild_id, expected, locked=True)
                return
        if expected is not None and self.sessions.get(guild_id) is not expected:
            return
        session = self.sessions.pop(guild_id, None)
        if session:
            if session.view:
                session.view.stop()
            if session.message:
                try:
                    await asyncio.wait_for(session.message.edit(view=None), timeout=3)
                except (discord.HTTPException, asyncio.TimeoutError):
                    pass
            try:
                await session.voice.disconnect()
            except (OSError, RuntimeError, discord.DiscordException):
                logger.warning("Could not fully disconnect the local DJ session")

    async def _show_track(self, guild_id, session, path, persona):
        if session.view:
            session.view.stop()
        session.view = NowPlayingView(self, guild_id, session, session.generation)
        content = f"🎧 {PERSONAS[persona]}: **{path.stem[:200]}**\nUse the buttons or `*dj like/dislike/skip/stop`."
        try:
            if session.message:
                try:
                    await session.message.edit(content=content, view=session.view,
                                               allowed_mentions=discord.AllowedMentions.none())
                    return
                except discord.NotFound:
                    session.message = None
            session.message = await session.channel.send(content, view=session.view,
                                                         allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            # Chat display failures do not break a valid local audio session.
            session.view.stop()
            session.view = None

    async def decoder_failed(self, guild_id, session, generation):
        async with local_audio.voice_lock(self.bot, guild_id, self.locks):
            if self.sessions.get(guild_id) is not session or session.generation is not generation:
                return
            await self.end_session(guild_id, session, locked=True)
            await session.channel.send("DJ stopped: the authorized local file could not be decoded.")

    async def advance(self, guild_id, session, generation=None):
        async with local_audio.voice_lock(self.bot, guild_id, self.locks):
            if self.sessions.get(guild_id) is not session or (generation is not None and session.generation is not generation):
                return
            voice = session.voice
            if not voice.is_connected():
                await self.end_session(guild_id, session, locked=True)
                return
            if not any(not member.bot for member in voice.channel.members):
                await self.end_session(guild_id, session, locked=True)
                await session.channel.send("DJ stopped because the voice channel is empty.")
                return
            if voice.is_playing() or voice.is_paused():
                return
            source = None
            try:
                paths = await asyncio.to_thread(prefs.tracks)
                path = await asyncio.to_thread(prefs.recommend, paths, prefs.preferences(guild_id))
                if path is None:
                    await self.end_session(guild_id, session, locked=True)
                    await session.channel.send("DJ library is empty. Add authorized local audio to localtracks/dj.")
                    return
                ticket = prefs.track_ticket(path)
                source = local_audio.create_source(ticket)
                session.current = ticket.key
                session.voted.clear()
                session.skipping = False
                session.generation = object()
                current_generation = session.generation

                def after(error):
                    if error:
                        logger.warning("DJ local decoder failed; stopping the session")
                        asyncio.run_coroutine_threadsafe(self.decoder_failed(guild_id, session, current_generation), self.bot.loop)
                    else:
                        asyncio.run_coroutine_threadsafe(self.advance(guild_id, session, current_generation), self.bot.loop)

                voice.play(source, after=after)
            except (OSError, ValueError, RuntimeError, discord.DiscordException):
                if source is not None:
                    source.cleanup()
                logger.warning("DJ could not play an authorized local track")
                await self.end_session(guild_id, session, locked=True)
                await session.channel.send("DJ stopped: a local file or voice dependency is unavailable or unsupported.")
                return
            try:
                prefs.record(guild_id, session.current, "plays")
            except (OSError, ValueError):
                logger.warning("DJ listening preferences could not be saved")
            persona = session.personas[session.index % len(session.personas)]
            session.index += 1
            await self._show_track(guild_id, session, path, persona)

    @commands.group(name="dj", invoke_without_command=True)
    @commands.guild_only()
    async def dj(self, ctx):
        await ctx.send(
            "DJ commands: start [grimm|bloom|curse|rotate], stop, like, dislike, skip, history. "
            "The DJ plays only audio added to localtracks/dj by your server operator. "
            "The now-playing buttons use the same voice-channel and Manage Server checks."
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
        if not await asyncio.to_thread(prefs.tracks):
            await ctx.send("Add authorized audio files to localtracks/dj first.")
            return
        if not local_audio.shutil.which("ffmpeg"):
            await ctx.send("Local voice playback needs FFmpeg. Text features still work.")
            return
        guild_id = ctx.guild.id
        async with local_audio.voice_lock(self.bot, guild_id, self.locks):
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
            connected_here = voice is None
            try:
                voice = voice or await voice_state.channel.connect()
            except (discord.DiscordException, OSError, RuntimeError, asyncio.TimeoutError):
                await ctx.send("Could not connect to encrypted Discord voice. Check permissions and voice dependencies.")
                return
            if not ctx.author.voice or ctx.author.voice.channel != voice.channel:
                if connected_here:
                    try:
                        await voice.disconnect()
                    except (OSError, RuntimeError, discord.DiscordException):
                        logger.warning("Could not release an idle local DJ connection")
                await ctx.send("Join the active DJ voice channel first.")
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
        guild_id = ctx.guild.id
        async with local_audio.voice_lock(self.bot, guild_id, self.locks):
            if not self.active(guild_id):
                await ctx.send("DJ is not active.")
                return
            if not self.listening_session(ctx):
                await ctx.send("Join the active DJ voice channel first.")
                return
            await self.end_session(guild_id, locked=True)
            await ctx.send("DJ stopped. Listening preferences are saved.")

    def listening_session(self, ctx):
        session = self.sessions.get(ctx.guild.id)
        if session and ctx.author.voice and ctx.author.voice.channel == session.voice.channel:
            return session
        return None

    def vote_for(self, guild_id, session, member_id, event):
        if member_id in session.voted:
            return "You've already voted on this track."
        try:
            if not prefs.record(guild_id, session.current, event):
                return "Preference history limit reached; no new track preference was saved."
        except (OSError, ValueError):
            return "Could not save your DJ preference. Try again."
        session.voted.add(member_id)
        return "Preference saved for this server's DJ."

    async def vote(self, ctx, event):
        async with local_audio.voice_lock(self.bot, ctx.guild.id, self.locks):
            session = self.listening_session(ctx)
            if not session or not session.current or getattr(session, "skipping", False):
                await ctx.send("Join the active DJ voice channel first.")
                return
            await ctx.send(self.vote_for(ctx.guild.id, session, ctx.author.id, event))

    def skip_track(self, guild_id, session):
        if session.skipping or not (session.voice.is_playing() or session.voice.is_paused()):
            return "This track is already ending."
        session.skipping = True
        saved = False
        try:
            saved = prefs.record(guild_id, session.current, "skips")
        except (OSError, ValueError):
            logger.warning("DJ skip preference could not be saved")
        session.voice.stop()
        return "Skipped; the DJ will remember that." if saved else "Skipped; preference was not saved."

    async def button_action(self, interaction, guild_id, expected, generation, event):
        async with local_audio.voice_lock(self.bot, guild_id, self.locks):
            session = self.sessions.get(guild_id)
            user = interaction.user
            if (interaction.guild_id != guild_id or session is not expected or session.generation is not generation
                    or session.skipping or not session.current
                    or not session.voice.is_connected()
                    or not (session.voice.is_playing() or session.voice.is_paused())):
                return "These track controls have expired."
            if getattr(user, "bot", False) or not getattr(user, "voice", None) or user.voice.channel != session.voice.channel:
                return "Join the active DJ voice channel first."
            if event in {"likes", "dislikes"}:
                return self.vote_for(guild_id, session, user.id, event)
            if not getattr(getattr(user, "guild_permissions", None), "manage_guild", False):
                return "Only members with Manage Server can skip or stop the resident DJ."
            if event == "skips":
                return self.skip_track(guild_id, session)
            if event == "stop":
                await self.end_session(guild_id, session, locked=True)
                return "DJ stopped. Listening preferences are saved."
            return "Unknown DJ control."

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
        async with local_audio.voice_lock(self.bot, ctx.guild.id, self.locks):
            session = self.listening_session(ctx)
            if not session or not session.current:
                await ctx.send("Join the active DJ voice channel first.")
                return
            await ctx.send(self.skip_track(ctx.guild.id, session))

    @dj.command(name="history")
    @commands.guild_only()
    async def history(self, ctx):
        data = prefs.preferences(ctx.guild.id)
        recent = data["recent"]
        message = "\n".join(recent) if recent else "No local DJ history yet."
        await ctx.send(message[:1900], allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(DJCog(bot))
