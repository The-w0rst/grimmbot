"""Administrator-created, member-visible reaction-role signups."""
import asyncio
import logging
import sqlite3
from weakref import WeakValueDictionary

import discord
from discord.ext import commands

from src.activity_logger import audit_action, audit_note
from src.command_routing import admin_context
from src.cosmetic_roles import COSMETIC_ROLE_NAMES
from src.member_channels import ordinary_roles, member_readable, pending_arrival
from src.reaction_role_store import Binding, ReactionRoleStore
from src.role_safety import SENSITIVE_ROLE_FLAGS, role_allowed, privileged
from src.server_layout import configured_text_channel

COG_VERSION = "1.6"
REACTION = "\u2705"
logger = logging.getLogger(__name__)

# Member gates and bot-awarded roles are not opt-in labels.
PROTECTED_NAMES = {
    "neon champion", "goons", "goonets",
    "member", "staff", "royalty", "newcomer", "server booster", "grimm's shield",
    "bloom's blessing",
} | COSMETIC_ROLE_NAMES
SENSITIVE_FLAGS = set(SENSITIVE_ROLE_FLAGS) | {
    "manage_nicknames", "mute_members", "deafen_members", "move_members",
    "create_events", "create_guild_expressions", "manage_emojis_and_stickers",
}


def ordinary_view(guild, channel):
    return any(channel.permissions_for(role).view_channel for role in ordinary_roles(guild))


def member_visible(guild, channel):
    if (channel is None or channel.guild.id != guild.id
            or channel.type not in (discord.ChannelType.text, discord.ChannelType.news)):
        return False
    # Staff/royalty channels cannot accidentally become signup destinations if
    # someone changes their permissions. Honor the saved IDs as well as names.
    for key, name in (("welcome", "new-here"), ("bot-logs", "bot-logs"), ("royalty-chat", "royalty-chat")):
        configured = configured_text_channel(guild, key, name)
        if channel.name.casefold() == name or (configured is not None and channel.id == configured.id):
            return False
    if not member_readable(guild, channel):
        return False
    for role in ordinary_roles(guild):
        if getattr(role, "managed", False) or privileged(role):
            continue
        perms = channel.permissions_for(role)
        if perms.view_channel and perms.read_message_history and perms.add_reactions:
            return True
    return False


def signup_role_allowed(guild, role, actor):
    """Recheck hierarchy, guild privileges and channel-specific access at every reaction."""
    if (role is None or role.guild.id != guild.id or guild.me is None or
            not guild.me.guild_permissions.manage_roles or role.name.casefold() in PROTECTED_NAMES or
            privileged(role) or not role_allowed(guild, actor, role)):
        return False
    if any(getattr(role.permissions, flag, False) for flag in SENSITIVE_FLAGS):
        return False

    welcome = configured_text_channel(guild, "welcome", "new-here")
    for channel in guild.channels:
        allowed, _ = channel.overwrites_for(role).pair()
        if ((channel.name.casefold() == "new-here" or
             (welcome is not None and channel.id == welcome.id)) and
                any(getattr(allowed, flag, False) for flag in (
                    "send_messages", "send_messages_in_threads", "create_public_threads", "create_private_threads"))):
            return False
        if any(getattr(allowed, flag, False) for flag in SENSITIVE_FLAGS):
            return False
        # A cosmetic signup must not unlock Staff, Royalty or another restricted channel.
        if channel.permissions_for(role).view_channel and not ordinary_view(guild, channel):
            return False
    return True


