"""Private-budget dashboard for server managers; no credentials exposed."""
import asyncio
from discord.ext import commands
from src import ai_budget


class AIUsageCog(commands.Cog):
    @commands.command(name="aipause")
    @commands.is_owner()
    async def pause(self, ctx):
        await asyncio.to_thread(ai_budget.set_paused, True)
        await ctx.send("New AI requests paused across the entire installation.")

    @commands.command(name="airesume")
    @commands.is_owner()
    async def resume(self, ctx):
        await asyncio.to_thread(ai_budget.set_paused, False)
        await ctx.send("AI requests resumed, subject to configured budget limits.")

    @commands.command(name="aiusage")
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def usage(self, ctx):
        limits = ai_budget.Limits.from_env()
        requests, tokens = await asyncio.to_thread(ai_budget.totals, ctx.guild.id)
        await ctx.send(
            f"Today's server AI usage (UTC): {requests:,} requests, "
            f"{tokens:,}/{limits.guild_daily_tokens:,} reserved/reported tokens. "
            "A shared installation cap also applies. This is not an invoice."
        )


async def setup(bot):
    await bot.add_cog(AIUsageCog())
