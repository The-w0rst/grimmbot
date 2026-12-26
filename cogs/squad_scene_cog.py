from discord.ext import commands
import asyncio
from src import squad_events


class SquadSceneCog(commands.Cog):
    @commands.command(name="squadchat")
    @commands.guild_only()
    @commands.cooldown(1, 60, commands.BucketType.guild)
    async def squadchat(self, ctx):
        """Queue one safe, scripted three-persona conversation, then stop."""
        accepted = await asyncio.to_thread(squad_events.publish, ctx.guild.id, ctx.channel.id)
        if accepted:
            await ctx.send("Squad summoned. Three short turns, no endless bot loops.")
        else:
            await ctx.send("A squad scene has already been requested recently.")


async def setup(bot):
    await bot.add_cog(SquadSceneCog(bot))
