from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from src import command_routing as route, server_layout as layout
from cogs import welcome_cog as welcome


def test_administrative_and_public_ownership(monkeypatch):
    assert route.owner_for('!', 'permissions') == 'goon'
    assert route.owner_for('!', 'setupserver') == 'goon'
    assert route.owner_for('~', 'health') == 'goon'
    assert route.owner_for('!', 'dj') == route.owner_for('*', 'dj') == 'bloom'
    assert route.owner_for('?', 'sushi') == 'curse'
    assert route.owner_for('!', 'squadchat') == 'grimm'
    assert route.owner_for('?', 'chat') == 'curse'
    assert set(route.GOON_COGS).isdisjoint(set().union(*map(set, route.PERSONA_COGS.values())))
    assert 'goon_cog' not in route.GOON_COGS
    logs = NS(id=111)
    guild = NS()
    monkeypatch.setattr(route, 'private_logs', lambda guild: logs)
    admin = NS(bot=False, guild_permissions=NS(administrator=True))
    member = NS(bot=False, guild_permissions=NS(administrator=False))
    ctx = NS(guild=guild, author=admin, channel=logs, command=NS(name='health'))
    assert route.admin_context(ctx)
    ctx.channel = NS(id=222)
    assert not route.admin_context(ctx)
    ctx.channel = logs
    ctx.author = member
    assert not route.admin_context(ctx)
    ctx.guild = None
    assert not route.admin_context(ctx)
    ctx.guild, ctx.author = guild, admin
    monkeypatch.setattr(route, 'private_logs', lambda guild: None)
    assert not route.admin_context(ctx)
    ctx.command = NS(name='setupserver')
    assert route.admin_context(ctx)


@pytest.mark.asyncio
async def test_three_greeters_one_member_assignment_and_no_reconnect_repeat(monkeypatch):
    channel = NS(send=AsyncMock(), permissions_for=lambda _: NS(send_messages=True))
    playground = NS(send=AsyncMock(), permissions_for=lambda _: NS(send_messages=True))
    guild = NS(id=123, me=NS(), roles=[NS(name='Member')])
    member = NS(bot=False, display_name='Tester', guild=guild, roles=[], add_roles=AsyncMock())
    monkeypatch.setenv('INSTALL_PROFILE', 'Full squad')
    monkeypatch.setattr(welcome, 'configured_text_channel', lambda g, key, fallback: playground if key == 'bot-playground' else channel)
    newcomer_assignment = AsyncMock()
    monkeypatch.setattr(welcome, 'assign_newcomer', newcomer_assignment)
    greeters = [welcome.WelcomeCog(NS(squad_persona=p, guilds=[guild])) for p in ('grimm', 'bloom', 'curse')]
    for cog in greeters:
        await cog.on_ready()
        await cog.on_ready()
        await cog.on_member_join(member)
    assert channel.send.await_count == 3
    newcomer_assignment.assert_awaited_once_with(member)
    member.add_roles.assert_not_awaited()
    text = [call.args[0] for call in channel.send.await_args_list]
    assert all(any(name in line for line in text) for name in ('Grimm', 'Bloom', 'Curse'))
    member.bot = True
    await greeters[0].on_member_join(member)
    assert channel.send.await_count == 3
    monkeypatch.setattr(welcome, 'configured_text_channel', lambda *a: None)
    member.bot = False
    await greeters[0].on_member_join(member)
    assert channel.send.await_count == 3


def test_booster_uses_managed_role_without_touching_duplicate():
    old = NS(name='Server Booster', id=1)
    managed = NS(name='Server Booster', id=2)
    guild = NS(roles=[old, managed], premium_subscriber_role=managed, name='Goon Squad', categories=[])
    template = {'roles': ['Server booster'], 'categories': {}, 'server_name': 'Goon Squad'}
    assert layout.plan_layout(guild, template, 'fresh') == []
    assert layout.capture_layout(guild, template)['roles']['Server booster'] == 2
    guild.premium_subscriber_role = None
    with pytest.raises(ValueError):
        layout.plan_layout(guild, template, 'fresh')


def test_one_shared_chatter_roll():
    from collections import Counter
    results = Counter(route.random_chatter_owner(i) for i in range(10000))
    assert 1200 <= 10000 - results[None] <= 1800
    assert all(results[name] > 350 for name in ('grimm', 'bloom', 'curse'))
    assert results['goon'] == 0
    assert route.random_chatter_owner(12345) == route.random_chatter_owner(12345)


