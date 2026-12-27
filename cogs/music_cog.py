import discord
from discord.ext import commands
import asyncio
import os
import logging
import requests
from typing import Dict, List
from urllib.parse import quote, urlparse
from src import dj_preferences

COG_VERSION = "1.6"
logger = logging.getLogger(__name__)


class MusicCog(commands.Cog):
    """Basic music playback commands with queue support. Version 1.4."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.queues: Dict[int, List[dict]] = {}

    async def ensure_voice(self, ctx):
        if ctx.author.voice is None or ctx.author.voice.channel is None:
            await ctx.send("Connect to a voice channel first.")
            return None
        dj = self.bot.get_cog("DJCog")
        if dj and dj.active(ctx.guild.id):
            await ctx.send("Stop the resident DJ before starting a manual queue.")
            return None
        voice = ctx.voice_client
        if voice is None:
            return await ctx.author.voice.channel.connect()
        if voice.channel != ctx.author.voice.channel:
            await ctx.send("Join the bot's current voice channel first.")
            return None
        return voice

    async def play_next(self, ctx):
        guild_id = ctx.guild.id
        voice = ctx.voice_client
        queue = self.queues.get(guild_id)
        if not voice:
            return
        if not queue:
            if voice and voice.is_connected():
                await ctx.send("Queue ended.")
            return
        next_track = queue.pop(0)
        source = await discord.FFmpegOpusAudio.from_probe(next_track["url"])
        voice.play(
            source,
            after=lambda _: asyncio.run_coroutine_threadsafe(self.play_next(ctx), self.bot.loop),
        )
        try:
            dj_preferences.record_title(guild_id, next_track.get("title") or "unknown")
        except (OSError, ValueError):
            logger.exception("Unable to save manual music history")
        await ctx.send(f"Now playing: {next_track.get('title', 'unknown')}")

    @commands.command()
    @commands.guild_only()
    @commands.cooldown(3, 60, commands.BucketType.user)
    async def play(self, ctx, *, query: str):
        """Queue an authorized local audio file by title or library-relative path."""
        path = dj_preferences.resolve_track(query)
        if path is None:
            await ctx.send("Choose an exact title from the authorized localtracks/dj library. External URLs are disabled.")
            return
        voice = await self.ensure_voice(ctx)
        if not voice:
            return
        guild_id = ctx.guild.id
        queue = self.queues.setdefault(guild_id, [])
        if len(queue) >= 40:
            await ctx.send("The queue is full. Wait for some tracks to finish.")
            return
        queue.append({"url": str(path), "title": path.stem})
        await ctx.send(f"Queued: {path.stem}")
        if not voice.is_playing() and not voice.is_paused():
            await self.play_next(ctx)

    @commands.command()
    @commands.cooldown(5, 60, commands.BucketType.user)
    async def spotify(self, ctx, *, query: str = ""):
        """Find a Spotify track or playlist; no downloads or voice relay."""
        query = query.strip()
        if not query:
            await ctx.send("Try `*spotify <song or artist>`, `*spotify playlist <mood>`, "
                           "`*spotify recommend <mood>`, or `*listenalong`.")
            return
        parsed = urlparse(query)
        if parsed.scheme in {"https", "http"} and parsed.netloc == "open.spotify.com":
            await ctx.send(f"Open in your Spotify client: <{query}>",
                           allowed_mentions=discord.AllowedMentions.none())
            return
        if parsed.scheme in {"http", "https"} or len(query) > 150:
            await ctx.send("Use a Spotify link or a search query of up to 150 characters.")
            return
        mode, _, name = query.partition(" ")
        if mode.lower() in {"playlist", "recommend"}:
            name = name.strip()
            if not name:
                await ctx.send("Tell me a playlist name, genre or mood first.")
                return
            link = f"https://open.spotify.com/search/{quote(name + ' playlist', safe='')}"
            await ctx.send(f"Find a playlist for your session: <{link}>\n"
                           "Open Spotify, choose a playlist, then use `*listenalong` to invite friends.",
                           allowed_mentions=discord.AllowedMentions.none())
            return
        search_link = f"https://open.spotify.com/search/{quote(query, safe='')}"
        client_id = os.getenv("SPOTIFY_CLIENT_ID")
        client_secret = os.getenv("SPOTIFY_CLIENT_SECRET")
        if not client_id or not client_secret:
            await ctx.send(f"Find your song: <{search_link}>\n"
                           "Open Spotify to listen; use `*listenalong` to share the session.",
                           allowed_mentions=discord.AllowedMentions.none())
            return

        def search():
            token_res = requests.post(
                "https://accounts.spotify.com/api/token",
                data={"grant_type": "client_credentials"},
                auth=(client_id, client_secret), timeout=10,
            )
            token_res.raise_for_status()
            search_res = requests.get(
                "https://api.spotify.com/v1/search",
                params={"q": query, "type": "track", "limit": 1},
                headers={"Authorization": f"Bearer {token_res.json()['access_token']}"},
                timeout=10,
            )
            search_res.raise_for_status()
            items = search_res.json()["tracks"]["items"]
            return items[0] if items else None

        try:
            item = await asyncio.to_thread(search)
        except (requests.RequestException, KeyError, ValueError):
            await ctx.send(f"Spotify catalog search unavailable. Search directly: <{search_link}>",
                           allowed_mentions=discord.AllowedMentions.none())
            return
        if item is None:
            await ctx.send(f"No exact track found. Browse Spotify: <{search_link}>",
                           allowed_mentions=discord.AllowedMentions.none())
            return
        artists = ", ".join(a["name"] for a in item.get("artists", []))
        await ctx.send(
            f"**{item['name']}** by {artists} — {item['external_urls']['spotify']}\n"
            "Open the link in your Spotify client to listen.",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.command()
    async def listenalong(self, ctx):
        """Explain Spotify's official Discord Listen Along feature."""
        await ctx.send(
            "🎵 **Bloom's Listen Along**\n"
            "1. In Discord, open User Settings > Connections and connect Spotify.\n"
            "2. Start a song or playlist in your Spotify client.\n"
            "3. In a Discord text channel, use the + button to invite friends to Listen Along.\n"
            "Friends joining need Spotify Premium. Everyone listens on their own Spotify client; "
            "I don't stream Spotify audio into voice or store the songs.\n"
            "Find music with `*spotify <song>` or `*spotify playlist <mood>`.\n"
            "<https://support.discord.com/hc/en-us/articles/115003966072-Listening-Along-with-Spotify>",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.command(name="next")
    async def next_song(self, ctx):
        """Skip to the next song in the queue."""
        if ctx.guild is None:
            await ctx.send("Use music queue controls in a server rather than a DM.")
            return
        dj = self.bot.get_cog("DJCog")
        if dj and dj.active(ctx.guild.id):
            await ctx.send("Use the DJ skip command while the resident DJ is active.")
            return
        if not ctx.author.voice or not ctx.voice_client or ctx.author.voice.channel != ctx.voice_client.channel:
            await ctx.send("Join the bot's voice channel first.")
            return
        if ctx.voice_client and ctx.voice_client.is_playing():
            # The audio callback advances the queue; don't race it here.
            ctx.voice_client.stop()
        else:
            await self.play_next(ctx)

    @commands.command(name="queue")
    async def queue_list(self, ctx):
        """Display the upcoming songs."""
        if ctx.guild is None:
            await ctx.send("Use music queue controls in a server rather than a DM.")
            return
        queue = self.queues.get(ctx.guild.id, [])
        if not queue:
            await ctx.send("Queue is empty.")
            return
        page = "Upcoming songs:\n"
        for idx, item in enumerate(queue):
            line = f"{idx + 1}. {item.get('title', 'unknown')}"[:500] + "\n"
            if len(page) + len(line) > 1900:
                await ctx.send(page, allowed_mentions=discord.AllowedMentions.none())
                page = "Upcoming songs (continued):\n"
            page += line
        await ctx.send(page, allowed_mentions=discord.AllowedMentions.none())

    @commands.command()
    async def stop(self, ctx):
        """Stop playback and disconnect."""
        if ctx.guild is None:
            await ctx.send("Use music queue controls in a server rather than a DM.")
            return
        dj = self.bot.get_cog("DJCog")
        if dj and dj.active(ctx.guild.id):
            await ctx.send("Use the DJ stop command while the resident DJ is active.")
            return
        voice = ctx.voice_client
        if not voice or not voice.is_connected():
            queued = self.queues.pop(ctx.guild.id, None)
            await ctx.send("I'm not connected to a voice channel. Queue cleared." if queued
                           else "I'm not connected to a voice channel; nothing to stop.")
            return
        if not ctx.author.voice or ctx.author.voice.channel != voice.channel:
            await ctx.send("Join the bot's voice channel first.")
            return
        self.queues.pop(ctx.guild.id, None)
        await voice.disconnect()
        await ctx.send("Disconnected.")


async def setup(bot: commands.Bot):
    await bot.add_cog(MusicCog(bot))
