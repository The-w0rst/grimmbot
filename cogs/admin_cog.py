import logging

from discord.ext import commands

from src.command_routing import GOON_COGS

COG_VERSION = "1.6"
logger = logging.getLogger(__name__)


def cog_module(name):
    """Accept a bare module name or the exact cogs.name printed by listcogs."""
    name = name.strip().removeprefix("cogs.")
    if not name.isidentifier() or name.startswith("_"):
        return None
    return name


class AdminCog(commands.Cog):
    """Administration utilities for managing cogs."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command()
    async def ping(self, ctx: commands.Context):
        """Check if the bot is responsive."""
        await ctx.send("Pong!")

    async def _change_extension(self, ctx, action, name):
        module = cog_module(name)
        if module is None:
            await ctx.send("Use a cog name from ~listcogs, such as admin_cog or cogs.admin_cog.")
            return
        if getattr(self.bot, "is_squad_supervisor", False) and module not in GOON_COGS:
            await ctx.send("Goon only loads administrative cogs.")
            return
        ext = f"cogs.{module}"
        try:
            await getattr(self.bot, f"{action}_extension")(ext)
        except Exception as exc:
            logger.warning("Could not %s %s: %s", action, ext, type(exc).__name__)
            await ctx.send(f"Could not {action} {ext} ({type(exc).__name__}). Check the bot logs.")
            return
        completed = {"load": "Loaded", "unload": "Unloaded", "reload": "Reloaded"}
        await ctx.send(f"{completed[action]} {ext}")

    @commands.command()
    @commands.is_owner()
    async def load(self, ctx, cog: str):
        """Load a cog by bare name or full module name from listcogs."""
        await self._change_extension(ctx, "load", cog)

    @commands.command()
    @commands.is_owner()
    async def unload(self, ctx, cog: str):
        """Unload a cog by bare name or full module name from listcogs."""
        await self._change_extension(ctx, "unload", cog)

    @commands.command()
    @commands.is_owner()
    async def reload(self, ctx, cog: str):
        """Reload a cog by bare name or full module name from listcogs."""
        await self._change_extension(ctx, "reload", cog)

    @commands.command(name="listcogs")
    @commands.is_owner()
    async def list_cogs(self, ctx):
        """List loaded cogs; use either displayed full names or bare names."""
        names = ", ".join(sorted(self.bot.extensions.keys()))
        await ctx.send(f"Cogs loaded: {names}\nUse a listed name as-is, or omit its cogs. prefix, with ~reload, ~load or ~unload.")


async def setup(bot: commands.Bot):
    """Load the AdminCog."""
    await bot.add_cog(AdminCog(bot))
