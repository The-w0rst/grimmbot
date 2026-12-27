from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs import owner_gift_cog as mod
from src.gift_schedule import GiftSchedule
from src.command_help import _restrictions


@pytest.mark.asyncio
async def test_server_owner_grant_only_and_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "admin_context", lambda ctx: ctx.channel.name == "bot-logs")
    events = []
    monkeypatch.setattr(mod, "audit_action", lambda *a, **k: events.append((a, k)) or True)
    store = GiftSchedule(tmp_path / "gifts.sqlite3")
    cog = mod.OwnerGiftCog(None, store)
    guild = NS(id=1, owner_id=10)
    ctx = NS(guild=guild, author=NS(id=11, bot=False, guild_permissions=NS(administrator=True)),
             channel=NS(name="bot-logs"), message=NS(id=55), send=AsyncMock())
    member = NS(guild=guild, id=12, display_name="test member", bot=False)
    assert not mod.server_owner_only(ctx)
    await cog.giftgrant.callback(cog, ctx, member, "rare", item="Moon token")
    assert not store.path.exists()
    ctx.author.id = 10
    assert mod.server_owner_only(ctx)
    ctx.channel.name = "bot-playground"
    await cog.giftgrant.callback(cog, ctx, member, "rare", item="Moon token")
    assert not store.path.exists()
    ctx.channel.name = "bot-logs"
    await cog.giftgrant.callback(cog, ctx, member, "legendary", item="Moon token")
    rows = store.collection(1, 12, "owner")
    assert rows[0][:4] == ("owner", "Moon token", "legendary", 1)
    await cog.giftgrant.callback(cog, ctx, member, "legendary", item="Moon token")
    assert store.collection(1, 12, "owner") == rows and len(events) == 1
    assert "server owner only" in _restrictions(cog.giftgrant, "goon")
    assert not store.collection(2, 12)
    assert not store.collection(1, 10)


@pytest.mark.asyncio
async def test_grant_rejects_bots_cross_guild_and_invalid_gifts(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "admin_context", lambda _: True)
    store = GiftSchedule(tmp_path / "gifts.sqlite3")
    guild = NS(id=1, owner_id=10)
    ctx = NS(guild=guild, author=NS(id=10, bot=False), channel=NS(name="bot-logs"),
             message=NS(id=56), send=AsyncMock())
    cog = mod.OwnerGiftCog(None, store)
    member = NS(guild=guild, id=12, display_name="test", bot=True)
    await cog.giftgrant.callback(cog, ctx, member, "rare", item="Moon")
    member.bot = False
    member.guild = NS(id=2)
    await cog.giftgrant.callback(cog, ctx, member, "rare", item="Moon")
    member.guild = guild
    await cog.giftgrant.callback(cog, ctx, member, "unknown", item="Moon")
    await cog.giftgrant.callback(cog, ctx, member, "rare", item="x" * 66)
    await cog.giftgrant.callback(cog, ctx, member, "rare", item="bad\nline")
    assert not store.path.exists()


@pytest.mark.asyncio
async def test_owner_collection_is_private_and_scoped(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "admin_context", lambda ctx: ctx.channel.name == "bot-logs")
    store = GiftSchedule(tmp_path / "gifts.sqlite3")
    store.grant_owner(1, 12, 1, "Moon Token", "rare")
    store.grant_owner(2, 12, 2, "Other Server", "common")
    guild = NS(id=1, owner_id=10)
    ctx = NS(guild=guild, author=NS(id=11, bot=False, send=AsyncMock()),
             channel=NS(name="bot-logs"), send=AsyncMock())
    member = NS(guild=guild, id=12, display_name="Test member", bot=False)
    cog = mod.OwnerGiftCog(None, store)
    await cog.ownercollection.callback(cog, ctx, member)
    assert not ctx.author.send.called
    ctx.author.id = 10
    ctx.channel.name = "bot-playground"
    await cog.ownercollection.callback(cog, ctx, member)
    assert not ctx.author.send.called
    ctx.channel.name = "bot-logs"
    await cog.ownercollection.callback(cog, ctx, member, "owner")
    result = ctx.author.send.call_args.args[0]
    assert "Moon Token" in result and "Other Server" not in result
    assert store.collection(1, 12)[0][4] not in result
    assert "Moon Token" not in ctx.send.call_args.args[0]
    assert "server owner only" in _restrictions(cog.ownercollection, "goon")
