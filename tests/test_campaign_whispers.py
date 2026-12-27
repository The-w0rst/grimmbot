import asyncio
import copy
import sqlite3
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
import pytest

from cogs import cyberpunk_campaign_cog as mod
from src.campaign import CampaignStore
from src.campaign_progression import ROUTES
from src.campaign_whispers import WhisperStore, deliver_whisper, whisper_hint, whisper_key


def fixture(tmp_path, monkeypatch, *, guild_id=1, channel_id=2, member_id=3):
    monkeypatch.setattr(mod, "ai_enabled", lambda: False)
    guild = NS(id=guild_id)
    channel = NS(id=channel_id, guild=guild, permissions_for=lambda member: NS(view_channel=True))
    author = NS(id=member_id, guild=guild, bot=False, send=AsyncMock())
    guild.fetch_member = AsyncMock(return_value=author)
    ctx = NS(guild=guild, channel=channel, author=author, send=AsyncMock())
    monkeypatch.setattr(mod, "configured_text_channel", lambda guild, *a: channel)
    store = CampaignStore(tmp_path / "game.sqlite")
    whispers = WhisperStore(tmp_path / "private.sqlite")
    cog = mod.CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True, whispers=whispers)
    store.apply(guild.id, channel.id, author.id, "create", "netrunner", "Untrusted personal story text")
    return ctx, store, whispers, cog


async def command(cog, ctx, mode):
    return await cog.cyber_whispers.callback(cog, ctx, mode)


@pytest.mark.asyncio
async def test_offline_actual_commands_opt_in_auto_dm_and_restart_dedupe(tmp_path, monkeypatch):
    ctx, store, whispers, cog = fixture(tmp_path, monkeypatch)
    await cog.cyber_explore.callback(cog, ctx)
    ctx.author.send.assert_not_awaited()
    await command(cog, ctx, "on")
    await cog.cyber_choose.callback(cog, ctx, "community")
    ctx.author.send.assert_awaited_once()
    body = ctx.author.send.await_args.args[0]
    assert "**Bloom** (relayed by Curse)" in body
    assert "clinic switch" in body and "<#2>" in body
    assert "Untrusted personal story text" not in body
    assert ctx.author.send.await_args.kwargs["allowed_mentions"].to_dict() == discord.AllowedMentions.none().to_dict()
    public = "\n".join(str(call.args[0]) for call in ctx.send.await_args_list)
    assert "clinic switch" not in public and "private story whisper**" not in public
    restarted = mod.CyberpunkCampaignCog(NS(), CampaignStore(store.path), award_campaign=lambda *_: True,
                                         whispers=WhisperStore(whispers.path))
    before = store.load(1, 2)
    ctx.guild.fetch_member.reset_mock()
    await command(restarted, ctx, "request")
    await command(restarted, ctx, "off")
    await command(restarted, ctx, "on")
    await command(restarted, ctx, "request")
    assert ctx.author.send.await_count == 1
    ctx.guild.fetch_member.assert_not_awaited()
    assert store.load(1, 2) == before


@pytest.mark.asyncio
async def test_blocked_dm_is_silent_and_one_attempt_even_concurrently(tmp_path, monkeypatch):
    ctx, store, whispers, cog = fixture(tmp_path, monkeypatch)
    await command(cog, ctx, "on")
    store.apply(1, 2, 3, "choose", "broker")
    before = store.load(1, 2)
    ctx.author.send.side_effect = discord.Forbidden(NS(status=403, reason="Forbidden"), "closed")
    await asyncio.gather(command(cog, ctx, "request"), command(cog, ctx, "request"))
    ctx.author.send.assert_awaited_once()
    assert store.load(1, 2) == before
    first, second = [call.args[0] for call in ctx.send.await_args_list[-2:]]
    assert first == second and "corporate seals" not in first
    key = whisper_key(ctx, before)
    assert not whispers.claim(key, before["chapter"])


@pytest.mark.asyncio
@pytest.mark.parametrize("misroute", ["wrong_member", "wrong_guild", "hidden", "paused", "no_hp", "encounter", "off"])
async def test_invalid_context_does_not_deliver_to_anyone(tmp_path, monkeypatch, misroute):
    ctx, store, whispers, cog = fixture(tmp_path, monkeypatch)
    await command(cog, ctx, "on")
    store.apply(1, 2, 3, "choose", "broker")
    if misroute == "wrong_member":
        ctx.guild.fetch_member.return_value = NS(id=999, guild=ctx.guild, bot=False, send=AsyncMock())
    elif misroute == "wrong_guild":
        ctx.guild.fetch_member.return_value = NS(id=3, guild=NS(id=99), bot=False, send=AsyncMock())
    elif misroute == "hidden":
        ctx.channel.permissions_for = lambda member: NS(view_channel=False)
    elif misroute == "paused":
        store.apply(1, 2, 3, "pause")
    elif misroute == "no_hp":
        state = store.load(1, 2)
        state["players"]["3"]["hp"] = 0
        with store._connect() as conn:
            store._save(conn, 1, 2, state)
    elif misroute == "encounter":
        state = store.load(1, 2)
        state["encounter"] = {"name": "Not trusted"}
        with store._connect() as conn:
            store._save(conn, 1, 2, state)
    elif misroute == "off":
        await command(cog, ctx, "off")
    await command(cog, ctx, "request")
    ctx.author.send.assert_not_awaited()
    ctx.guild.fetch_member.return_value.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_cross_guild_campaign_reset_and_cleanup(tmp_path, monkeypatch):
    ctx, store, whispers, cog = fixture(tmp_path, monkeypatch)
    await command(cog, ctx, "on")
    store.apply(1, 2, 3, "choose", "community")
    old = store.load(1, 2)
    old_key = whisper_key(ctx, old)
    await deliver_whisper(ctx, store, whispers, old)
    assert ctx.author.send.await_count == 1
    new = copy.deepcopy(old)
    new["campaign_id"] = "new-campaign"
    with store._connect() as conn:
        store._save(conn, 1, 2, new)
    assert not whispers.enabled(whisper_key(ctx, new))
    await deliver_whisper(ctx, store, whispers, old)
    await deliver_whisper(ctx, store, whispers, new)
    assert ctx.author.send.await_count == 1
    assert not whispers.enabled(("44", "2", old["campaign_id"], "3"))
    await cog.on_member_remove(ctx.author)
    assert not whispers.enabled(old_key)
    await command(cog, ctx, "on")
    assert whispers.enabled(whisper_key(ctx, new))
    await cog.on_guild_remove(ctx.guild)
    assert not whispers.enabled(whisper_key(ctx, new))
    with sqlite3.connect(whispers.path) as conn:
        assert conn.execute("SELECT count(*) FROM whisper_preferences").fetchone()[0] == 0


def test_templates_all_chapters_routes_and_no_raw_data(tmp_path):
    store = CampaignStore(tmp_path / "game.sqlite")
    _, state = store.apply(1, 2, 3, "create", "netrunner", "private background")
    assert whisper_hint(state, 3) is None
    outputs = []
    for chapter, routes in enumerate(ROUTES):
        state["chapter"] = chapter
        state["scene"] = "user-provided secret <@123>"
        for route in routes:
            state["routes"][str(chapter)] = route
            output = whisper_hint(state, 3)
            assert output and f"Chapter {chapter + 1}" in output
            assert "private background" not in output and "user-provided" not in output and "<@" not in output
            outputs.append(output)
    assert len(set(outputs)) == 10
    state["chapter"] = len(ROUTES)
    assert whisper_hint(state, 3) is None
