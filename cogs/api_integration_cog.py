import asyncio
import json
import os

import discord
from discord.ext import commands
from src.safe_fetch import fetch

COG_VERSION = "2.0"


class ApiIntegrationCog(commands.Cog):
    """Owner-only JSON lookup from explicitly approved public HTTPS hosts."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command()
    @commands.is_owner()
    @commands.cooldown(2, 60, commands.BucketType.user)
    async def apiget(self, ctx, url: str):
        """Fetch JSON only from configured host allowlists."""
        hosts = {host.strip().lower() for host in os.getenv("ALLOWED_API_HOSTS", "").split(",") if host.strip()}
        if not hosts:
            await ctx.send("External API lookups are disabled. The installation owner can configure approved hosts.")
            return
        try:
            data = json.loads(await asyncio.to_thread(fetch, url, hosts, 128 * 1024))
            text = json.dumps(data, indent=2)[:1800]
            await ctx.send(f"```json\n{text}\n```", allowed_mentions=discord.AllowedMentions.none())
        except Exception:
            await ctx.send("API lookup failed, exceeded its size limit, or the host is not approved.")


async def setup(bot: commands.Bot):
    await bot.add_cog(ApiIntegrationCog(bot))
