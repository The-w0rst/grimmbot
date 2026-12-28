"""Owner-selected test controls affect only marked campaign saves."""
import sqlite3
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
import discord

from cogs.cyberpunk_campaign_cog import CyberpunkCampaignCog, private_test_context
from src.campaign import CampaignError, CampaignStore, TEST_MARK, LEGACY_TEST_MARK, context_summary, describe, tactics_preview
from src.campaign_progression import GEAR, gear_effects
from src.command_help import catalog


class High:
    def randint(self, low, high):
        return high


class Low:
    def randint(self, low, high):
        return low


def build(tmp_path, rng=None):
    return CampaignStore(tmp_path / "campaign.sqlite3", rng or High(), High())


def join(db, channel=2, user=3, role="solo"):
    db.apply(1, channel, user, "start", "medium", "medium")
    return db.apply(1, channel, user, "create", role, "")


def mark(db, channel=2, user=3):
    return db.apply(1, channel, user, "test", "enable", "CONFIRM")


def test_explicit_enable_preserves_ongoing_game_and_ordinary_rewards(tmp_path):
    db = build(tmp_path)
    join(db)
    _, before = db.apply(1, 2, 3, "act", "combat", "repair")
    with pytest.raises(CampaignError, match="Enable"):
        db.apply(1, 2, 3, "test", "gear", "pulse_shield")
    with pytest.raises(CampaignError, match="CONFIRM"):
        db.apply(1, 2, 3, "test", "enable", "")
    assert db.load(1, 2) == before
    result, state = mark(db)
    assert TEST_MARK in result and state["cheat_assisted"]
    for key in ["campaign_id", "players", "chapter", "progress", "reward_outbox", "champion_awards"]:
        assert before[key] == state[key]
    with pytest.raises(CampaignError, match="Unknown"):
        db.apply(1, 2, 3, "test", "disable", "")
    # Marking an existing save does not delete past rewards or prevent future actual victories.
    for _ in range(100):
        if db.load(1, 2)["chapter"] == 5:
            break
        db.apply(1, 2, 3, "fight")
    state = db.load(1, 2)
    assert state["cheat_assisted"] and state["chapter"] == 5
    assert state["reward_outbox"] and "3" in state["champion_awards"]


@pytest.mark.parametrize("override,hp,dc,retaliation", [("easy", 5, 9, -1), ("hard", 8, 12, 0)])
def test_one_next_encounter_uses_override_and_resumes_normal(tmp_path, override, hp, dc, retaliation):
    db = build(tmp_path, Low())
    join(db)
    mark(db)
    _, state = db.apply(1, 2, 3, "test", "next", override)
    assert state["difficulty"] == "medium"
    assert state["progress_goal"] == 2
    assert TEST_MARK not in describe(state) and "override:" not in describe(state)
    assert TEST_MARK not in tactics_preview(state, 3) and "override:" not in tactics_preview(state, 3)
    assert f"DC {dc}" in tactics_preview(state, 3)
    db = build(tmp_path, Low())
    _, state = db.apply(1, 2, 3, "fight")
    foe = state["encounter"]
    assert (foe["max_hp"], foe["dc"], foe["test_retaliation"]) == (hp, dc, retaliation)
    assert state["next_test_difficulty"] is None
    assert state["difficulty"] == "medium"
    assert f"DC {dc}" in tactics_preview(state, 3)
    db = build(tmp_path, High())
    with pytest.raises(CampaignError, match="Finish"):
        db.apply(1, 2, 3, "test", "next", "hard")
    while db.load(1, 2)["encounter"]:
        db.apply(1, 2, 3, "fight")
    db.rng = Low()
    _, state = db.apply(1, 2, 3, "fight")
    assert state["encounter"]["dc"] == 13  # medium 11 + rival improvement 1 + boss 1
    assert "test_difficulty" not in state["encounter"]


def test_next_override_clear_and_skill_check_does_not_consume(tmp_path):
    db = build(tmp_path)
    join(db)
    mark(db)
    db.apply(1, 2, 3, "test", "next", "hard")
    _, state = db.apply(1, 2, 3, "act", "combat", "progress")
    assert state["next_test_difficulty"] == "hard"
    _, state = db.apply(1, 2, 3, "test", "next", "normal")
    assert state["next_test_difficulty"] is None