class ReactionRolesCog(commands.Cog):
    """Self-assign safe cosmetic roles via reactions, including after a restart."""

    def __init__(self, bot: commands.Bot, store=None):
        self.bot = bot
        self.store = store if store is not None else ReactionRoleStore()
        self._member_locks = WeakValueDictionary()

    @commands.command()
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    async def reactrole(self, ctx, channel: discord.TextChannel, role: discord.Role, *, text: str):
        """Post a safe role signup in a member-visible text channel."""
        if not admin_context(ctx):
            return
        guild = ctx.guild
        if not member_visible(guild, channel):
            await ctx.send("Choose a text channel in this server where ordinary members can read and react.")
            return
        perms = channel.permissions_for(guild.me)
        if not all(getattr(perms, flag) for flag in ("view_channel", "send_messages", "read_message_history", "add_reactions")):
            await ctx.send("Goon needs View Channel, Send Messages, Read Message History and Add Reactions there.")
            return
        if not signup_role_allowed(guild, role, ctx.author):
            await ctx.send("Choose a non-privileged cosmetic role below your role and Goon's role, with no private-channel access.")
            return
        text = text.strip()
        if not text:
            await ctx.send("Include a short description for the signup.")
            return
        body = f"{text}\n\nReact {REACTION} to add **{discord.utils.escape_markdown(role.name)}**; remove your reaction to remove it."
        if len(body) > 2000:
            await ctx.send("The signup is too long for a Discord message. Shorten the description and try again.")
            return
        try:
            message = await channel.send(body, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            await ctx.send("Discord did not let Goon post the signup in that channel.")
            return
        binding = Binding(guild.id, channel.id, message.id, role.id)
        try:
            await asyncio.to_thread(self.store.put, binding)
            await message.add_reaction(REACTION)
        except (OSError, sqlite3.Error, discord.HTTPException):
            logger.warning("Could not complete reaction-role signup %s", message.id)
            try:
                await asyncio.to_thread(self.store.remove_messages, guild.id, channel.id, [message.id])
            except (OSError, sqlite3.Error):
                logger.warning("Could not remove incomplete reaction-role binding %s", message.id)
            # Roll back only the new bot-created message, never a user post.
            try:
                await message.delete()
            except discord.HTTPException:
                await ctx.send("Signup failed and the incomplete bot message could not be removed. Delete it before retrying.")
                return
            await ctx.send("The signup could not be completed and its incomplete message was removed. Check permissions and local storage.")
            return
        audited = audit_action("reaction_role_signup", guild.id, actor_id=ctx.author.id, role_id=role.id,
                               channel_id=channel.id, message_id=message.id)
        await ctx.send(f"Signup posted in {channel.mention}: {message.jump_url}" + audit_note(audited),
                       allowed_mentions=discord.AllowedMentions.none())

    async def _update(self, payload, add):
        if payload.guild_id is None or str(payload.emoji) != REACTION:
            return
        # Preserve event ordering if the same member reacts and unreacts quickly.
        key = (payload.guild_id, payload.user_id)
        lock = self._member_locks.setdefault(key, asyncio.Lock())
        async with lock:
            await self._apply_reaction(payload, add)

    async def _apply_reaction(self, payload, add):
        try:
            binding = await asyncio.to_thread(self.store.get, payload.guild_id, payload.channel_id, payload.message_id)
        except (OSError, sqlite3.Error):
            logger.warning("Reaction-role storage unavailable, ignoring reaction")
            return
        if binding is None:
            return
        guild = self.bot.get_guild(binding.guild_id)
        if guild is None or guild.id != binding.guild_id:
            return
        channel = guild.get_channel(binding.channel_id)
        role = guild.get_role(binding.role_id)
        if not member_visible(guild, channel) or not signup_role_allowed(guild, role, guild.me):
            return
        if payload.user_id == guild.me.id:
            return
        # Goon may run without the Members intent. Removal payloads never carry
        # a Member, and cached roles can be stale without member-update events.
        member = getattr(payload, "member", None) if add else None
        if member is None:
            try:
                member = await guild.fetch_member(payload.user_id)
            except discord.HTTPException:
                return
        if member.bot or member.id != payload.user_id or member.guild.id != guild.id or pending_arrival(guild, member):
            return
        perms = channel.permissions_for(member)
        if not perms.view_channel or not perms.read_message_history:
            return
        try:
            if add and role not in member.roles:
                await member.add_roles(role, reason="Self-assigned by reaction-role signup")
                audit_action("reaction_role_added", guild.id, actor_id=member.id, target_id=member.id, role_id=role.id,
                             channel_id=channel.id, message_id=binding.message_id)
            elif not add and role in member.roles:
                await member.remove_roles(role, reason="Reaction-role signup removed")
                audit_action("reaction_role_removed", guild.id, actor_id=member.id, target_id=member.id, role_id=role.id,
                             channel_id=channel.id, message_id=binding.message_id)
        except discord.HTTPException:
            logger.warning("Discord declined a reaction-role update in guild %s", guild.id)

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        await self._update(payload, True)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent):
        await self._update(payload, False)

    async def _forget_messages(self, guild_id, channel_id, message_ids):
        if guild_id is None:
            return
        try:
            await asyncio.to_thread(self.store.remove_messages, guild_id, channel_id, message_ids)
        except (OSError, sqlite3.Error):
            logger.warning("Could not remove deleted reaction-role bindings")

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent):
        await self._forget_messages(payload.guild_id, payload.channel_id, [payload.message_id])

    @commands.Cog.listener()
    async def on_raw_bulk_message_delete(self, payload: discord.RawBulkMessageDeleteEvent):
        await self._forget_messages(payload.guild_id, payload.channel_id, payload.message_ids)

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        try:
            await asyncio.to_thread(self.store.remove_role, role.guild.id, role.id)
        except (OSError, sqlite3.Error):
            logger.warning("Could not remove deleted reaction-role bindings")


async def setup(bot: commands.Bot):
    await bot.add_cog(ReactionRolesCog(bot))
