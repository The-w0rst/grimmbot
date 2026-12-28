"""Exercise local event state and the actual Discord command callbacks without network."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
from discord.ext import commands, tasks
import pytest

from cogs import local_events_cog as ec
from src.local_events import CHALLENGES, DAY, LocalEventStore


def access(**kwargs):
    return discord.Permissions(**kwargs)


def role(name, **permissions):
    return NS(name=name, permissions=access(**permissions))


class Channel:
    def __init__(self, guild, id_, name, category="Side Quests", member_safe=True):
        self.guild, self.id, self.name = guild, id_, name
        self.type = discord.ChannelType.text
        self.category = NS(name=category, is_nsfw=lambda: False) if category else None
        self.member_safe = member_safe
        self.nsfw = False
        self.bot_perms = access(view_channel=True, send_messages=True, read_message_history=True)
        self.member_perms = access(view_channel=True, send_messages=True, read_message_history=True)
        self.send = AsyncMock()

    def is_nsfw(self):
        return self.nsfw

    def permissions_for(self, subject):
        if subject is self.guild.me:
            return self.bot_perms
        if subject is self.guild.default_role:
            return access()
        if subject is self.guild.admin:
            return access(administrator=True, view_channel=True, send_messages=True, read_message_history=True)
        return self.member_perms if self.member_safe else access()


def world(guild_id, *, valid=True):
    guild = NS(id=guild_id, emojis=[])
    guild.default_role = role("@everyone")
    guild.member_role = role("Member")
    guild.roles = [guild.default_role, guild.member_role]
    guild.me = NS(id=100, bot=True)
    guild.admin = NS(id=20, bot=False, guild_permissions=access(administrator=True))
    guild.human = NS(id=21, bot=False, guild_permissions=access())
    guild.playground = Channel(guild, 1000 + guild_id, "bot-playground", member_safe=valid)
    guild.logs = Channel(guild, 2000 + guild_id, "bot-logs", category="Bot management", member_safe=False)
    guild.royalty = Channel(guild, 3000 + guild_id, "royalty-chat", category="Royalty", member_safe=False)
    guild.text_channels = [guild.playground, guild.logs, guild.royalty]
    guild.get_channel = lambda id_: next((c for c in guild.text_channels if c.id == id_), None)
    guild.mapping = {"bot-playground": guild.playground, "bot-logs": guild.logs, "royalty-chat": guild.royalty}
    return guild


@pytest.fixture
def worlds(monkeypatch):
    monkeypatch.setattr(ec, "configured_text_channel", lambda guild, key, fallback: guild.mapping.get(key))
    return world(1), world(2)


def context(guild, author=None, channel=None):
    return NS(guild=guild, author=author or guild.human, channel=channel or guild.playground, send=AsyncMock())


def test_member_safe_destination_is_strict(worlds):
    g, _ = worlds
    assert ec.event_channel(g) is g.playground
    g.playground.member_safe = False
    assert ec.event_channel(g) is None
    g.playground.member_safe = True
    g.playground.member_perms = access(view_channel=True, read_message_history=True)
    assert ec.event_channel(g) is None
    g.playground.member_perms.send_messages = True
    g.playground.bot_perms.send_messages = False
    assert ec.event_channel(g) is None
    g.playground.bot_perms.send_messages = True
    g.playground.nsfw = True
    assert ec.event_channel(g) is None
    g.playground.nsfw = False
    g.playground.category.name = "Bot management"
    assert ec.event_channel(g) is None
    g.playground.category.name = "Side Quests"
    g.playground.category.is_nsfw = lambda: True
    assert ec.event_channel(g) is None
    g.playground.category.is_nsfw = lambda: False
    g.mapping["bot-logs"] = g.playground
    assert ec.event_channel(g) is None
    g.mapping["bot-logs"] = g.logs
    g.mapping["bot-playground"] = g.royalty
    assert ec.event_channel(g) is None
    g.mapping["bot-playground"] = g.playground
    g.member_role.permissions = access(administrator=True)
    assert ec.event_channel(g) is None
    g.member_role.permissions = access()
    g.text_channels.append(Channel(g, 99, "bot-playground"))
    assert ec.event_channel(g) is None


def test_store_default_off_opt_in_and_concurrent_claim(tmp_path):
    path = tmp_path / "events.sqlite3"
    store = LocalEventStore(path)
    assert not store.settings(1).enabled
    assert store.claim(1, 100, 1000) is None
    assert store.enable(1, 1000).enabled
    assert not store.settings(2).enabled
    with ThreadPoolExecutor(max_workers=8) as workers:
        rows = list(workers.map(lambda _: LocalEventStore(path).claim(1, 100, 1000), range(15)))
    event, = [row for row in rows if row is not None]
    assert event.challenge.persona == "grimm"
    restarted = LocalEventStore(path)
    assert restarted.current(1, 100, 1001) == event
    assert restarted.current(2, 100, 1001) is None
    assert restarted.current(1, 999, 1001) is None
    restarted.disable(1)
    assert restarted.current(1, 100, 1001) is None
    restarted.enable(1, 1002)
    assert restarted.claim(1, 100, 1002) is None
    next_event = restarted.claim(1, 100, 1000 + DAY)
    assert next_event.number == event.number + 1 and next_event.challenge.persona == "bloom"
    # A week offline is one new challenge, never a backlog.
    later = restarted.claim(1, 100, 1000 + DAY * 7)
    assert later.number == next_event.number + 1 and later.challenge.persona == "curse"
    assert restarted.claim(1, 100, 1000 + DAY * 7) is None


def test_participation_atomic_opt_in_once_and_private_score(tmp_path):
    path = tmp_path / "events.sqlite3"
    store = LocalEventStore(path)
    store.enable(1, 100)
    event = store.claim(1, 501, 100)
    assert store.score(1, 21) == (0, 0)
    assert store.participate(1, 999, event.number, 21, 0, 101) is None
    assert store.participate(2, 501, event.number, 21, 0, 101) is None
    assert store.participate(1, 501, event.number, 21, 4, 101) is None
    with ThreadPoolExecutor(max_workers=8) as workers:
        results = list(workers.map(
            lambda _: LocalEventStore(path).participate(1, 501, event.number, 21, 2, 101),
            range(15),
        ))
    accepted, = [result for result in results if result.accepted]
    assert accepted.points in (1, 2, 3)
    assert store.score(1, 21) == (accepted.points, 1)
    assert store.score(2, 21) == store.score(1, 22) == (0, 0)
    assert store.participate(1, 501, event.number, 21, 0, 100 + DAY) is None
    next_event = store.claim(1, 501, 100 + DAY)
    next_result = store.participate(1, 501, next_event.number, 21, 0, 101 + DAY)
    assert next_result.accepted and next_result.total == accepted.points + next_result.points
    assert store.score(1, 21)[1] == 2
    assert store.participate(1, 501, event.number, 22, 0, 101 + DAY) is None


@pytest.mark.asyncio
async def test_real_command_callbacks_opt_in_preview_join_and_disable(monkeypatch, tmp_path, worlds):
    g, other = worlds
    bot = commands.Bot(command_prefix="!", intents=discord.Intents.none())
    bot.squad_persona = "grimm"
    monkeypatch.setattr(tasks.Loop, "start", lambda *args, **kwargs: None)
    monkeypatch.setattr(ec, "LocalEventStore", lambda: LocalEventStore(tmp_path / "events.sqlite3"))
    clock = [1000]
    await ec.setup(bot)
    cog = bot.get_cog("LocalEventsCog")
    cog.clock = lambda: clock[0]
    assert bot.get_command("events") is bot.get_command("event")
    assert bot.get_command("event join") is not None
    assert bot.get_command("event enable") is not None
    admin_ctx = context(g, g.admin, g.logs)
    member_ctx = context(g)
    preview_ctx = context(g, g.admin)
    outsider_ctx = context(g, g.human, g.logs)
    # Admin-only restriction is enforced by actual command check and callback.
    check = bot.get_command("event enable").checks[0]
    with pytest.raises(commands.MissingPermissions):
        check(member_ctx)
    assert check(admin_ctx)
    await cog.enable.callback(cog, member_ctx)
    assert not cog.store.settings(g.id).enabled
    await cog.preview.callback(cog, preview_ctx)
    assert "preview" in preview_ctx.send.call_args.args[0].lower()
    assert not cog.store.settings(g.id).enabled
    await cog.event.callback(cog, member_ctx)
    assert "off" in member_ctx.send.call_args.args[0]
    await cog.enable.callback(cog, admin_ctx)
    assert cog.store.settings(g.id).enabled
    assert not cog.store.settings(other.id).enabled
    # One actual scheduler call will publish only in the configured and opted-in guild.
    fake_bot = NS(guilds=[g, other])
    cog.bot = fake_bot
    await cog.deliver_due()
    g.playground.send.assert_awaited_once()
    other.playground.send.assert_not_awaited()
    g.logs.send.assert_not_awaited()
    assert "Grimm" in g.playground.send.call_args.args[0]
    mentions = g.playground.send.call_args.kwargs["allowed_mentions"]
    assert not (mentions.everyone or mentions.users or mentions.roles or mentions.replied_user)
    # Only a valid explicit choice on the right server and channel scores.
    await cog.join.callback(cog, outsider_ctx, "A")
    assert cog.store.score(g.id, g.human.id) == (0, 0)
    await cog.join.callback(cog, member_ctx, "D")
    assert cog.store.score(g.id, g.human.id) == (0, 0)
    await cog.join.callback(cog, member_ctx, "a")
    assert cog.store.score(g.id, g.human.id)[1] == 1
    assert "fun points" in member_ctx.send.call_args.args[0]
    await cog.join.callback(cog, member_ctx, "B")
    assert "already joined" in member_ctx.send.call_args.args[0]
    await cog.score.callback(cog, member_ctx)
    assert "across 1 challenges" in member_ctx.send.call_args.args[0]
    restarted = ec.LocalEventsCog(fake_bot, LocalEventStore(tmp_path / "events.sqlite3"), lambda: clock[0])
    await restarted.deliver_due()
    g.playground.send.assert_awaited_once()
    await restarted.disable.callback(restarted, admin_ctx)
    await restarted.join.callback(restarted, member_ctx, "B")
    assert "no active" in member_ctx.send.call_args.args[0].lower()
    await restarted.enable.callback(restarted, admin_ctx)
    await restarted.deliver_due()
    g.playground.send.assert_awaited_once()
    clock[0] += DAY
    await restarted.deliver_due()
    assert "Bloom" in g.playground.send.call_args.args[0]
    assert g.playground.send.await_count == 2
    await bot.remove_cog("LocalEventsCog")


@pytest.mark.asyncio
async def test_failed_or_changed_channel_never_falls_back_or_spams(tmp_path, monkeypatch, worlds):
    g, second = worlds
    store = LocalEventStore(tmp_path / "events.sqlite3")
    for guild in (g, second):
        store.enable(guild.id, 100)
    cog = ec.LocalEventsCog(NS(guilds=[g, second]), store, lambda: 100)
    g.playground.send.side_effect = OSError("QA delivery uncertain")
    await cog.deliver_due()
    g.playground.send.assert_awaited_once()
    second.playground.send.assert_awaited_once()
    await cog.deliver_due()
    g.playground.send.assert_awaited_once()
    g.logs.send.assert_not_awaited()
    # A due guild that has lost member access is skipped and stays due.
    third = world(3, valid=False)
    store.enable(third.id, 100)
    cog.bot.guilds.append(third)
    await cog.deliver_due()
    third.playground.send.assert_not_awaited()
    assert store.settings(3).number == 0
    # If access changes after claim, stop rather than fall back elsewhere.
    third.playground.member_safe = True
    original_claim = store.claim

    def claim(guild_id, channel_id, now):
        result = original_claim(guild_id, channel_id, now)
        third.playground.member_safe = False
        return result

    monkeypatch.setattr(store, "claim", claim)
    await cog.deliver_due()
    third.playground.send.assert_not_awaited()
    third.playground.member_safe = True
    await cog.deliver_due()
    third.playground.send.assert_not_awaited()
    third.logs.send.assert_not_awaited()


def test_challenges_are_original_bounded_three_character_events():
    assert {challenge.persona for challenge in CHALLENGES} == {"grimm", "bloom", "curse"}
    for challenge in CHALLENGES:
        assert len(challenge.choices) == len(challenge.outcomes) == len(challenge.points) == 3
        assert all(1 <= points <= 3 for points in challenge.points)
        assert "@" not in challenge.prompt
        assert len(ec.event_text(NS(emojis=[]), challenge)) < 2000


def test_expanded_catalog_keeps_legacy_live_challenge_and_rotates_without_repeats(tmp_path):
    import sqlite3
    from src.local_events import LEGACY_CHALLENGE_COUNT, challenge_index

    path = tmp_path / "legacy.sqlite3"
    store = LocalEventStore(path)
    store.enable(1, 1000)
    # Simulate an active event from the old six-challenge release.
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE local_event_current")
        db.execute("CREATE TABLE local_event_current (guild_id INTEGER PRIMARY KEY, number INTEGER, "
                   "channel_id INTEGER, opens_at REAL, closes_at REAL)")
        db.execute("INSERT INTO local_event_current VALUES (1, 13, 501, 1000, 2000)")
        db.execute("UPDATE local_event_settings SET number=13, next_due=2000 WHERE guild_id=1")
    restored = LocalEventStore(path)
    event = restored.current(1, 501, 1001)
    assert event.challenge == CHALLENGES[(13 - 1) % LEGACY_CHALLENGE_COUNT]
    assert restored.participate(1, 501, 13, 21, 0, 1001).outcome == event.challenge.outcomes[0]
    next_event = restored.claim(1, 501, 2000)
    assert next_event.challenge_id == challenge_index(1, 14)
    assert LocalEventStore(path).current(1, 501, 2001) == next_event
    for offset, persona in enumerate(("grimm", "bloom", "curse")):
        count = sum(item.persona == persona for item in CHALLENGES)
        indices = [challenge_index(1, 7 + offset + n * 3) for n in range(count)]
        assert len(set(indices)) == count
        assert all(CHALLENGES[index].persona == persona for index in indices)
