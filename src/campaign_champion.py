"""Opt-in, permissionless Discord campaign rewards.

Only the explicit owner-command path may call enable_champion_role.
Granting a queued reward never creates or edits any Discord role.
"""
import asyncio
from weakref import WeakValueDictionary

import discord

CHAMPION_NAME = "Neon Champion"
_ENABLE_LOCKS = WeakValueDictionary()


class ChampionRoleError(RuntimeError):
    """Safe user-facing explanation of a role configuration blocker."""


def _can_manage(guild):
    return bool(guild.me is not None and guild.me.guild_permissions.manage_roles)


def _matches(roles):
    return [role for role in roles if role.name.casefold() == CHAMPION_NAME.casefold()]


def _same_role(roles, role):
    """Resolve current role position and permissions from a fresh role snapshot."""
    return next((item for item in roles if item.id == role.id), None)


def _validate(guild, roles, channels, role_id):
    if not _can_manage(guild):
        raise ChampionRoleError("The campaign bot needs Manage Roles for cosmetic rewards.")
    matches = _matches(roles)
    if len(matches) != 1 or matches[0].id != role_id:
        raise ChampionRoleError("Exactly one unchanged Neon Champion role must exist.")
    role = matches[0]
    top_role = _same_role(roles, guild.me.top_role)
    if (role.guild.id != guild.id or role.is_default() or role.managed or role.mentionable
            or role.permissions.value != 0 or top_role is None or role >= top_role):
        raise ChampionRoleError("Neon Champion must be an unmanaged, non-mentionable role below the campaign bot, with zero permissions.")
    for channel in channels:
        allow, deny = channel.overwrites_for(role).pair()
        # A reward must change neither access nor a member's ordinary permissions.
        if allow.value or deny.value:
            raise ChampionRoleError("Neon Champion must not have channel permission overrides.")
    return role


async def _snapshot(guild):
    """Fetch current guild roles and channels, not a possibly stale gateway cache."""
    return await guild.fetch_roles(), await guild.fetch_channels()


async def enable_champion_role(guild) -> int:
    """Return a verified cosmetic role ID, creating it only on this explicit opt-in path.

    Existing unsafe or ambiguous roles are never edited or deleted.
    """
    if not _can_manage(guild):
        raise ChampionRoleError("The campaign bot needs Manage Roles for cosmetic rewards.")
    lock = _ENABLE_LOCKS.setdefault(guild.id, asyncio.Lock())
    async with lock:
        try:
            roles, channels = await _snapshot(guild)
            matches = _matches(roles)
            if len(matches) > 1:
                raise ChampionRoleError("Multiple Neon Champion roles exist; resolve the conflict before enabling rewards.")
            if matches:
                return _validate(guild, roles, channels, matches[0].id).id
            top_role = _same_role(roles, guild.me.top_role)
            if top_role is None or top_role.is_default():
                raise ChampionRoleError("Move the campaign bot's role above its cosmetic reward roles first.")
            created = await guild.create_role(
                name=CHAMPION_NAME,
                permissions=discord.Permissions.none(),
                colour=discord.Colour.gold(),
                hoist=False,
                mentionable=False,
                reason="Owner enabled cosmetic Neon Goon City campaign rewards",
            )
            # Re-fetch after creation to catch conflicting roles or permission changes.
            # A failed verification deliberately does not delete or alter any role.
            roles, channels = await _snapshot(guild)
            return _validate(guild, roles, channels, created.id).id
        except (discord.HTTPException, OSError, TimeoutError) as exc:
            raise ChampionRoleError("Discord could not verify or create the cosmetic role. Check the bot's role permissions and retry.") from exc


async def grant_champion_role(guild, member_id, role_id) -> str:
    """Grant a cosmetic reward; owner_unassignable is the sole terminal non-delivery."""
    try:
        member_id, role_id = int(member_id), int(role_id)
    except (TypeError, ValueError):
        return "blocked"
    if member_id <= 0 or role_id <= 0:
        return "blocked"
    if member_id == guild.owner_id:
        # The owner may play and earn the title but is never auto-assigned a
        # role. Distinguish this from repairable permissions/hierarchy failures.
        return "owner_unassignable"
    if not _can_manage(guild) or member_id == guild.me.id:
        return "blocked"

    try:
        member = await guild.fetch_member(member_id)
        if member.id != member_id or member.guild.id != guild.id or member.bot:
            return "blocked"
        roles, channels = await _snapshot(guild)
        role = _validate(guild, roles, channels, role_id)
        member_top = _same_role(roles, member.top_role)
        bot_top = _same_role(roles, guild.me.top_role)
        if member_top is None or bot_top is None or member_top >= bot_top:
            return "blocked"
        if any(item.id == role.id for item in member.roles):
            return "already"
        await member.add_roles(role, reason="Neon Goon City final boss contributor reward")
        return "success"
    except (ChampionRoleError, discord.Forbidden, discord.NotFound):
        return "blocked"
    except (discord.HTTPException, OSError, TimeoutError):
        return "retry"