def test_grant_offclass_legendary_and_no_cross_campaign_change(tmp_path):
    db = build(tmp_path)
    join(db)
    join(db, channel=5)
    mark(db)
    db.apply(1, 2, 4, "create", "ghost", "")
    key = "netrunner_paradox_needle"
    assert GEAR[key].bonded
    _, state = db.apply(1, 2, 3, "test", "gear", key)
    assert state["players"]["3"]["inventory"][key] == 1
    assert key not in state["players"]["4"]["inventory"]
    assert not state["reward_outbox"] and not state["champion_awards"]
    _, state = db.apply(1, 2, 3, "equip", key)
    assert gear_effects(state["players"]["3"], "combat") == (2, 2, 0)
    db.apply(1, 2, 3, "unequip", "weapon")
    db.apply(1, 2, 4, "test", "gear", "arc_baton")
    with pytest.raises(CampaignError, match="Bonded"):
        db.apply(1, 2, 3, "geartrade", 4, key, "arc_baton")
    with pytest.raises(CampaignError, match="already own"):
        db.apply(1, 2, 3, "test", "gear", key)
    assert key not in db.load(1, 5)["players"]["3"]["inventory"]
    assert not db.load(1, 5)["cheat_assisted"]


def test_bounded_resources_restore_and_audit(tmp_path):
    db = build(tmp_path, Low())
    join(db)
    mark(db)
    db.apply(1, 2, 3, "test", "credits", "20")
    db.apply(1, 2, 3, "test", "xp", "30")
    db.apply(1, 2, 3, "test", "gear", "pulse_shield")
    db.apply(1, 2, 3, "equip", "pulse_shield")
    db.apply(1, 2, 3, "fight")
    _, state = db.apply(1, 2, 3, "test", "restore", "")
    assert state["players"]["3"]["hp"] == 19
    assert state["players"]["3"]["charges"]["pulse_shield"] == 3
    assert state["players"]["3"]["credits"] == 30
    with sqlite3.connect(db.path) as conn:
        rows = conn.execute("SELECT actor,operation,value FROM campaign_test_audit ORDER BY revision").fetchall()
    assert rows == [("3", "enable", "CONFIRM"), ("3", "credits", "20"), ("3", "xp", "30"),
                    ("3", "gear", "pulse_shield"), ("3", "restore", "")]
    assert state["encounter"] and state["players"]["3"]["xp"] == 30


@pytest.mark.parametrize("action,value", [("credits", "1001"), ("credits", "0"), ("xp", "301"),
                                          ("xp", "not-a-number"), ("gear", "bad-key"), ("next", "impossible")])
def test_invalid_actions_fail_without_mutations(tmp_path, action, value):
    db = build(tmp_path)
    join(db)
    _, prior = mark(db)
    with pytest.raises(CampaignError):
        db.apply(1, 2, 3, "test", action, value)
    assert db.load(1, 2) == prior


def private_context(user=3):
    return NS(guild=None, channel=NS(type=discord.ChannelType.private),
              author=NS(id=user, bot=False), command=NS(name="cybertest"), send=AsyncMock())


def fake_bot(owner=3, channel_guild=1, kind=discord.ChannelType.text):
    channel = NS(id=2, guild=NS(id=channel_guild), type=kind, name="neon-goon-city", send=AsyncMock())
    guild = NS(id=1, owner_id=owner, fetch_channels=AsyncMock(return_value=[channel]))
    return NS(fetch_guild=AsyncMock(return_value=guild), fetch_channel=AsyncMock(return_value=channel)), channel


