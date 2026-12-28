from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import asyncio

import pytest

from cogs.character_bond_cog import CharacterBondCog
from cogs.cyberpunk_campaign_cog import CyberpunkCampaignCog
from src.campaign import CampaignStore
from src.character_bonds import CharacterBonds
from src.scoped_controls import ControlRegistry, make_controls


class Fixed:
    def randint(self, low, high):
        return low


def context():
    return NS(guild=NS(id=1, emojis=[]), channel=NS(id=2, send=AsyncMock()), author=NS(id=3, bot=False), send=AsyncMock())


def interaction(ctx, *, actor=None, guild=None, channel=None, permitted=True):
    return NS(guild=guild or ctx.guild, channel=channel or ctx.channel, user=actor or ctx.author,
              permissions=NS(view_channel=True, send_messages=permitted),
              response=NS(defer=AsyncMock(), send_message=AsyncMock()), followup=NS(send=AsyncMock()))


@pytest.mark.asyncio
async def test_view_checks_and_single_claim():
    ctx = context()
    registry = ControlRegistry(limit=1)
    handle = AsyncMock()
    view = make_controls(ctx, [('x', 'Action')], handle, registry)
    for inter in (interaction(ctx, actor=NS(id=4)), interaction(ctx, guild=NS(id=99)),
                  interaction(ctx, channel=NS(id=99)), interaction(ctx, permitted=False)):
        await view.submit(inter, 'x')
        assert inter.response.send_message.await_args.kwargs['ephemeral']
    unavailable = interaction(ctx)
    unavailable.app_permissions = NS(view_channel=True, send_messages=False)
    await view.submit(unavailable, "x")
    assert unavailable.response.send_message.await_args.kwargs["ephemeral"]
    assert not handle.called
    first, second = interaction(ctx), interaction(ctx)
    await asyncio.gather(view.children[0].callback(first), view.children[0].callback(second))
    assert handle.await_count == 1
    a = make_controls(ctx, [('x', 'Action')], handle, registry)
    b = make_controls(ctx, [('x', 'Action')], handle, registry)
    old = interaction(ctx)
    await a.submit(old, 'x')
    assert old.response.send_message.await_args.kwargs['ephemeral']
    b.expires = 0
    stale = interaction(ctx)
    await b.submit(stale, 'x')
    assert stale.response.send_message.called
    registry.close()


@pytest.mark.asyncio
async def test_campaign_status_menu_private_inventory_and_stale_turn(tmp_path, monkeypatch):
    ctx = context()
    store = CampaignStore(tmp_path / 'campaign.sqlite3', Fixed())
    cog = CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True)
    monkeypatch.setattr('cogs.cyberpunk_campaign_cog.configured_text_channel', lambda *a: ctx.channel)
    await cog.cyber_create.callback(cog, ctx, 'solo', background='')
    await cog.cyber_status.callback(cog, ctx)
    view = ctx.send.await_args.kwargs['view']
    assert 'explore' in view.options
    before = store.load(1, 2)
    inter = interaction(ctx)
    await view.submit(inter, 'inventory')
    assert inter.followup.send.await_args.kwargs['ephemeral']
    assert 'Inventory:' in inter.followup.send.await_args.args[0]
    assert 'glitch_chip' not in inter.followup.send.await_args.args[0]
    assert store.load(1, 2) == before
    assert not ctx.channel.send.called
    await cog.cyber_status.callback(cog, ctx)
    stale = ctx.send.await_args.kwargs['view']
    store.apply(1, 2, 3, 'fight', 'standard')
    before = store.load(1, 2)
    inter = interaction(ctx)
    await stale.submit(inter, 'explore')
    assert 'no longer available' in inter.followup.send.await_args.args[0].lower()
    assert store.load(1, 2) == before
    await cog.cyber_status.callback(cog, ctx)
    active = ctx.send.await_args.kwargs['view']
    assert 'fight:guarded' in active.options
    inter = interaction(ctx)
    await active.submit(inter, 'fight:guarded')
    assert store.load(1, 2)['revision'] > before['revision']
    assert ctx.channel.send.called
    assert inter.followup.send.await_args.kwargs['ephemeral']
    cog.cog_unload()


