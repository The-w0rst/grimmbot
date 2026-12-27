import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from cogs import reaction_roles_cog as rr
from src import command_routing
from src.reaction_role_store import Binding, ReactionRoleStore


def readable():
    return discord.Permissions(view_channel=True, read_message_history=True, add_reactions=True)


class Role:
    def __init__(self, guild, id_, name, position, permissions=None, managed=False):
        self.guild, self.id, self.name, self.position = guild, id_, name, position
        self.permissions = permissions if permissions is not None else discord.Permissions.none()
        self.managed = managed

    def __ge__(self, other):
        return self.position >= other.position

    def is_default(self):
        return self.id == self.guild.id


class Channel:
    def __init__(self, guild, id_, name, public=False):
        self.guild, self.id, self.name = guild, id_, name
        self.type = discord.ChannelType.text
        self.mention = f"<#{id_}>"
        self.role_perms = {guild.default_role.id: discord.Permissions.none()}
        if public:
            self.role_perms[guild.member_role.id] = readable()
        self.overwrites = {}
        self.message = NS(id=555, jump_url="https://discord.com/channels/1/21/555",
                          add_reaction=AsyncMock(), delete=AsyncMock())
        self.send = AsyncMock(return_value=self.message)
        self.bot_perms = discord.Permissions.all()

    def permissions_for(self, obj):
        if obj is self.guild.me:
            return self.bot_perms
        if obj is self.guild.author:
            return discord.Permissions.all()
        if isinstance(obj, Role):
            return self.role_perms.get(obj.id, discord.Permissions.none())
        return self.permissions_for(self.guild.member_role)

    def overwrites_for(self, role):
        return self.overwrites.get(role.id, discord.PermissionOverwrite())


@pytest.fixture
def world(tmp_path, monkeypatch):
    guild = NS(id=1, owner_id=2)
    guild.default_role = Role(guild, 1, "@everyone", 0)
    guild.member_role = Role(guild, 3, "Member", 1)
    role = Role(guild, 4, "Arcade Fans", 2)
    top = Role(guild, 5, "GoonBot", 10, managed=True)
    admin_top = Role(guild, 6, "Administrator", 11)
    guild.roles = [guild.default_role, guild.member_role, role, top, admin_top]
    guild.me = NS(id=50, bot=True, top_role=top, guild_permissions=discord.Permissions(manage_roles=True))
    guild.author = NS(id=2, bot=False, top_role=admin_top, guild_permissions=discord.Permissions(administrator=True))
    guild.member = NS(id=8, guild=guild, bot=False, roles=[guild.member_role],
                      add_roles=AsyncMock(), remove_roles=AsyncMock())
    guild.logs = Channel(guild, 20, "bot-logs")
    guild.public = Channel(guild, 21, "non-gooning", public=True)
    guild.private = Channel(guild, 22, "royalty-chat")
    guild.channels = [guild.logs, guild.public, guild.private]
    guild.text_channels = guild.channels
    guild.get_channel = lambda id_: next((channel for channel in guild.channels if channel.id == id_), None)
    guild.get_role = lambda id_: next((item for item in guild.roles if item.id == id_), None)
    guild.get_member = Mock(return_value=None)
    guild.fetch_member = AsyncMock(return_value=guild.member)
    bot = NS(get_guild=Mock(side_effect=lambda id_: guild if id_ == guild.id else None))
    ctx = NS(guild=guild, author=guild.author, channel=guild.logs, send=AsyncMock())
    monkeypatch.setattr(rr, "audit_action", Mock(return_value=True))
    monkeypatch.setattr(command_routing, "private_logs", lambda g: g.logs)
    monkeypatch.setattr(rr, "configured_text_channel", lambda g, key, fallback: next(
        (channel for channel in g.channels if channel.name == fallback), None
    ))
    db = tmp_path / "reaction_roles.sqlite3"
    cog = rr.ReactionRolesCog(bot, rr.ReactionRoleStore(db))
    return NS(guild=guild, bot=bot, ctx=ctx, role=role, cog=cog, db=db)


async def create(world):
    await world.cog.reactrole.callback(world.cog, world.ctx, world.guild.public, world.role, text="Pick this role!")


def payload(world, **kwargs):
    base = dict(guild_id=1, channel_id=21, message_id=555, emoji=rr.REACTION,
                user_id=world.guild.member.id, member=world.guild.member)
    base.update(kwargs)
    return NS(**base)


