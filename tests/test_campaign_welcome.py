import json
import sqlite3
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
import pytest

from cogs import campaign_welcome_cog as mod
from cogs.server_cleanup_cog import message_allowed
from src.campaign import MAX_PARTY, QUESTS


def missing():
    return discord.NotFound(NS(status=404, reason="Not Found"), "Unknown message")


class Channel:
    def __init__(self, guild, channel_id, bot_user):
        self.guild, self.id, self.bot_user = guild, channel_id, bot_user
        self.type = discord.ChannelType.text
        self.messages = {}
        self.next_id = 100
        self.perms = NS(view_channel=True, read_message_history=True, send_messages=True, manage_messages=True)
        self.sends = []

    def permissions_for(self, member):
        return self.perms

    def post(self, content, author, pinned=False):
        self.next_id += 1
        m = NS(id=self.next_id, channel=self, author=author, content=content, pinned=pinned)

        async def pin(**kwargs):
            m.pinned = True

        async def unpin(**kwargs):
            m.pinned = False

        async def edit(*, content, **kwargs):
            m.content = content

        m.pin = AsyncMock(side_effect=pin)
        m.unpin = AsyncMock(side_effect=unpin)
        m.edit = AsyncMock(side_effect=edit)
        self.messages[m.id] = m
        return m

    async def fetch_message(self, mid):
        if mid not in self.messages:
            raise missing()
        return self.messages[mid]

    async def pins(self):
        return [m for m in self.messages.values() if m.pinned]

    async def history(self, *, limit):
        for m in list(self.messages.values())[::-1][:limit]:
            yield m

    async def send(self, content, **kwargs):
        self.sends.append(kwargs)
        return self.post(content, self.bot_user)


def fixture(tmp_path, monkeypatch):
    user = NS(id=1)
    guild = NS(id=2, me=user)
    channel = Channel(guild, 3, user)
    unrelated = Channel(guild, 4, user)
    guild.text_channels = [channel, unrelated]
    guild.get_channel = lambda cid: next((c for c in guild.text_channels if c.id == cid), None)
    bot = NS(user=user, guilds=[guild])
    store = mod.WelcomeStore(tmp_path / "card.sqlite3")
    monkeypatch.setattr(mod, "read_state", lambda: {str(guild.id): {"channels": {"campaign": channel.id}}})
    monkeypatch.setattr(mod, "lifecycle", lambda *args: (None, None))
    return bot, guild, channel, unrelated, store


@pytest.mark.asyncio
async def test_successful_setup_creates_one_card_and_restart_reuses(tmp_path, monkeypatch):
    bot, guild, channel, unrelated, store = fixture(tmp_path, monkeypatch)
    cog = mod.CampaignWelcomeCog(bot, store)
    await cog.reconcile_once()
    assert len(channel.sends) == 1 and not unrelated.messages
    m = next(iter(channel.messages.values()))
    assert m.pinned and m.author.id == bot.user.id and len(m.content) < 2000
    assert not message_allowed(m, channel.id, 999, set())
    assert f"up to {MAX_PARTY} active players" in m.content
    assert all(command in m.content for command in ("?cyberstart medium medium", "?cybercreate solo", "?cyberhelp"))
    assert channel.sends[0]["allowed_mentions"].to_dict() == discord.AllowedMentions.none().to_dict()
    restarted = mod.CampaignWelcomeCog(bot, mod.WelcomeStore(store.path))
    await restarted.reconcile_once()
    assert len(channel.sends) == 1
    m.pin.assert_awaited_once()


@pytest.mark.asyncio
async def test_unpinned_and_edited_card_repaired_in_place(tmp_path, monkeypatch):
    bot, guild, channel, _, store = fixture(tmp_path, monkeypatch)
    cog = mod.CampaignWelcomeCog(bot, store)
    await cog.reconcile_once()
    m = next(iter(channel.messages.values()))
    m.pinned = False
    m.content = mod.HEADER + "\nPrevious content"
    await cog.reconcile_once()
    assert m.content == mod.CARD and m.pinned and len(channel.sends) == 1


