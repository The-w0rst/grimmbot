from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from src import server_layout as sl, command_routing as cr


def channel(name, send=True):
    return NS(name=name, permissions_for=lambda me: NS(send_messages=send))


def test_announcement_never_uses_work_safe_channel(monkeypatch):
    a, b = channel("gooning"), channel("non-gooning")
    destinations = {"gooning": a, "non-gooning": b}
    monkeypatch.setattr(sl, "configured_text_channel", lambda g, key, fallback: destinations.get(key))
    assert sl.public_announcement_channel(NS(me=None)) is a
    destinations.pop("gooning")
    assert sl.public_announcement_channel(NS(me=None)) is None


def test_announcement_skips_unavailable_and_preserves_legacy(monkeypatch):
    a, legacy = channel("gooning", False), channel("general")
    destinations = {"gooning": a, "general": legacy}
    monkeypatch.setattr(sl, "configured_text_channel", lambda g, key, fallback: destinations.get(key))
    assert sl.public_announcement_channel(NS(me=None)) is legacy
    destinations.pop("general")
    assert sl.public_announcement_channel(NS(me=None)) is None


def test_template_does_not_restore_general():
    specs = sl.read_template()["categories"]["Gen pop"]
    assert {s["key"] for s in specs} == {"gooning", "non-gooning", "starboard"}


@pytest.mark.asyncio
async def test_safe_chatter_is_single_owner_and_never_falls_into_unfiltered_replies(monkeypatch):
    chan = NS(name="non-gooning", send=AsyncMock())
    msg = NS(channel=chan, id=1)
    monkeypatch.setattr(cr, "random_chatter_owner", lambda _: "curse")
    monkeypatch.setattr(cr, "claim_passive", AsyncMock(return_value=True))
    assert await cr.handle_work_safe_chatter(msg, "grimm")
    assert await cr.handle_work_safe_chatter(msg, "bloom")
    assert await cr.handle_work_safe_chatter(msg, "curse")
    chan.send.assert_awaited_once()
    assert chan.send.call_args.args[0] in {f"{line} 🍣" for line in cr.WORK_SAFE_LINES["curse"]}
    msg.channel = NS(name="gooning")
    assert not await cr.handle_work_safe_chatter(msg, "curse")


@pytest.mark.asyncio
async def test_welcome_and_starboard_have_no_random_chatter(monkeypatch):
    monkeypatch.setattr(cr, "random_chatter_owner", lambda _: "curse")
    monkeypatch.setattr(cr, "claim_passive", AsyncMock(return_value=True))
    for name in ("new-here", "starboard"):
        chan = NS(name=name, send=AsyncMock())
        assert await cr.handle_work_safe_chatter(NS(channel=chan, id=1), "curse")
        chan.send.assert_not_called()