@pytest.mark.asyncio
async def test_private_owner_gate_and_no_public_results(tmp_path, monkeypatch):
    from src import server_layout
    monkeypatch.setattr(server_layout, "read_state", lambda: {"1": {"channels": {"campaign": 2}}})
    db = build(tmp_path)
    join(db)
    db.apply(1, 2, 3, "explore", "Scout")
    bot, campaign_channel = fake_bot()
    award = AsyncMock()
    cog = CyberpunkCampaignCog(bot, store=db, award_campaign=award)
    cog._flush_collection = AsyncMock()
    cog._flush_champions = AsyncMock()
    ctx = private_context(user=4)
    assert private_test_context(ctx)
    assert await cog.cog_check(ctx)
    await cog.cyber_test.callback(cog, ctx, "1", "2", "enable", value="CONFIRM")
    assert not db.load(1, 2)["cheat_assisted"]
    bot.fetch_channel.assert_not_awaited()
    assert "Unable to verify" in ctx.send.await_args.args[0]
    # Actual server-context invocation is ignored silently, even for its owner.
    ctx.guild = NS(id=1, owner_id=3)
    ctx.channel = campaign_channel
    ctx.author.id = 3
    ctx.send.reset_mock()
    assert not private_test_context(ctx)
    await cog.cyber_test.callback(cog, ctx, "1", "2", "enable", value="CONFIRM")
    ctx.send.assert_not_awaited()
    assert not db.load(1, 2)["cheat_assisted"]
    # Owner DM succeeds and leaves existing reward delivery untouched.
    ctx = private_context()
    await cog.cyber_test.callback(cog, ctx, "1", "2", "enable", value="CONFIRM")
    await cog.cyber_test.callback(cog, ctx, "1", "2", "gear", value="netrunner_paradox_needle")
    state = db.load(1, 2)
    assert state["cheat_assisted"]
    assert state["players"]["3"]["inventory"]["netrunner_paradox_needle"] == 1
    assert "Paradox Needle" in ctx.send.await_args.args[0]
    assert state["reward_outbox"] and not state["reward_outbox"][0]["delivered"]
    assert "Paradox Needle" not in " ".join(state["journal"])
    assert "private test-mode adjustment" not in " ".join(state["journal"])
    campaign_channel.send.assert_not_awaited()
    cog._flush_collection.assert_not_awaited()
    cog._flush_champions.assert_not_awaited()
    award.assert_not_awaited()
    # The owner is reverified on every command, not cached.
    bot.fetch_guild.return_value.owner_id = 4
    await cog.cyber_test.callback(cog, ctx, "1", "2", "credits", value="50")
    assert db.load(1, 2)["players"]["3"]["credits"] == 10
    assert "Unable to verify" in ctx.send.await_args.args[0]
    help_bot = NS(walk_commands=lambda: [cog.cyber_test])
    assert not catalog(help_bot, "curse")
    assert catalog(help_bot, "curse", admin=True)[0]["restrictions"] == ["server owner only"]


@pytest.mark.asyncio
@pytest.mark.parametrize("configured,channel_guild,kind", [(9, 1, discord.ChannelType.text),
                                                           (2, 99, discord.ChannelType.text),
                                                           (2, 1, discord.ChannelType.voice)])
async def test_wrong_or_cross_server_targets_fail_closed(tmp_path, monkeypatch, configured, channel_guild, kind):
    from src import server_layout
    monkeypatch.setattr(server_layout, "read_state", lambda: {"1": {"channels": {"campaign": configured}}})
    bot, _ = fake_bot(channel_guild=channel_guild, kind=kind)
    db = build(tmp_path)
    cog = CyberpunkCampaignCog(bot, store=db)
    ctx = private_context()
    await cog.cyber_test.callback(cog, ctx, "1", "2", "enable", value="CONFIRM")
    assert db.load(1, 2) is None
    assert "Unable to verify" in ctx.send.await_args.args[0]


@pytest.mark.asyncio
async def test_legacy_channel_unique_current_name_and_missing_id_guidance(tmp_path, monkeypatch):
    from src import server_layout
    monkeypatch.setattr(server_layout, "read_state", lambda: {})
    bot, channel = fake_bot()
    db = build(tmp_path)
    cog = CyberpunkCampaignCog(bot, store=db)
    ctx = private_context()
    await cog.cyber_test.callback(cog, ctx)
    assert "Developer Mode" in ctx.send.await_args.args[0]
    bot.fetch_guild.assert_not_awaited()
    await cog.cyber_test.callback(cog, ctx, "not-an-ID", "2", "enable", value="CONFIRM")
    bot.fetch_guild.assert_not_awaited()
    await cog.cyber_test.callback(cog, ctx, "1", "2", "enable", value="CONFIRM")
    assert db.load(1, 2)["cheat_assisted"]
    guild = bot.fetch_guild.return_value
    guild.fetch_channels.return_value = [channel, NS(id=5, type=discord.ChannelType.text, name="neon-goon-city")]
    await cog.cyber_test.callback(cog, ctx, "1", "2", "status")
    assert "Unable to verify" in ctx.send.await_args.args[0]
    ctx.channel.type = discord.ChannelType.group
    ctx.send.reset_mock()
    await cog.cyber_test.callback(cog, ctx, "1", "2", "status")
    ctx.send.assert_not_awaited()


def menu_bot(*guild_ids):
    guilds, channels = {}, {}
    for guild_id in guild_ids:
        channel = NS(id=guild_id + 10, guild=NS(id=guild_id), type=discord.ChannelType.text,
                     name="neon-goon-city", send=AsyncMock())
        channels[channel.id] = channel
        guilds[guild_id] = NS(id=guild_id, name=f"Guild {guild_id}", owner_id=3,
                              text_channels=[channel], fetch_channels=AsyncMock(return_value=[channel]))
    bot = NS(guilds=list(guilds.values()), fetch_guild=AsyncMock(side_effect=lambda key: guilds[key]),
             fetch_channel=AsyncMock(side_effect=lambda key: channels[key]))
    return bot, guilds, channels


