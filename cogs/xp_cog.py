import asyncio
import math

import discord
from discord.ext import commands
from src.guild_data import GuildData

COG_VERSION = "1.6"


class XPCog(commands.Cog):
    """Persistent, per-server chat XP and leveling."""

    def __init__(self, bot: commands.Bot, data=None):
        self.bot = bot
        self.data = data if data is not None else GuildData()

    def _level(self, xp: int) -> int:
        return math.isqrt(xp)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        await asyncio.to_thread(self.data.add_xp, message.guild.id, message.author.id)

    @commands.command()
    @commands.guild_only()
    async def rank(self, ctx, member: discord.Member | None = None):
        """Show XP and level in the current server."""
        member = member or ctx.author
        xp = await asyncio.to_thread(self.data.get_xp, ctx.guild.id, member.id)
        level = self._level(xp)
        await ctx.send(f"{member.display_name} is level {level} with {xp} XP.")

    @commands.command()
    @commands.guild_only()
    async def leaderboard(self, ctx):
        """Show the top five XP scores for this server."""
        top = await asyncio.to_thread(self.data.leaderboard, ctx.guild.id)
        if not top:
            await ctx.send("Nobody has XP yet.")
            return
        lines = []
        for idx, (uid, xp) in enumerate(top, 1):
            member = ctx.guild.get_member(int(uid))
            name = member.display_name if member else "Unknown or former member"
            lines.append(f"{idx}. {name} - {xp} XP")
        await ctx.send("Leaderboard:\n" + "\n".join(lines))


async def setup(bot: commands.Bot):
    await bot.add_cog(XPCog(bot))