@pytest.mark.asyncio
async def test_signup_posts_to_member_channel_and_survives_restart(world):
    await create(world)
    world.guild.public.send.assert_awaited_once()
    body = world.guild.public.send.await_args.args[0]
    assert "Pick this role!" in body and "Arcade Fans" in body and rr.REACTION in body
    mentions = world.guild.public.send.await_args.kwargs["allowed_mentions"]
    assert not mentions.everyone and not mentions.roles and not mentions.users
    world.guild.public.message.add_reaction.assert_awaited_once_with(rr.REACTION)
    world.ctx.send.assert_awaited_once()
    assert world.guild.public.message.jump_url in world.ctx.send.await_args.args[0]

    # A new cog instance has no in-memory signup, but reads the saved mapping.
    restarted = rr.ReactionRolesCog(world.bot, ReactionRoleStore(world.db))
    assert restarted.store.get(1, 21, 555) == Binding(1, 21, 555, 4)
    await restarted.on_raw_reaction_add(payload(world))
    world.guild.member.add_roles.assert_awaited_once_with(world.role, reason="Self-assigned by reaction-role signup")

    # Removal has no payload Member; a stale cached member must not suppress removal.
    world.guild.member.roles.append(world.role)
    world.guild.get_member.return_value = NS(roles=[world.guild.member_role])
    await restarted.on_raw_reaction_remove(payload(world, member=None))
    world.guild.fetch_member.assert_awaited_once_with(world.guild.member.id)
    world.guild.member.remove_roles.assert_awaited_once_with(world.role, reason="Reaction-role signup removed")
    assert rr.audit_action.call_count == 3
    assert [call.args[0] for call in rr.audit_action.call_args_list] == [
        "reaction_role_signup", "reaction_role_added", "reaction_role_removed",
    ]
    for call in rr.audit_action.call_args_list:
        assert call.args[1] == world.guild.id and call.kwargs["role_id"] == world.role.id
        assert call.kwargs["channel_id"] == world.guild.public.id
        assert call.kwargs["message_id"] == world.guild.public.message.id
    assert rr.audit_action.call_args_list[0].kwargs["actor_id"] == world.guild.author.id
    assert rr.audit_action.call_args_list[-1].kwargs["actor_id"] == world.guild.member.id
    assert rr.audit_action.call_args_list[-1].kwargs["target_id"] == world.guild.member.id


@pytest.mark.asyncio
async def test_fast_add_then_remove_waits_for_add_to_finish(world):
    await create(world)
    started, finish = asyncio.Event(), asyncio.Event()

    async def delayed_add(*args, **kwargs):
        started.set()
        await finish.wait()
        world.guild.member.roles.append(world.role)

    world.guild.member.add_roles.side_effect = delayed_add
    added = asyncio.create_task(world.cog.on_raw_reaction_add(payload(world)))
    await asyncio.wait_for(started.wait(), timeout=2)
    removed = asyncio.create_task(world.cog.on_raw_reaction_remove(payload(world, member=None)))
    await asyncio.sleep(0)
    world.guild.fetch_member.assert_not_awaited()
    finish.set()
    await asyncio.wait_for(asyncio.gather(added, removed), timeout=2)
    world.guild.fetch_member.assert_awaited_once()
    world.guild.member.remove_roles.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("wrong", [
    {"guild_id": None}, {"guild_id": 999}, {"channel_id": 20}, {"message_id": 999}, {"emoji": "x"}
])
async def test_events_are_scoped_to_exact_guild_channel_message_and_emoji(world, wrong):
    await create(world)
    await world.cog.on_raw_reaction_add(payload(world, **wrong))
    world.guild.member.roles.append(world.role)
    await world.cog.on_raw_reaction_remove(payload(world, **wrong))
    world.guild.member.add_roles.assert_not_awaited()
    world.guild.member.remove_roles.assert_not_awaited()


@pytest.mark.asyncio
async def test_bot_reactions_ignored_and_duplicate_add_is_idempotent(world):
    await create(world)
    world.guild.member.bot = True
    await world.cog.on_raw_reaction_add(payload(world))
    world.guild.member.add_roles.assert_not_awaited()
    world.guild.member.bot = False
    world.guild.member.roles.append(world.role)
    await world.cog.on_raw_reaction_add(payload(world))
    world.guild.member.add_roles.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("destination", ["logs", "private", "wrong-guild", "voice"])