def private_logs_world(monkeypatch):
    """Emulate grants to roles and direct members, including uncached targets."""
    import discord
    from dataclasses import dataclass

    @dataclass(eq=False)
    class Role:
        id: int
        name: str
        permissions: discord.Permissions
        managed: bool = False
        tags: object = None

    @dataclass(eq=False)
    class Member:
        id: int
        roles: tuple = ()
        bot: bool = False
        guild_permissions: discord.Permissions = None

    roles = [Role(1, "@everyone", discord.Permissions.none()),
             Role(2, "Staff", discord.Permissions.none()),
             Role(3, "Member", discord.Permissions.none()),
             Role(4, "Goons", discord.Permissions.none()),
             Role(5, "Goonets", discord.Permissions.none()),
             Role(6, "Friends", discord.Permissions.none()),
             Role(7, "Admin", discord.Permissions(administrator=True)),
             Role(8, "Bloom role", discord.Permissions.none(), True, NS(bot_id=20))]
    everyone, staff, member, goon_role, goonet, friends, admin_role, bloom_role = roles
    goon = Member(10, bot=True)
    bloom = Member(20, bot=True)
    ordinary = Member(11, roles=(member,), guild_permissions=discord.Permissions.none())
    administrator = Member(12, roles=(admin_role,), guild_permissions=discord.Permissions(administrator=True))
    staff_member = Member(13, roles=(staff,), guild_permissions=discord.Permissions.none())
    guild = NS(id=1, roles=roles, default_role=everyone, me=goon, owner_id=99,
               get_member=lambda id_: {10: goon, 11: ordinary, 12: administrator, 13: staff_member}.get(id_))
    logs = NS(id=100, name="bot-logs", guild=guild, type=discord.ChannelType.text)
    logs.overwrites = {
        everyone: discord.PermissionOverwrite(view_channel=False),
        staff: discord.PermissionOverwrite(view_channel=True),
        goon: discord.PermissionOverwrite(view_channel=True),
        bloom: discord.PermissionOverwrite(view_channel=True),
        bloom_role: discord.PermissionOverwrite(view_channel=True),
    }
    logs.permissions_for = lambda target: NS(view_channel=(
        getattr(getattr(target, "permissions", None), "administrator", False)
        or getattr(logs.overwrites.get(target), "view_channel", False) is True
    ))
    monkeypatch.setenv("BLOOM_APPLICATION_ID", str(bloom.id))
    monkeypatch.setattr(layout, "configured_text_channel", lambda g, key, _: logs if key == 'bot-logs' else None)
    return NS(guild=guild, logs=logs, staff=staff, ordinary=ordinary, administrator=administrator,
              staff_member=staff_member, everyone=everyone, member=member, goon_role=goon_role,
              goonet=goonet, friends=friends, bloom=bloom)


@pytest.mark.parametrize("role_name", ["member", "goon_role", "goonet", "friends"])
def test_private_logs_refuses_any_nonstaff_role_view(monkeypatch, role_name):
    import discord

    world = private_logs_world(monkeypatch)
    assert route.private_logs(world.guild) is world.logs
    role = getattr(world, role_name)
    world.logs.overwrites[role] = discord.PermissionOverwrite(view_channel=True)
    assert route.private_logs(world.guild) is None


def test_private_logs_refuses_direct_ordinary_or_unknown_member_grant(monkeypatch):
    import discord

    world = private_logs_world(monkeypatch)
    assert route.private_logs(world.guild) is world.logs
    world.logs.overwrites[world.staff_member] = discord.PermissionOverwrite(view_channel=True)
    assert route.private_logs(world.guild) is world.logs
    world.logs.overwrites[world.administrator] = discord.PermissionOverwrite(view_channel=True)
    assert route.private_logs(world.guild) is world.logs
    world.logs.overwrites[world.ordinary] = discord.PermissionOverwrite(view_channel=True)
    assert route.private_logs(world.guild) is None
    del world.logs.overwrites[world.ordinary]
    world.logs.overwrites[discord.Object(id=5555)] = discord.PermissionOverwrite(view_channel=True)
    assert route.private_logs(world.guild) is None


def test_unsafe_private_logs_allow_only_setup_repair(monkeypatch):
    import discord

    world = private_logs_world(monkeypatch)
    ctx = NS(guild=world.guild, author=world.administrator, channel=world.logs, command=NS(name="health"))
    assert route.admin_context(ctx)
    ctx.author = world.staff_member  # Staff without Administrator is not an operator.
    assert not route.admin_context(ctx)
    ctx.author = world.administrator
    world.logs.overwrites[world.goon_role] = discord.PermissionOverwrite(view_channel=True)
    assert not route.admin_context(ctx)
    ctx.command = NS(name="apply", root_parent=NS(name="setupserver"))
    assert route.admin_context(ctx)


def test_renamed_unsafe_management_channel_stays_excluded_from_chatter(monkeypatch):
    import discord

    world = private_logs_world(monkeypatch)
    world.logs.name = "renamed-management"
    world.logs.overwrites[world.member] = discord.PermissionOverwrite(view_channel=True)
    assert route.private_logs(world.guild) is None
    message = NS(guild=world.guild, author=world.ordinary, channel=world.logs, content="hello")
    monkeypatch.setattr("src.member_channels.pending_arrival", lambda *_: False)
    assert not route.public_chatter_allowed(message)
