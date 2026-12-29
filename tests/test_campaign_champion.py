import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
import pytest

from src.campaign_champion import (
    CHAMPION_NAME, ChampionRoleError, enable_champion_role, grant_champion_role,
)


class Role:
    def __init__(self, guild, id_, name, position):
        self.guild, self.id, self.name, self.position = guild, id_, name, position
        self.permissions = discord.Permissions.none()
        self.mentionable = False
        self.managed = False
        self.edit, self.delete = AsyncMock(), AsyncMock()

    def __ge__(self, other):
        return self.position >= other.position

    def is_default(self):
        return self.id == self.guild.id


class Channel:
    def __init__(self):
        self.role_overwrites = {}

    def overwrites_for(self, role):
        return self.role_overwrites.get(role.id, discord.PermissionOverwrite())


@pytest.fixture
def world():
    guild = NS(id=100, owner_id=101)
    default = Role(guild, 100, "@everyone", 0)
    bot_role = Role(guild, 102, "Curse", 10)
    member_role = Role(guild, 103, "Member", 1)
    champ = Role(guild, 104, CHAMPION_NAME, 2)
    guild.me = NS(id=105, top_role=bot_role, guild_permissions=discord.Permissions(manage_roles=True))
    member = NS(id=106, guild=guild, top_role=member_role, roles=[member_role], bot=False, add_roles=AsyncMock())
    roles = [default, bot_role, member_role, champ]
    channel = Channel()
    guild.fetch_roles = AsyncMock(side_effect=lambda: list(roles))
    guild.fetch_channels = AsyncMock(return_value=[channel])
    guild.fetch_member = AsyncMock(return_value=member)

    async def create_role(**kwargs):
        roles.append(champ)
        return champ

    guild.create_role = AsyncMock(side_effect=create_role)
    return NS(guild=guild, champ=champ, member=member, roles=roles, channel=channel)


def api_error(cls, status):
    return cls(NS(status=status, reason="test"), "private error details")


@pytest.mark.asyncio
async def test_explicit_enable_creates_one_permissionless_nonmentionable_role(world):
    world.roles.remove(world.champ)
    results = await asyncio.gather(enable_champion_role(world.guild), enable_champion_role(world.guild))
    assert results == [world.champ.id] * 2
    world.guild.create_role.assert_awaited_once()
    kwargs = world.guild.create_role.await_args.kwargs
    assert kwargs["name"] == CHAMPION_NAME and kwargs["permissions"].value == 0
    assert not kwargs["mentionable"] and not kwargs["hoist"]
    world.champ.edit.assert_not_awaited()
    world.champ.delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_enable_reuses_safe_role_and_rejects_case_insensitive_conflicts(world):
    assert await enable_champion_role(world.guild) == world.champ.id
    world.guild.create_role.assert_not_awaited()
    world.roles.append(Role(world.guild, 107, CHAMPION_NAME.upper(), 3))
    with pytest.raises(ChampionRoleError, match="Multiple"):
        await enable_champion_role(world.guild)
    world.guild.create_role.assert_not_awaited()
    world.champ.edit.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("unsafe", ["permissions", "benign_permissions", "managed", "mentionable", "hierarchy", "allow", "deny", "default"])
async def test_unsafe_existing_reward_role_is_never_edited_or_granted(world, unsafe):
    role = world.champ
    if unsafe == "permissions":
        role.permissions.administrator = True
    elif unsafe == "benign_permissions":
        role.permissions.send_messages = True
    elif unsafe == "managed":
        role.managed = True
    elif unsafe == "mentionable":
        role.mentionable = True
    elif unsafe == "hierarchy":
        role.position = world.guild.me.top_role.position
    elif unsafe == "allow":
        world.channel.role_overwrites[role.id] = discord.PermissionOverwrite(view_channel=True)
    elif unsafe == "deny":
        world.channel.role_overwrites[role.id] = discord.PermissionOverwrite(send_messages=False)
    elif unsafe == "default":
        role.id = world.guild.id
    with pytest.raises(ChampionRoleError):
        await enable_champion_role(world.guild)
    assert await grant_champion_role(world.guild, world.member.id, role.id) == "blocked"
    world.guild.create_role.assert_not_awaited()
    world.member.add_roles.assert_not_awaited()
    role.edit.assert_not_awaited()
    role.delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_grant_success_and_already_are_idempotent_and_do_not_create_roles(world):
    assert await grant_champion_role(world.guild, world.member.id, world.champ.id) == "success"
    world.member.add_roles.assert_awaited_once_with(world.champ, reason="Neon Goon City final boss contributor reward")
    world.member.roles.append(world.champ)
    assert await grant_champion_role(world.guild, world.member.id, world.champ.id) == "already"
    world.member.add_roles.assert_awaited_once()
    assert world.guild.fetch_roles.await_count == 2
    assert world.guild.fetch_channels.await_count == 2
    world.guild.create_role.assert_not_awaited()


