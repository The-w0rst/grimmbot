import asyncio
import datetime
import json
import sqlite3
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
import pytest

from cogs import custom_commands_cog, starboard_cog
from cogs.reminder_cog import ReminderCog
from cogs.starboard_cog import StarboardCog
from cogs.xp_cog import XPCog
from src import command_routing, custom_trigger
from src.durable_events import DurableEvents, LEASE_SECONDS, MAX_ATTEMPTS, RETRY_SECONDS
from src.guild_data import GuildData


def user(uid=42):
    return NS(id=uid, bot=False, display_name="Tester", send=AsyncMock())


def guild(gid, u=None):
    role = NS(id=gid, name="@everyone")
    return NS(id=gid, default_role=role, roles=[role], me=user(900),
              get_member=lambda uid: u if u and uid == u.id else None,
              fetch_member=AsyncMock(return_value=u))


def bot(*guilds):
    guild_map = {g.id: g for g in guilds}
    return NS(get_guild=guild_map.get, get_channel=lambda _: None, get_command=lambda _: None)


def context(g, u):
    return NS(guild=g, author=u, send=AsyncMock())


@pytest.mark.asyncio
async def test_reminder_callback_restart_and_delivery_once(tmp_path):
    store = DurableEvents(tmp_path / "events.sqlite3")
    person = user()
    g = guild(100, person)
    clock = [100.]
    ctx = context(g, person)
    first = ReminderCog(bot(g), store, clock=lambda: clock[0])
    await first.remindme.callback(first, ctx, 10, text="private task")
    assert "private task" not in ctx.send.call_args.args[0]
    ident, due, failed = store.reminders_for(g.id, person.id)[0]
    assert due == 110
    assert not failed
    assert store.reminders_for(200, person.id) == []
    await first.deliver_due()
    person.send.assert_not_awaited()

    second = ReminderCog(bot(g), DurableEvents(store.path), clock=lambda: clock[0])
    clock[0] = 111
    await second.deliver_due()
    person.send.assert_awaited_once()
    assert person.send.call_args.args == ("Reminder: private task",)
    assert person.send.call_args.kwargs["nonce"] == ident
    assert not person.send.call_args.kwargs["allowed_mentions"].everyone
    restarted = ReminderCog(bot(g), DurableEvents(store.path), clock=lambda: clock[0])
    await restarted.deliver_due()
    assert person.send.await_count == 1
    assert store.reminders_for(g.id, person.id) == []


def test_reminder_leases_and_atomic_claiming(tmp_path):
    db = DurableEvents(tmp_path / "events.sqlite3")
    ident = db.schedule(1, 2, "secret", 10)
    first = db.claim_due(10)
    assert first.id == ident
    other = DurableEvents(db.path)
    assert other.claim_due(11) is None
    second = other.claim_due(10 + LEASE_SECONDS)
    assert second.id == ident
    assert second.lease != first.lease
    db.complete(first)
    assert other.reminders_for(1, 2) != []
    other.complete(second)
    assert other.reminders_for(1, 2) == []


@pytest.mark.asyncio
async def test_failed_reminder_retries_without_public_fallback_and_scrubs_text(tmp_path):
    db = DurableEvents(tmp_path / "events.sqlite3")
    person = user()
    person.send.side_effect = RuntimeError("DM disabled")
    g = guild(100, person)
    clock = [100.]
    cog = ReminderCog(bot(g), db, clock=lambda: clock[0])
    ctx = context(g, person)
    await cog.remindme.callback(cog, ctx, 1, text="secret")
    clock[0] = 101.
    for _ in range(MAX_ATTEMPTS):
        await cog.deliver_due()
        clock[0] += RETRY_SECONDS
    assert ctx.send.await_count == 1
    assert person.send.await_count == MAX_ATTEMPTS
    assert db.reminders_for(100, person.id)[0][2]
    with sqlite3.connect(db.path) as con:
        assert con.execute("SELECT text FROM reminders").fetchone()[0] is None
    assert not db.claim_due(clock[0])


