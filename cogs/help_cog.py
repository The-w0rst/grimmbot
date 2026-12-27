from discord.ext import commands
from src.command_help import send_catalog, send_all

COG_VERSION = "1.6"


class HelpCog(commands.Cog):
    """Provide help commands for the goons. Version 1.4."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="grimmhelp")
    async def grimm_help(self, ctx: commands.Context):
        """Show help for GrimmBot."""
        await send_catalog(ctx, "grimm")

    @commands.command(name="bloomhelp")
    async def bloom_help(self, ctx: commands.Context):
        """Show help for BloomBot."""
        await send_catalog(ctx, "bloom")

    @commands.command(name="cursehelp")
    async def curse_help(self, ctx: commands.Context):
        """Show help for CurseBot."""
        await send_catalog(ctx, "curse")

    @commands.command(name="helpall")
    async def help_all(self, ctx: commands.Context):
        """Show help for all bots at once."""
        await send_all(ctx)


async def setup(bot: commands.Bot):
    """Load the cog."""
    await bot.add_cog(HelpCog(bot))