def menu_context(user=3):
    ctx = private_context(user)
    ctx.command.name = "cybercheat"
    return ctx


@pytest.mark.asyncio
async def test_private_menu_discovers_own_active_campaign_and_hides_public_labels(tmp_path, monkeypatch):
    from src import server_layout
    monkeypatch.setattr(server_layout, "read_state", lambda: {"1": {"channels": {"campaign": 11}}})
    db = build(tmp_path, Low())
    join(db, channel=11)
    bot, _, channels = menu_bot(1)
    cog = CyberpunkCampaignCog(bot, store=db)
    cog._flush_collection = AsyncMock()
    cog._flush_champions = AsyncMock()
    ctx = menu_context()
    assert await cog.cog_check(ctx)
    help_bot = NS(walk_commands=lambda: [cog.cyber_cheat])
    assert not catalog(help_bot, "curse")
    assert catalog(help_bot, "curse", admin=True)[0]["restrictions"] == ["server owner only"]
    await cog.cyber_cheat.callback(cog, ctx)
    menu = ctx.send.await_args.args[0]
    assert "Guild 1" in menu and "Normal campaign" in menu
    for command in ("enable CONFIRM", "restore", "next easy", "gear", "credits", "xp", "catalog"):
        assert f"?cybercheat {command}" in menu
    assert "?cybertest " not in menu
    assert len(menu) < 1900 and "Available grant room" in menu
    await cog.cyber_cheat.callback(cog, ctx, "enable", value="CONFIRM")
    assert TEST_MARK in ctx.send.await_args.args[0]
    assert TEST_MARK.startswith("CHEAT MODE") and LEGACY_TEST_MARK not in ctx.send.await_args.args[0]
    await cog.cyber_cheat.callback(cog, ctx, "xp", value="60")
    assert db.load(1, 11)["players"]["3"]["xp"] == 60
    await cog.cyber_cheat.callback(cog, ctx, "next", value="easy")
    await cog.cyber_cheat.callback(cog, ctx)
    assert "Next encounter override: Easy" in ctx.send.await_args.args[0]
    await cog.cyber_cheat.callback(cog, ctx, "catalog", value="solo 2")
    assert "Dawncleaver" in ctx.send.await_args.args[0]
    with sqlite3.connect(db.path) as conn:
        rows = conn.execute("SELECT operation,value FROM campaign_test_audit ORDER BY revision").fetchall()
    assert rows == [("enable", "CONFIRM"), ("xp", "60"), ("next", "easy")]
    channels[11].send.assert_not_awaited()
    cog._flush_collection.assert_not_awaited()
    cog._flush_champions.assert_not_awaited()
    # Exercise public command entry points, including a fresh game action, not
    # just the formatter. Real odds and mechanical outcomes still appear.
    public = NS(guild=NS(id=1), channel=channels[11], author=NS(id=3), send=AsyncMock())
    await cog.cyber_status.callback(cog, public)
    await cog.cyber_tactics.callback(cog, public)
    await cog.cyber_journal.callback(cog, public)
    await cog.cyber_fight.callback(cog, public, "guarded")
    messages = "\n".join(call.args[0] for call in public.send.await_args_list)
    assert "DC 9" in messages and "guarded" in messages
    assert TEST_MARK not in messages and LEGACY_TEST_MARK not in messages
    assert "private test-mode adjustment" not in messages and "override:" not in messages
    state = db.load(1, 11)
    assert "cheat-assisted" not in context_summary(state)
    assert state["cheat_assisted"] and state["encounter"]["test_difficulty"] == "easy"
    ctx.send.reset_mock()
    await cog.cyber_cheat.callback(cog, ctx)
    menu = ctx.send.await_args.args[0]
    assert "During combat" in menu and "Current encounter override: Easy" in menu
    await cog.cyber_cheat.callback(cog, ctx, "restore")
    assert TEST_MARK in ctx.send.await_args.args[0] and "no turn spent" in ctx.send.await_args.args[0]
    await cog.cyber_cheat.callback(cog, ctx, "xp", value="10")
    assert "outside combat" in ctx.send.await_args.args[0]
    # Owner and private DM checks are performed again on every command.
    before = db.load(1, 11)
    ctx.guild = public.guild
    ctx.channel = public.channel
    ctx.send.reset_mock()
    await cog.cyber_cheat.callback(cog, ctx, "restore")
    ctx.send.assert_not_awaited()
    ctx = menu_context(user=4)
    await cog.cyber_cheat.callback(cog, ctx, "restore")
    assert "No active campaign" in ctx.send.await_args.args[0]
    assert db.load(1, 11) == before
    # A stale gateway owner cannot authorize the current owner via cached state.
    bot.fetch_guild.side_effect = lambda key: NS(id=key, owner_id=4)
    ctx = menu_context()
    await cog.cyber_cheat.callback(cog, ctx, "restore")
    assert "Could not verify" in ctx.send.await_args.args[0]
    assert db.load(1, 11) == before
    ctx.channel.type = discord.ChannelType.group
    ctx.send.reset_mock()
    await cog.cyber_cheat.callback(cog, ctx)
    ctx.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_multiple_owned_campaigns_require_menu_selection_and_reject_stale_target(tmp_path, monkeypatch):
    from src import server_layout
    monkeypatch.setattr(server_layout, "read_state", lambda: {})
    db = build(tmp_path)
    join(db, channel=11)
    db.apply(2, 12, 3, "start")
    db.apply(2, 12, 3, "create", "solo")
    bot, guilds, _ = menu_bot(1, 2)
    cog = CyberpunkCampaignCog(bot, store=db)
    ctx = menu_context()
    await cog.cyber_cheat.callback(cog, ctx, "enable", value="CONFIRM")
    assert "select 1" in ctx.send.await_args.args[0] and "2. Guild 2" in ctx.send.await_args.args[0]
    assert not db.load(1, 11)["cheat_assisted"] and not db.load(2, 12)["cheat_assisted"]
    await cog.cyber_cheat.callback(cog, ctx, "select", value="2")
    assert "Guild 2" in ctx.send.await_args.args[0]
    await cog.cyber_cheat.callback(cog, ctx, "enable", value="CONFIRM")
    assert not db.load(1, 11)["cheat_assisted"] and db.load(2, 12)["cheat_assisted"]
    # Ownership changes after menu selection: cached list now contains only the
    # other campaign. Never fall through automatically to that other campaign.
    guilds[2].owner_id = 4
    await cog.cyber_cheat.callback(cog, ctx, "credits", value="20")
    assert "no longer active or owned" in " ".join(call.args[0] for call in ctx.send.await_args_list)
    assert db.load(1, 11)["players"]["3"]["credits"] == db.load(2, 12)["players"]["3"]["credits"] == 10
    # After a reset the saved selection number cannot point to a new campaign.
    guilds[2].owner_id = 3
    await cog.cyber_cheat.callback(cog, ctx, "targets")
    with sqlite3.connect(db.path) as conn:
        conn.execute("DELETE FROM campaigns WHERE guild='2' AND channel='12'")
    db.apply(2, 12, 3, "start")
    await cog.cyber_cheat.callback(cog, ctx, "select", value="2")
    assert "selection has changed" in " ".join(call.args[0] for call in ctx.send.await_args_list)
    assert not db.load(2, 12)["cheat_assisted"]


def test_atomic_campaign_identity_and_legacy_public_journal(tmp_path):
    import json
    db = build(tmp_path)
    join(db)
    old = db.load(1, 2)["campaign_id"]
    with sqlite3.connect(db.path) as conn:
        conn.execute("DELETE FROM campaigns")
    join(db)
    with pytest.raises(CampaignError, match="no longer active"):
        db.apply(1, 2, 3, "test", "enable", "CONFIRM", expected_campaign_id=old)
    assert not db.load(1, 2)["cheat_assisted"]
    state = db.load(1, 2)
    state["journal"].extend(["The owner made a private test-mode adjustment.",
                             "Welcome to Neon Goon City. " + LEGACY_TEST_MARK,
                             "Welcome to Neon Goon City. " + TEST_MARK,
                             "Test override: Easy for this encounter only. Ordinary gameplay"])
    with sqlite3.connect(db.path) as conn:
        conn.execute("UPDATE campaigns SET data=?", (json.dumps(state),))
    loaded = db.load(1, 2)
    assert loaded["journal"][-1] == "Ordinary gameplay"
    assert TEST_MARK not in context_summary(loaded)
    assert LEGACY_TEST_MARK not in context_summary(loaded)
    assert "private test-mode adjustment" not in context_summary(loaded)