@pytest.mark.asyncio
async def test_reminder_list_and_cancel_are_private_and_scoped(tmp_path):
    db = DurableEvents(tmp_path / "events.sqlite3")
    person = user()
    other = user(43)
    g = guild(1, person)
    ctx = context(g, person)
    cog = ReminderCog(bot(g), db, clock=lambda: 100)
    ident = db.schedule(1, person.id, "private task", 200)
    db.schedule(2, person.id, "other guild", 200)
    db.schedule(1, other.id, "other user", 200)
    await cog.reminders.callback(cog, ctx)
    assert "private task" not in person.send.call_args.args[0]
    assert ident in person.send.call_args.args[0]
    assert ident not in ctx.send.call_args.args[0]
    await cog.cancelreminder.callback(cog, context(g, other), ident)
    await cog.cancelreminder.callback(cog, context(guild(2), person), ident)
    assert db.reminders_for(1, person.id)
    await cog.cancelreminder.callback(cog, ctx, ident)
    assert not db.reminders_for(1, person.id)


def star_channels():
    g = guild(100)
    names = {"non-gooning": 10, "gooning": 11, "starboard": 12}
    chans = {}
    readable = NS(view_channel=True, read_message_history=True, send_messages=True, embed_links=True)
    for name, cid in names.items():
        chans[name] = NS(id=cid, name=name, guild=g, overwrites={}, permissions_for=lambda _: readable,
                         is_nsfw=lambda: False, fetch_message=AsyncMock(), send=AsyncMock(return_value=NS(id=500)))
    source = chans["non-gooning"]
    source.fetch_message.return_value = NS(id=201, author=NS(bot=False, display_name="Member", display_avatar=NS(url="https://example.test/")),
                                           reactions=[NS(emoji="⭐", count=3)], content="Nice life update",
                                           created_at=datetime.datetime.now(datetime.timezone.utc))
    return g, chans


@pytest.mark.asyncio
async def test_starboard_deduplicates_concurrent_reactions_and_restart(tmp_path, monkeypatch):
    g, chans = star_channels()
    monkeypatch.setattr(starboard_cog, "configured_text_channel", lambda g, k, n: chans.get(k))
    source, starboard = chans["non-gooning"], chans["starboard"]
    b = NS(get_channel=lambda _: source)
    db = DurableEvents(tmp_path / "events.sqlite3")
    payload = NS(emoji="⭐", guild_id=g.id, channel_id=source.id, message_id=201)
    cog = StarboardCog(b, db)
    await asyncio.gather(*(cog.on_raw_reaction_add(payload) for _ in range(8)))
    starboard.send.assert_awaited_once()
    assert db.star_known(g.id, 201)
    assert not db.star_known(500, 201)
    assert starboard.send.call_args.kwargs["embed"].description == "Nice life update"
    assert starboard.send.call_args.kwargs["nonce"] == "201"
    fresh = StarboardCog(b, DurableEvents(db.path))
    await fresh.on_raw_reaction_add(payload)
    assert starboard.send.await_count == 1
    with sqlite3.connect(db.path) as con:
        assert con.execute("SELECT posted_id FROM starboard").fetchone() == (500,)


@pytest.mark.asyncio
async def test_starboard_refuses_gooning_private_or_broader_audience(tmp_path, monkeypatch):
    g, chans = star_channels()
    monkeypatch.setattr(starboard_cog, "configured_text_channel", lambda g, k, n: chans.get(k))
    source, unsafe, starboard = chans["non-gooning"], chans["gooning"], chans["starboard"]
    b = NS(get_channel=lambda cid: next(c for c in chans.values() if c.id == cid))
    cog = StarboardCog(b, DurableEvents(tmp_path / "events.sqlite3"))
    await cog.on_raw_reaction_add(NS(emoji="⭐", guild_id=g.id, channel_id=unsafe.id, message_id=201))
    unsafe.fetch_message.assert_not_awaited()
    payload = NS(emoji="⭐", guild_id=g.id, channel_id=source.id, message_id=201)
    source_perms = source.permissions_for
    source.permissions_for = lambda _: NS(view_channel=False)
    await cog.on_raw_reaction_add(payload)
    source.fetch_message.assert_not_awaited()
    source.permissions_for = source_perms

    class Denied:
        id = 999

    source.overwrites = {Denied(): discord.PermissionOverwrite(view_channel=False)}
    await cog.on_raw_reaction_add(payload)
    source.fetch_message.assert_not_awaited()
    starboard.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_starboard_reservation_retained_for_ambiguous_post_failure(tmp_path, monkeypatch):
    g, chans = star_channels()
    monkeypatch.setattr(starboard_cog, "configured_text_channel", lambda g, k, n: chans.get(k))
    source, starboard = chans["non-gooning"], chans["starboard"]
    b = NS(get_channel=lambda _: source)
    db = DurableEvents(tmp_path / "events.sqlite3")
    payload = NS(emoji="⭐", guild_id=g.id, channel_id=source.id, message_id=201)
    starboard.send.side_effect = RuntimeError("transport interrupted")
    cog = StarboardCog(b, db)
    await cog.on_raw_reaction_add(payload)
    starboard.send.side_effect = None
    await StarboardCog(b, DurableEvents(db.path)).on_raw_reaction_add(payload)
    assert starboard.send.await_count == 1


