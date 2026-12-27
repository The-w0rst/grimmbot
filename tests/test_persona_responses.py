"""Offline callback checks for the registered Grimm and Bloom persona cogs."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
import socketio
from discord.ext import commands, tasks

from src.persona_responses import ResponsePool


def test_response_pool_shuffles_without_repetition_or_cross_key_state():
    pool = ResponsePool(max_pools=2)
    options = ["first", "second", "third"]
    draws = [pool.choose("one", options) for _ in range(9)]
    assert all(set(draws[i:i+3]) == set(options) for i in range(0, 9, 3))
    assert all(a != b for a, b in zip(draws, draws[1:]))
    assert pool.choose("other", ["only"]) == "only"
    pool.choose("last", options)
    assert len(pool._pools) == 2


@pytest.fixture
def cogs(monkeypatch):
    monkeypatch.setattr(socketio.Client, "connect", lambda *a, **k: None)
    monkeypatch.setattr(tasks.Loop, "start", lambda *a, **k: None)
    from cogs.grimm_cog import GrimmCog
    from cogs.grimm_extra_cog import GrimmExtraCog
    from cogs.bloom_cog import BloomCog
    bot = NS(wait_until_ready=AsyncMock(), guilds=[])
    return GrimmCog(bot), GrimmExtraCog(bot), BloomCog(bot)


@pytest.mark.asyncio
async def test_grimm_restored_response_pools_and_cooldown(cogs):
    grimm, extra, _ = cogs
    ctx = NS(send=AsyncMock(), author=NS(id=10, mention="<@10>", display_name="Tester", roles=[]))
    for name, expected in [
        ("protectbloom", 8), ("goon", 8), ("ominous", 8),
        ("bloom", 8), ("curse", 8), ("roast", 8), ("shield", 8), ("nickname", 15)
    ]:
        ctx.send.reset_mock()
        command = getattr(grimm, name)
        for _ in range(expected):
            await command.callback(grimm, ctx)
        assert len({call.args[0] for call in ctx.send.await_args_list}) == expected, name
    assert grimm.roast.cooldown.per == 10
    assert extra.gloom.cooldown.per == 5
    assert grimm.roast.checks
    with pytest.raises(commands.MissingPermissions):
        await grimm.roast.checks[0](ctx)
    ctx.author.roles = [NS(name="Roasters")]
    assert await grimm.roast.checks[0](ctx)


@pytest.mark.asyncio
async def test_grimm_gift_waits_for_bot_readiness(cogs):
    grimm, _, _ = cogs
    assert grimm.bot.guilds == []
    await grimm.daily_gift.coro(grimm)
    grimm.bot.wait_until_ready.assert_awaited_once()


@pytest.mark.asyncio
async def test_bloom_original_quips_and_loaded_commands(cogs):
    _, _, bloom = cogs
    assert len(bloom.bloom_responses) == 29
    ctx = NS(send=AsyncMock())
    for name, expected in [("cheer", 8), ("hug", 3), ("mood", 5), ("boba", 3), ("comfort", 5)]:
        ctx.send.reset_mock()
        command = getattr(bloom, name)
        for _ in range(expected):
            await command.callback(bloom, ctx)
        assert len({call.args[0] for call in ctx.send.await_args_list}) == expected, name