@pytest.mark.asyncio
async def test_missing_role_never_created_during_grant(world):
    world.roles.remove(world.champ)
    assert await grant_champion_role(world.guild, world.member.id, world.champ.id) == "blocked"
    world.guild.create_role.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["renamed", "duplicates", "new_permissions", "private_channel"])
async def test_grant_rechecks_after_enable_and_does_not_trust_cached_roles(world, change):
    reward_id = await enable_champion_role(world.guild)
    # Existing safe cached representation is deliberately left untouched.
    world.guild.roles = list(world.roles)
    current = Role(world.guild, reward_id, CHAMPION_NAME, 2)
    world.roles[world.roles.index(world.champ)] = current
    if change == "renamed":
        current.name = "Other role"
    elif change == "duplicates":
        world.roles.append(Role(world.guild, 999, CHAMPION_NAME, 2))
    elif change == "new_permissions":
        current.permissions.manage_channels = True
    elif change == "private_channel":
        world.channel.role_overwrites[current.id] = discord.PermissionOverwrite(view_channel=True)
    assert await grant_champion_role(world.guild, world.member.id, reward_id) == "blocked"
    world.member.add_roles.assert_not_awaited()


@pytest.mark.asyncio
async def test_missing_manage_roles_blocks_enable_and_grant_before_api_calls(world):
    world.guild.me.guild_permissions.manage_roles = False
    with pytest.raises(ChampionRoleError, match="Manage Roles"):
        await enable_champion_role(world.guild)
    assert await grant_champion_role(world.guild, world.member.id, world.champ.id) == "blocked"
    world.guild.fetch_roles.assert_not_awaited()
    world.guild.fetch_member.assert_not_awaited()
    world.guild.create_role.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("target", ["departed", "server_owner", "bot", "higher", "cross_guild"])
async def test_invalid_recipient_is_blocked_without_role_changes(world, target):
    member_id = world.member.id
    if target == "departed":
        world.guild.fetch_member.side_effect = api_error(discord.NotFound, 404)
    elif target == "server_owner":
        member_id = world.guild.owner_id
    elif target == "bot":
        world.member.bot = True
    elif target == "higher":
        world.member.top_role = world.guild.me.top_role
    elif target == "cross_guild":
        world.member.guild = NS(id=999)
    expected = "owner_unassignable" if target == "server_owner" else "blocked"
    assert await grant_champion_role(world.guild, member_id, world.champ.id) == expected
    world.member.add_roles.assert_not_awaited()
    world.guild.create_role.assert_not_awaited()
    if target == "server_owner":
        world.guild.fetch_member.assert_not_awaited()
        world.guild.fetch_roles.assert_not_awaited()
        world.guild.fetch_channels.assert_not_awaited()


@pytest.mark.asyncio
async def test_transient_and_permanent_discord_failures_return_different_statuses(world):
    world.guild.fetch_channels.side_effect = api_error(discord.HTTPException, 500)
    assert await grant_champion_role(world.guild, world.member.id, world.champ.id) == "retry"
    with pytest.raises(ChampionRoleError, match="Check the bot"):
        await enable_champion_role(world.guild)
    world.guild.fetch_channels.side_effect = None
    world.member.add_roles.side_effect = api_error(discord.Forbidden, 403)
    assert await grant_champion_role(world.guild, world.member.id, world.champ.id) == "blocked"
    world.member.add_roles.side_effect = api_error(discord.HTTPException, 500)
    assert await grant_champion_role(world.guild, world.member.id, world.champ.id) == "retry"
