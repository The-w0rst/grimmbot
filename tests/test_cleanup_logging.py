from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs import logging_cog
from src import cleanup_receipts


@pytest.mark.asyncio
async def test_only_cleanup_exact_ids_and_private_log_self_edits_are_suppressed(monkeypatch):
    bot = NS()
    guild = NS(id=1)
    logs = NS(id=2, send=AsyncMock())
    chat = NS(id=3)
    monkeypatch.setattr(logging_cog, "private_logs", lambda _: logs)
    cog = logging_cog.LoggingCog(bot)
    prior = NS(guild=guild, channel=chat, id=4, author=NS(display_name="Tester"), content="private")
    cleanup_receipts.mark(bot, 1, 3, [4])
    await cog.on_message_delete(prior)
    logs.send.assert_not_awaited()
    await cog.on_message_delete(NS(**{**vars(prior), "id": 5}))
    assert logs.send.await_count == 1
    assert "content not retained" in logs.send.call_args.args[0]
    assert "private" not in logs.send.call_args.args[0]
    logs.send.reset_mock()
    progress = NS(**{**vars(prior), "channel": logs})
    await cog.on_message_edit(progress, NS(content="updated progress"))
    logs.send.assert_not_awaited()
    monkeypatch.setattr(logging_cog, "private_logs", lambda _: None)
    await cog.on_message_delete(prior)
    await cog.on_member_join(NS(guild=guild, display_name="Private member"))
    logs.send.assert_not_awaited()


def test_cleanup_receipts_are_bounded_expiring_and_scope_specific(monkeypatch):
    monkeypatch.setattr(cleanup_receipts, "MAX_RECEIPTS", 2)
    bot = NS()
    cleanup_receipts.mark(bot, 1, 2, [1, 2, 3], now=0)
    assert not cleanup_receipts.consume(bot, 1, 2, 1, now=1)
    assert not cleanup_receipts.consume(bot, 2, 2, 2, now=1)
    assert cleanup_receipts.consume(bot, 1, 2, 2, now=1)
    cleanup_receipts.mark(bot, 1, 2, [4], now=2)
    cleanup_receipts.clear(bot, 1, 2, [4])
    assert not cleanup_receipts.consume(bot, 1, 2, 4, now=3)
    assert not cleanup_receipts.consume(bot, 1, 2, 3, now=121)