async def test_refuses_private_or_cross_server_or_nontext_destination(world, destination):
    guild = world.guild
    if destination == "wrong-guild":
        destination_channel = Channel(NS(id=999, default_role=guild.default_role, member_role=guild.member_role), 90, "public", True)
    elif destination == "voice":
        destination_channel = guild.public
        destination_channel.type = discord.ChannelType.voice
    else:
        destination_channel = getattr(guild, destination)
        # Even an accidentally exposed staff/royalty channel is excluded.
        destination_channel.role_perms[guild.member_role.id] = readable()
    await world.cog.reactrole.callback(world.cog, world.ctx, destination_channel, world.role, text="wrong target")
    destination_channel.send.assert_not_awaited()
    world.ctx.send.assert_awaited_once()
    assert not world.db.exists()


@pytest.mark.asyncio
async def test_admin_invocation_stays_in_private_logs(world):
    world.ctx.channel = world.guild.public
    await create(world)
    world.guild.public.send.assert_not_awaited()
    world.ctx.send.assert_not_awaited()
    world.ctx.channel = world.guild.logs
    world.ctx.author.guild_permissions = discord.Permissions(manage_roles=True)
    await create(world)
    world.guild.public.send.assert_not_awaited()
    world.ctx.send.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("unsafe", [
    "staff", "royalty", "member", "shield", "blessing", "cursed", "managed", "admin", "goons", "goonets",
    "mute_members", "private_access", "channel_manage", "hierarchy", "welcome_send",
])
async def test_unsafe_roles_rejected_on_creation(world, unsafe):
    role = world.role
    protected = {"staff": "Staff", "royalty": "Royalty", "member": "Member", "goons": "Goons", "goonets": "Goonets", "shield": "Grimm's Shield",
                 "blessing": "Bloom's Blessing", "cursed": "Cursed"}
    if unsafe == "member":
        world.role = world.guild.member_role
    elif unsafe in protected:
        role.name = protected[unsafe]
    elif unsafe == "managed":
        role.managed = True
    elif unsafe == "admin":
        role.permissions.administrator = True
    elif unsafe == "mute_members":
        role.permissions.mute_members = True
    elif unsafe == "private_access":
        world.guild.private.role_perms[role.id] = readable()
    elif unsafe == "channel_manage":
        world.guild.public.overwrites[role.id] = discord.PermissionOverwrite(manage_messages=True)
    elif unsafe == "welcome_send":
        welcome = Channel(world.guild, 23, "new-here", public=True)
        welcome.overwrites[role.id] = discord.PermissionOverwrite(send_messages=True)
        world.guild.channels.append(welcome)
    elif unsafe == "hierarchy":
        role.position = world.guild.me.top_role.position
    await create(world)
    world.guild.public.send.assert_not_awaited()
    assert not world.db.exists()
    assert "non-privileged" in world.ctx.send.await_args.args[0]


@pytest.mark.asyncio
async def test_reaction_revalidates_role_and_channel_after_setup(world):
    await create(world)
    world.role.permissions.manage_channels = True
    await world.cog.on_raw_reaction_add(payload(world))
    world.guild.member.add_roles.assert_not_awaited()
    world.role.permissions.manage_channels = False
    world.guild.public.role_perms[world.guild.member_role.id] = discord.Permissions.none()
    await world.cog.on_raw_reaction_add(payload(world))
    world.guild.member.add_roles.assert_not_awaited()


@pytest.mark.asyncio
async def test_seed_reaction_failure_rolls_back_new_message_and_binding(world):
    world.guild.public.message.add_reaction.side_effect = discord.HTTPException(NS(status=403, reason="denied"), "denied")
    await create(world)
    world.guild.public.message.delete.assert_awaited_once()
    assert world.cog.store.get(1, 21, 555) is None
    assert "could not be completed" in world.ctx.send.await_args.args[0]


@pytest.mark.asyncio
async def test_message_and_role_deletion_forget_only_scoped_bindings(world):
    await create(world)
    wrong = NS(guild_id=999, channel_id=21, message_id=555)
    await world.cog.on_raw_message_delete(wrong)
    assert world.cog.store.get(1, 21, 555)
    await world.cog.on_raw_message_delete(NS(guild_id=1, channel_id=21, message_id=555))
    assert not world.cog.store.get(1, 21, 555)
    world.cog.store.put(Binding(1, 21, 555, 4))
    world.cog.store.put(Binding(1, 21, 556, 4))
    world.cog.store.put(Binding(2, 31, 557, 4))
    await world.cog.on_raw_bulk_message_delete(NS(guild_id=1, channel_id=21, message_ids={555, 888}))
    assert not world.cog.store.get(1, 21, 555)
    assert world.cog.store.get(1, 21, 556)
    assert world.cog.store.get(2, 31, 557)
    await world.cog.on_guild_role_delete(world.role)
    assert not world.cog.store.get(1, 21, 556)
    assert world.cog.store.get(2, 31, 557)