@pytest.mark.asyncio
async def test_xp_cooldown_is_atomic_persistent_and_command_private_safe(tmp_path, monkeypatch):
    path = tmp_path / "guild_data.sqlite3"
    # Start with the previous schema and verify the migration keeps existing XP.
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE xp(guild_id TEXT, user_id TEXT, score INTEGER, PRIMARY KEY (guild_id, user_id))")
        con.execute("INSERT INTO xp VALUES ('100', '42', 9)")
    data = GuildData(path)
    assert data.get_xp(100, 42) == 9
    person = user()
    g = guild(100, person)
    readable_channel = NS(id=10, name="gooning", guild=g, permissions_for=lambda _: NS(view_channel=True))
    private_channel = NS(id=20, name="private", guild=g, permissions_for=lambda _: NS(view_channel=False))
    monkeypatch.setattr(command_routing, "private_logs", lambda _: None)
    monkeypatch.setattr(command_routing, "matches_channel", lambda c, k, n: c.name == n)
    commands = tmp_path / "custom.local.json"
    commands.write_text(json.dumps({"100": {"custom": "secret response"}}))
    monkeypatch.setattr(custom_trigger, "COMMANDS_PATH", commands)
    clock = [100.]
    cog = XPCog(None, data, clock=lambda: clock[0], cooldown=30)
    message = NS(guild=g, author=person, channel=readable_channel, content="chat")
    await asyncio.gather(*(cog.on_message(message) for _ in range(15)))
    assert data.get_xp(g.id, person.id) == 10
    restarted = XPCog(None, GuildData(path), clock=lambda: clock[0], cooldown=30)
    clock[0] = 129
    await restarted.on_message(message)
    assert data.get_xp(g.id, person.id) == 10
    clock[0] = 130
    for content in ("!rank", " *remindme 60 hello", "?cyberparty", "~health", "custom", " "):
        message.content = content
        await restarted.on_message(message)
    assert data.get_xp(g.id, person.id) == 10
    message.content = "chat"
    message.channel = private_channel
    await restarted.on_message(message)
    assert data.get_xp(g.id, person.id) == 10
    message.channel = readable_channel
    await restarted.on_message(message)
    assert data.get_xp(g.id, person.id) == 11


@pytest.mark.asyncio
async def test_custom_commands_exact_prefixed_and_bare_without_ambient_overlap(tmp_path, monkeypatch):
    local = tmp_path / "custom.local.json"
    local.write_text(json.dumps({"100": {"shout": "guild A", "health": "legacy collision"}, "200": {"shout": "guild B"}}))
    monkeypatch.setattr(custom_commands_cog, "COMMANDS_PATH", local)
    monkeypatch.setattr(custom_trigger, "COMMANDS_PATH", local)
    monkeypatch.setattr(command_routing, "private_logs", lambda _: None)
    monkeypatch.setattr(command_routing, "matches_channel", lambda c, k, n: c.name == n)
    g = guild(100)
    chan = NS(id=10, name="gooning", guild=g, send=AsyncMock())
    message = NS(guild=g, author=user(), channel=chan, content="shout")
    cog = custom_commands_cog.CustomCommandsCog(None)
    assert not command_routing.public_chatter_allowed(message)
    await cog.on_message(message)
    assert chan.send.call_args.args[0] == "guild A"
    message.content = "?Shout"
    await cog.on_message(message)
    assert chan.send.await_count == 2
    assert chan.send.call_args.args[0] == "guild A"
    for content in ("?health", "?shout extra", "!shout", "shout again", "? shout"):
        message.content = content
        await cog.on_message(message)
    assert chan.send.await_count == 2
    ctx = context(g, message.author)
    await cog.addcmd.callback(cog, ctx, "health", response="attempt takeover")
    assert "reserved" in ctx.send.call_args.args[0]
    assert cog.commands_map[str(g.id)]["health"] == "legacy collision"
    message.content = "?shout"
    message.channel.name = "bot-logs"
    await cog.on_message(message)
    assert chan.send.await_count == 2