@pytest.mark.asyncio
async def test_deleted_card_recreated_after_reset(tmp_path, monkeypatch):
    bot, guild, channel, _, store = fixture(tmp_path, monkeypatch)
    cog = mod.CampaignWelcomeCog(bot, store)
    await cog.reconcile_once()
    original = next(iter(channel.messages.values()))
    channel.messages.clear()
    await cog.reconcile_once()
    restored = next(iter(channel.messages.values()))
    assert original.id != restored.id and restored.pinned
    assert len(channel.sends) == 2
    assert channel.sends[0]["nonce"] != channel.sends[1]["nonce"]
    await cog.reconcile_once()
    assert len(channel.sends) == 2


@pytest.mark.asyncio
async def test_pin_failure_retries_same_message(tmp_path, monkeypatch):
    bot, guild, channel, _, store = fixture(tmp_path, monkeypatch)
    cog = mod.CampaignWelcomeCog(bot, store)
    m = channel.post(mod.CARD, bot.user)

    async def fail(**kwargs):
        raise discord.HTTPException(NS(status=500, reason="Error"), "Transient pin error")
    m.pin.side_effect = fail
    await cog.reconcile_once()
    assert not m.pinned and not channel.sends
    assert store.binding(guild.id, channel.id)[1] == m.id

    async def succeed(**kwargs):
        m.pinned = True
    m.pin.side_effect = succeed
    await mod.CampaignWelcomeCog(bot, mod.WelcomeStore(store.path)).reconcile_once()
    assert m.pinned and not channel.sends


@pytest.mark.asyncio
async def test_only_own_card_and_confirmed_mapping(tmp_path, monkeypatch):
    bot, guild, channel, unrelated, store = fixture(tmp_path, monkeypatch)
    human = channel.post(mod.CARD, NS(id=900), pinned=True)
    unrelated.post(mod.CARD, bot.user)
    cog = mod.CampaignWelcomeCog(bot, store)
    monkeypatch.setattr(mod, "read_state", lambda: {})
    await cog.reconcile_once()
    assert not channel.sends
    monkeypatch.setattr(mod, "read_state", lambda: {str(guild.id): {"channels": {"campaign": channel.id}}})
    await cog.reconcile_once()
    assert len(channel.sends) == 1
    human.edit.assert_not_awaited()
    human.pin.assert_not_awaited()


@pytest.mark.asyncio
async def test_insufficient_permissions_does_not_post(tmp_path, monkeypatch):
    bot, guild, channel, _, store = fixture(tmp_path, monkeypatch)
    channel.perms.manage_messages = False
    cog = mod.CampaignWelcomeCog(bot, store)
    await cog.reconcile_once()
    assert not channel.sends
    channel.perms.manage_messages = True
    await cog.reconcile_once()
    assert len(channel.sends) == 1


def write_campaign(path, guild_id, channel_id, campaign_id, *, finished):
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS campaigns (guild TEXT,channel TEXT,data TEXT NOT NULL,PRIMARY KEY(guild,channel))")
        state = {"chapter": len(QUESTS) if finished else 0,
                 "ending": "Victory" if finished else None, "campaign_id": campaign_id}
        db.execute("INSERT OR REPLACE INTO campaigns VALUES (?,?,?)",
                   (str(guild_id), str(channel_id), json.dumps(state)))


def archive(path, guild_id, channel_id, id_value, archive_time, *, reset):
    with sqlite3.connect(path) as db:
        table = "campaign_reset_archive" if reset else "campaign_completed_archive"
        id_col = "reset_id" if reset else "campaign_id"
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} "
                   f"({id_col} TEXT,guild TEXT,channel TEXT,archived_at REAL,data TEXT,PRIMARY KEY({id_col},guild,channel))")
        db.execute(f"INSERT INTO {table} VALUES (?,?,?,?,?)",
                   (id_value, str(guild_id), str(channel_id), archive_time, "{}"))


@pytest.mark.asyncio
async def test_completed_campaign_refreshes_once_then_new_save_keeps_hub(tmp_path, monkeypatch):
    bot, guild, channel, _, store = fixture(tmp_path, monkeypatch)
    marker = [None, None]
    monkeypatch.setattr(mod, "lifecycle", lambda *args: tuple(marker))
    cog = mod.CampaignWelcomeCog(bot, store)
    await cog.reconcile_once()
    old = next(iter(channel.messages.values()))
    scene = channel.post("Final boss defeated!", bot.user)
    human_pin = channel.post("An important player message.", NS(id=99), pinned=True)
    marker[0] = "completed-one"
    await cog.reconcile_once(guild.id)
    assert len(channel.sends) == 2
    new = channel.messages[max(channel.messages)]
    assert new.id > scene.id and new.pinned and not old.pinned and human_pin.pinned
    assert old.id in channel.messages
    assert "`?cybernew medium medium CONFIRM`" in new.content
    revived = mod.CampaignWelcomeCog(bot, mod.WelcomeStore(store.path))
    await revived.reconcile_once(guild.id)
    marker[0] = None  # A new active campaign has begun.
    await revived.reconcile_once(guild.id)
    assert len(channel.sends) == 2
    marker[0] = "completed-two"
    await revived.reconcile_once(guild.id)
    assert len(channel.sends) == 3
    assert not new.pinned


