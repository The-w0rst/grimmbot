import discord
from discord.ext import commands
import datetime
from src.activity_logger import log_action
from src.role_safety import target_allowed

COG_VERSION = "1.5"


class ModerationCog(commands.Cog):
    """Basic moderation commands. Version 1.4."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.warnings: dict[tuple[int, int], int] = {}
        self.blacklist = {"badword"}

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    async def mute(
        self, ctx, member: discord.Member, seconds: int, *, reason: str | None = None
    ):
        """Temporarily mute a member."""
        if not target_allowed(ctx.guild, ctx.author, member):
            await ctx.send("Role hierarchy prevents moderation of this member.")
            return
        try:
            await member.timeout(datetime.timedelta(seconds=seconds), reason=reason)
            await ctx.send(f"Muted {member.display_name} for {seconds} seconds.")
            log_action(f"Muted {member.id} for {seconds}s", ctx.guild.id)
        except Exception:
            await ctx.send("Failed to mute.")

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    async def warn(self, ctx, member: discord.Member, *, reason: str | None = None):
        """Warn a member and track warning count."""
        if not ctx.guild or not target_allowed(ctx.guild, ctx.author, member):
            await ctx.send("Role hierarchy prevents moderation of this member.")
            return
        key = (ctx.guild.id, member.id)
        count = self.warnings.get(key, 0) + 1
        self.warnings[key] = count
        await ctx.send(f"Warned {member.display_name}. Total warnings: {count}")
        log_action(f"Warned {member.id} ({count} total)", ctx.guild.id)

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(kick_members=True)
    @commands.bot_has_permissions(kick_members=True)
    async def kick(self, ctx, member: discord.Member, *, reason: str | None = None):
        """Kick a member from the server."""
        if not target_allowed(ctx.guild, ctx.author, member):
            await ctx.send("Role hierarchy prevents moderation of this member.")
            return
        await member.kick(reason=reason)
        await ctx.send(f"Kicked {member.display_name}.")
        log_action(f"Kicked {member.id}", ctx.guild.id)

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    async def ban(self, ctx, member: discord.Member, *, reason: str | None = None):
        """Ban a member from the server."""
        if not target_allowed(ctx.guild, ctx.author, member):
            await ctx.send("Role hierarchy prevents moderation of this member.")
            return
        await member.ban(reason=reason)
        await ctx.send(f"Banned {member.display_name}.")
        log_action(f"Banned {member.id}", ctx.guild.id)

    @commands.command(name="clear")
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    @commands.bot_has_permissions(manage_messages=True)
    async def clear(self, ctx, amount: int = 5):
        """Delete a number of recent messages."""
        if not 1 <= amount <= 100:
            await ctx.send("Choose a number from 1 to 100.")
            return
        deleted = await ctx.channel.purge(limit=amount + 1)
        await ctx.send(f"Deleted {len(deleted)-1} messages.", delete_after=5)
        log_action(f"Cleared {len(deleted)-1} messages", ctx.guild.id)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        if (message.channel.permissions_for(message.guild.me).manage_messages
                and any(word in message.content.lower() for word in self.blacklist)):
            await message.delete()
            log_action(f"Automated moderation of member {message.author.id}", message.guild.id)
            if not getattr(self.bot, "is_squad_supervisor", False):
                await message.channel.send(f"{message.author.mention} watch your language!", delete_after=5)


async def setup(bot: commands.Bot):
    await bot.add_cog(ModerationCog(bot))
