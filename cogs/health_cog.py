from discord.ext import commands
from src import health

COG_VERSION = "1.0"


class HealthCog(commands.Cog):
    """Shared health menu commands."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="allhealth")
    async def health_cmd(self, ctx: commands.Context):
        """Show observed squad process status."""
        await ctx.send(health.get_menu(self.bot, ctx.guild))


async def setup(bot: commands.Bot):
    await bot.add_cog(HealthCog(bot))