@pytest.mark.asyncio
async def test_confirmed_reset_refreshes_even_with_current_pin(tmp_path, monkeypatch):
    bot, guild, channel, _, store = fixture(tmp_path, monkeypatch)
    marker = [None, None]
    monkeypatch.setattr(mod, "lifecycle", lambda *args: tuple(marker))
    cog = mod.CampaignWelcomeCog(bot, store)
    await cog.reconcile_once()
    first = next(iter(channel.messages.values()))
    marker[:] = ["first-finale", None]
    await cog.reconcile_once()
    marker[:] = [None, "reset-1"]
    await cog.reconcile_once()
    assert len(channel.sends) == 3
    assert not first.pinned and len(await channel.pins()) == 1
    await mod.CampaignWelcomeCog(bot, mod.WelcomeStore(store.path)).reconcile_once()
    assert len(channel.sends) == 3


@pytest.mark.asyncio
async def test_unpin_failure_keeps_both_until_safe_retry(tmp_path, monkeypatch):
    bot, guild, channel, _, store = fixture(tmp_path, monkeypatch)
    marker = [None, None]
    monkeypatch.setattr(mod, "lifecycle", lambda *args: tuple(marker))
    cog = mod.CampaignWelcomeCog(bot, store)
    await cog.reconcile_once()
    first = next(iter(channel.messages.values()))
    original_unpin = first.unpin.side_effect
    first.unpin.side_effect = discord.HTTPException(NS(status=500, reason="Error"), "Transient unpin error")
    marker[0] = "complete"
    await cog.reconcile_once()
    assert len(channel.sends) == 2 and first.pinned and len(await channel.pins()) == 2
    first.unpin.side_effect = original_unpin
    await mod.CampaignWelcomeCog(bot, mod.WelcomeStore(store.path)).reconcile_once()
    assert len(channel.sends) == 2 and not first.pinned and len(await channel.pins()) == 1


@pytest.mark.asyncio
async def test_deleted_current_card_does_not_resurrect_retired_history(tmp_path, monkeypatch):
    bot, guild, channel, _, store = fixture(tmp_path, monkeypatch)
    marker = [None, None]
    monkeypatch.setattr(mod, "lifecycle", lambda *args: tuple(marker))
    cog = mod.CampaignWelcomeCog(bot, store)
    await cog.reconcile_once()
    old = next(iter(channel.messages.values()))
    marker[0] = "complete"
    await cog.reconcile_once()
    del channel.messages[max(channel.messages)]
    await cog.reconcile_once()
    assert len(channel.sends) == 3 and not old.pinned and len(await channel.pins()) == 1


def test_lifecycle_is_read_only_and_latest_confirmed_reset_wins(tmp_path):
    path = tmp_path / "campaigns.sqlite3"
    assert mod.lifecycle(path, 2, 3) == (None, None)
    assert not path.exists()
    write_campaign(path, 2, 3, "old", finished=False)
    archive(path, 1, 3, "other-guild", 100, reset=False)
    archive(path, 2, 4, "other-channel", 100, reset=True)
    assert mod.lifecycle(path, 2, 3) == (None, None)
    write_campaign(path, 2, 3, "old", finished=True)
    before = path.read_bytes()
    assert mod.lifecycle(path, 2, 3) == ("old", None)
    assert path.read_bytes() == before
    archive(path, 2, 3, "old", 1, reset=False)
    write_campaign(path, 2, 3, "new", finished=False)
    assert mod.lifecycle(path, 2, 3) == ("old", None)
    archive(path, 2, 3, "reset-new", 2, reset=True)
    assert mod.lifecycle(path, 2, 3) == (None, "reset-new")
    write_campaign(path, 2, 3, "new", finished=True)
    assert mod.lifecycle(path, 2, 3) == ("new", "reset-new")
