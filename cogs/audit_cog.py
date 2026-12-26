from discord.ext import commands
from src.activity_logger import guild_log_path


class AuditCog(commands.Cog):
    """Commands for viewing recent bot actions in this server."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.command()
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def audit(self, ctx, lines: int = 10):
        """Show recent actions from this server's audit log only."""
        if not 1 <= lines <= 50:
            await ctx.send("Choose between 1 and 50 lines.")
            return
        path = guild_log_path(ctx.guild.id)
        if not path.exists():
            await ctx.send("No activity recorded in this server yet.")
            return
        data = path.read_text().splitlines()[-lines:]
        output = "\n".join(data)[-1800:] or "No recent activity"
        await ctx.send(f"```\n{output}\n```")


async def setup(bot: commands.Bot):
    await bot.add_cog(AuditCog(bot))
