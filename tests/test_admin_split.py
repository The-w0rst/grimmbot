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