@pytest.mark.asyncio
async def test_bond_select_and_choice_with_generation_guard(tmp_path):
    ctx = context()
    store = CharacterBonds(tmp_path / 'bond.sqlite3')
    cog = CharacterBondCog(NS(squad_persona='grimm'), store)
    assert store.join(1, 3, 'grimm')
    await cog.scene.callback(cog, ctx)
    menu = ctx.send.await_args.kwargs['view']
    assert menu.options
    scene_id = next(iter(menu.options))
    inter = interaction(ctx)
    await menu.submit(inter, scene_id)
    preview = ctx.channel.send.await_args.kwargs['view']
    assert set(preview.options) == {'a', 'b'}
    await preview.children[1].callback(interaction(ctx))
    assert scene_id in store.get(1, 3, 'grimm').completed_scenes
    await cog.scene.callback(cog, ctx)
    menu = ctx.send.await_args.kwargs['view']
    assert store.leave(1, 3, 'grimm') and store.join(1, 3, 'grimm')
    stale = interaction(ctx)
    await menu.submit(stale, scene_id)
    assert 'changed' in stale.followup.send.await_args.args[0]
    assert not store.get(1, 3, 'grimm').completed_scenes
    cog.cog_unload()


@pytest.mark.asyncio
async def test_retirement_removes_only_original_components():
    ctx = context()
    registry = ControlRegistry()
    handle = AsyncMock()

    def message(message_id):
        return NS(id=message_id, channel=ctx.channel, edit=AsyncMock())

    async def drain():
        if registry.edits:
            await asyncio.gather(*registry.edits)

    old = make_controls(ctx, [('x', 'Action')], handle, registry)
    old_message = message(20)
    old.bind_message(old_message)
    fresh = make_controls(ctx, [('x', 'Action')], handle, registry)
    fresh_message = message(21)
    fresh.bind_message(fresh_message)
    await drain()
    old_message.edit.assert_awaited_once_with(view=None)
    fresh_message.edit.assert_not_called()

    inter = interaction(ctx)
    inter.message = message(22)  # This message was not returned by the original send.
    await fresh.submit(inter, 'x')
    await drain()
    fresh_message.edit.assert_awaited_once_with(view=None)
    inter.message.edit.assert_not_called()
    inter.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    assert handle.await_count == 1

    # Replacement while sending does not accidentally clear the replacement.
    late = make_controls(ctx, [('x', 'Action')], handle, registry)
    newest = make_controls(ctx, [('x', 'Action')], handle, registry)
    late_message, newest_message = message(23), message(24)
    newest.bind_message(newest_message)
    late.bind_message(late_message)
    await drain()
    late_message.edit.assert_awaited_once_with(view=None)
    newest_message.edit.assert_not_called()
    await newest.on_timeout()
    await drain()
    newest_message.edit.assert_awaited_once_with(view=None)
    assert not registry.views


@pytest.mark.asyncio
async def test_outside_combat_noncurrent_and_downed_healing_buttons(tmp_path):
    ctx = context()
    store = CampaignStore(tmp_path / 'campaign.sqlite3', Fixed())
    cog = CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True)
    store.apply(1, 2, 3, 'create', 'solo', '')
    _, state = store.apply(1, 2, 4, 'create', 'netrunner', '')
    state['turn'] = '4'
    player = state['players']['3']
    player['hp'] = 1
    view = cog._campaign_controls(ctx, state)
    assert 'heal:medkit' in view.options
    assert 'fight:standard' not in view.options
    player['hp'] = 0
    view = cog._campaign_controls(ctx, state)
    assert 'heal:medkit' in view.options
    state['encounter'] = {'name': 'test'}
    view = cog._campaign_controls(ctx, state)
    assert 'heal:medkit' not in view.options
    cog.cog_unload()


@pytest.mark.asyncio
async def test_sent_status_messages_are_bound_and_retired(tmp_path):
    ctx = context()
    store = CampaignStore(tmp_path / 'campaign.sqlite3', Fixed())
    cog = CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True)
    store.apply(1, 2, 3, 'create', 'solo', '')
    first = NS(id=30, channel=ctx.channel, edit=AsyncMock())
    second = NS(id=31, channel=ctx.channel, edit=AsyncMock())
    ctx.send.return_value = first
    await cog.cyber_status.callback(cog, ctx)
    ctx.send.return_value = second
    await cog.cyber_status.callback(cog, ctx)
    if cog.controls.edits:
        await asyncio.gather(*cog.controls.edits)
    first.edit.assert_awaited_once_with(view=None)
    second.edit.assert_not_called()
    cog.cog_unload()
    if cog.controls.edits:
        await asyncio.gather(*cog.controls.edits)
    second.edit.assert_awaited_once_with(view=None)
