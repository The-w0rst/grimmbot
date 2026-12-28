import asyncio
import datetime
import sqlite3

import discord
from discord.ext import commands

from src.activity_logger import audit_action, audit_note
from src.moderation_warnings import MAX_REASON, MAX_SUMMARY_PAGE, SUMMARY_PAGE_SIZE, WarningStore, valid_reason
from src import command_routing
from src.role_safety import target_allowed

COG_VERSION = "1.6"
MAX_TIMEOUT_SECONDS = 28 * 24 * 60 * 60


def can_moderate(ctx, member):
    return (ctx.guild is not None and member.guild.id == ctx.guild.id
            and target_allowed(ctx.guild, ctx.author, member))


def private_warning_context(ctx):
    """Require the same verified reader audience as Goon's global admin gate."""
    if not command_routing.admin_context(ctx):
        return False
    channel = command_routing.private_logs(ctx.guild)
    return channel is not None and channel.id == ctx.channel.id


class ModerationCog(commands.Cog):
    """Basic moderation commands and durable private warning records."""

    def __init__(self, bot: commands.Bot, store=None):
        self.bot = bot
        self.warning_store = store if store is not None else WarningStore()
        self.blacklist = {"badword"}

    async def _valid_optional_reason(self, ctx, reason):
        if reason is not None and valid_reason(reason) is None:
            await ctx.send(f"Enter a reason of 1 to {MAX_REASON} characters, or omit the optional reason.")
            return False
        return True

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    async def mute(
        self, ctx, member: discord.Member, seconds: int, *, reason: str | None = None
    ):
        """Temporarily mute a member (1 second to 28 days)."""
        if not can_moderate(ctx, member):
            await ctx.send("Role hierarchy prevents moderation of this member.")
            return
        if not 1 <= seconds <= MAX_TIMEOUT_SECONDS:
            await ctx.send("Choose a timeout from 1 second to 28 days.")
            return
        if not await self._valid_optional_reason(ctx, reason):
            return
        try:
            await member.timeout(datetime.timedelta(seconds=seconds), reason=valid_reason(reason))
        except discord.HTTPException:
            await ctx.send("Discord declined the timeout.")
            return
        audited = audit_action("member_muted", ctx.guild.id, actor_id=ctx.author.id, target_id=member.id, seconds=seconds)
        await ctx.send(f"Muted {member.display_name} for {seconds} seconds." + audit_note(audited))

    @commands.command(usage="<member> <reason>")
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    async def warn(self, ctx, member: discord.Member, *, reason: str | None = None):
        """Record a persistent warning for a member. A reason is required; no DM is sent."""
        if not can_moderate(ctx, member):
            await ctx.send("Role hierarchy prevents moderation of this member.")
            return
        reason = valid_reason(reason)
        if reason is None:
            await ctx.send(f"Include a warning reason of 1 to {MAX_REASON} characters.")
            return
        try:
            warning_id, total = await asyncio.to_thread(
                self.warning_store.add, ctx.guild.id, member.id, ctx.author.id, reason
            )
        except (OSError, sqlite3.Error):
            await ctx.send("The warning could not be saved. No warning was recorded.")
            return
        audited = audit_action("member_warned", ctx.guild.id, actor_id=ctx.author.id, target_id=member.id,
                               warning_id=warning_id, count=total)
        await ctx.send(f"Recorded warning #{warning_id} for {member.display_name}. Active warnings: {total}." + audit_note(audited))

    @commands.command(name="warnings")
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    async def list_warnings(self, ctx, member: discord.Member, limit: int = 10):
        """List up to 20 active warning reasons for a member in this server."""
        if ctx.guild is None or member.guild.id != ctx.guild.id or not 1 <= limit <= 20:
            await ctx.send("Choose a member of this server and a limit from 1 to 20.")
            return
        if not private_warning_context(ctx):
            return
        try:
            total, rows = await asyncio.to_thread(self.warning_store.active, ctx.guild.id, member.id, limit)
        except (OSError, sqlite3.Error):
            if private_warning_context(ctx):
                await ctx.send("Warning records are unavailable.", allowed_mentions=discord.AllowedMentions.none())
            return
        if not private_warning_context(ctx):
            return
        chunk = f"**Active warnings for member {member.id}: {total}** (latest {len(rows)})"
        for warning_id, actor_id, reason, when in rows:
            reason = discord.utils.escape_markdown(discord.utils.escape_mentions(reason))
            line = f"#{warning_id} | {when} | Moderator {actor_id}\n{reason}"
            if len(chunk) + len(line) + 2 > 1800:
                if not private_warning_context(ctx):
                    return
                await ctx.send(chunk, allowed_mentions=discord.AllowedMentions.none())
                chunk = ""
            chunk += ("\n\n" if chunk else "") + line
        if private_warning_context(ctx):
            await ctx.send(chunk, allowed_mentions=discord.AllowedMentions.none())

    @commands.command(name="serverwarnings", usage="[page]")
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def server_warnings(self, ctx, page: int = 1):
        """Show active warning counts across this server, in private Bot Logs only."""
        # Keep the callback independently fail-closed even if invoked by a view or
        # another command rather than through Goon's normal global command check.
        if not private_warning_context(ctx):
            return
        if not 1 <= page <= MAX_SUMMARY_PAGE:
            await ctx.send(f"Choose a page from 1 to {MAX_SUMMARY_PAGE}.", allowed_mentions=discord.AllowedMentions.none())
            return
        try:
            total, members, rows = await asyncio.to_thread(self.warning_store.server_summary, ctx.guild.id, page)
        except (OSError, sqlite3.Error):
            if private_warning_context(ctx):
                await ctx.send("Warning records are unavailable.", allowed_mentions=discord.AllowedMentions.none())
            return
        # A role/channel permission change while the database query ran must
        # not move an administrator-only report into ordinary member view.
        if not private_warning_context(ctx):
            return
        pages = max(1, (members + SUMMARY_PAGE_SIZE - 1) // SUMMARY_PAGE_SIZE)
        lines = [f"**Server active warnings:** {total} across {members} member IDs.",
                 f"Page {page} of {pages} (max {SUMMARY_PAGE_SIZE} members per page)."]
        for member_id, count, latest in rows:
            try:
                latest = datetime.datetime.fromisoformat(latest).isoformat(timespec="seconds")
            except (ValueError, TypeError):
                latest = "unknown"
            lines.append(f"`{member_id}` | {count} active | Latest {latest}")
        if not rows:
            lines.append("No active warnings." if not total else "No results on this page.")
        lines.append("Use `~warnings @member [limit]` for details.")
        if page < min(pages, MAX_SUMMARY_PAGE):
            lines.append(f"Next: `~serverwarnings {page + 1}`")
        if page > 1:
            lines.append(f"Previous: `~serverwarnings {page - 1}`")
        await ctx.send("\n".join(lines), allowed_mentions=discord.AllowedMentions.none())

    @commands.command(name="clearwarnings", aliases=["clearwarns"], usage="<member> <reason>")
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    async def clear_warnings(self, ctx, member: discord.Member, *, reason: str | None = None):
        """Clear all active warnings for a member, with a required reason and retained history."""
        if not can_moderate(ctx, member):
            await ctx.send("Role hierarchy prevents moderation of this member.")
            return
        reason = valid_reason(reason)
        if reason is None:
            await ctx.send(f"Include a clearance reason of 1 to {MAX_REASON} characters.")
            return
        try:
            count = await asyncio.to_thread(self.warning_store.clear, ctx.guild.id, member.id, ctx.author.id, reason)
        except (OSError, sqlite3.Error):
            await ctx.send("Warnings could not be cleared.")
            return
        if not count:
            await ctx.send("No active warnings to clear.")
            return
        audited = audit_action("warnings_cleared", ctx.guild.id, actor_id=ctx.author.id, target_id=member.id, count=count)
        await ctx.send(f"Cleared {count} active warnings for {member.display_name}; private history retained." + audit_note(audited))

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(kick_members=True)
    @commands.bot_has_permissions(kick_members=True)
    async def kick(self, ctx, member: discord.Member, *, reason: str | None = None):
        """Kick a member from the server."""
        if not can_moderate(ctx, member):
            await ctx.send("Role hierarchy prevents moderation of this member.")
            return
        if not await self._valid_optional_reason(ctx, reason):
            return
        try:
            await member.kick(reason=valid_reason(reason))
        except discord.HTTPException:
            await ctx.send("Discord declined the kick.")
            return
        audited = audit_action("member_kicked", ctx.guild.id, actor_id=ctx.author.id, target_id=member.id)
        await ctx.send(f"Kicked {member.display_name}." + audit_note(audited))

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    async def ban(self, ctx, member: discord.Member, *, reason: str | None = None):
        """Ban a member from the server."""
        if not can_moderate(ctx, member):
            await ctx.send("Role hierarchy prevents moderation of this member.")
            return
        if not await self._valid_optional_reason(ctx, reason):
            return
        try:
            await member.ban(reason=valid_reason(reason))
        except discord.HTTPException:
            await ctx.send("Discord declined the ban.")
            return
        audited = audit_action("member_banned", ctx.guild.id, actor_id=ctx.author.id, target_id=member.id)
        await ctx.send(f"Banned {member.display_name}." + audit_note(audited))

    @commands.command(name="clear", usage="<amount> <#channel>")
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    async def clear(self, ctx, amount: int = 0, channel: discord.TextChannel | None = None):
        """Clear recent messages from an explicitly selected server channel, never Bot Logs."""
        if not 1 <= amount <= 100 or channel is None:
            await ctx.send("Usage: `~clear <1-100> <#channel>`. Choose the target channel explicitly.")
            return
        if (channel.guild.id != ctx.guild.id or channel.id == ctx.channel.id
                or channel.name.casefold() == "bot-logs"):
            await ctx.send("Choose a different channel in this server; Bot Logs is protected.")
            return
        for member in (ctx.author, ctx.guild.me):
            perms = channel.permissions_for(member)
            if not (perms.view_channel and perms.manage_messages and perms.read_message_history):
                await ctx.send("You and Goon need View Channel, Manage Messages and Read Message History there.")
                return
        try:
            deleted = await channel.purge(limit=amount)
        except discord.HTTPException:
            await ctx.send("Discord declined the message cleanup.")
            return
        count = len(deleted)
        audited = audit_action("messages_cleared", ctx.guild.id, actor_id=ctx.author.id,
                               channel_id=channel.id, count=count)
        await ctx.send(f"Deleted {count} messages in {channel.mention}." + audit_note(audited),
                       allowed_mentions=discord.AllowedMentions.none())

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        if (message.channel.permissions_for(message.guild.me).manage_messages
                and any(word in message.content.lower() for word in self.blacklist)):
            try:
                await message.delete()
            except discord.HTTPException:
                return
            audit_action("automated_moderation", message.guild.id, actor_id=message.guild.me.id,
                         target_id=message.author.id, channel_id=message.channel.id, message_id=message.id)
            if not getattr(self.bot, "is_squad_supervisor", False):
                await message.channel.send(f"{message.author.mention} watch your language!", delete_after=5)


async def setup(bot: commands.Bot):
    await bot.add_cog(ModerationCog(bot))
