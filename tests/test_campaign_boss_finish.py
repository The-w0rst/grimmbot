import json
import random
import sqlite3
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
import pytest

from cogs.cyberpunk_campaign_cog import CyberpunkCampaignCog
from src.campaign import CampaignStore, CampaignError, TEST_MARK, QUESTS, context_summary
from src.campaign_boss_finish import BOSS_DEFEATS, boss_defeat
from src.campaign_progression import BOSSES
from src import server_layout


class High:
    def randint(self, low, high):
        return high


class Low:
    def randint(self, low, high):
        return low


def save(store, state):
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE campaigns SET data=? WHERE guild='1' AND channel='11'", (json.dumps(state),))


def boss_store(tmp_path, *, enabled=True, name="game", final=True):
    store = CampaignStore(tmp_path / f"{name}.sqlite", High(), random.Random(17))
    store.apply(1, 11, 3, "start", "medium", "short")
    store.apply(1, 11, 3, "create", "solo")
    if enabled:
        store.apply(1, 11, 3, "test", "enable", "CONFIRM")
    if final:
        for _ in range(len(QUESTS) - 1):
            store.apply(1, 11, 3, "act", "combat", "advance")
    store.rng = Low()
    _, state = store.apply(1, 11, 3, "fight")
    assert state["encounter"]["boss"] and state["turn"] == "3"
    return store, state


def test_exactly_twenty_distinct_original_comedic_scenes():
    assert len(BOSS_DEFEATS) == len(set(BOSS_DEFEATS)) == 20
    for i, line in enumerate(BOSS_DEFEATS):
        assert boss_defeat(NS(randint=lambda low, high: i)) == line
    assert len({boss_defeat(random.Random(i)) for i in range(300)}) == 20


def test_finish_matches_normal_final_boss_rewards_and_never_repeats(tmp_path):
    cheat, snapshot = boss_store(tmp_path)
    # Both branches have the identical genuine, active boss snapshot and RNG.
    snapshot["encounter"]["hp"] = 1
    save(cheat, snapshot)
    normal = CampaignStore(tmp_path / "normal.sqlite", High(), random.Random(17))
    with normal._connect() as db:
        normal._save(db, 1, 11, snapshot)
    cheat.loot_rng = random.Random(17)
    result, updated = cheat.apply(1, 11, 3, "test", "finish", str(snapshot["revision"]),
                                  expected_campaign_id=snapshot["campaign_id"])
    _, regular = normal.apply(1, 11, 3, "fight")
    for key in ("players", "wins", "losses", "routes", "chapter", "progress", "encounter", "villains",
                "chapter_contributors", "reward_outbox", "champion_awards", "turn", "ending"):
        assert updated[key] == regular[key], key
    assert updated["chapter"] == len(QUESTS) and updated["encounter"] is None
    assert result.startswith(BOSS_DEFEATS[0]) and "Victory! +10 XP and +5 credits each." in result
    assert updated["players"]["3"]["xp"] - snapshot["players"]["3"]["xp"] == 30
    assert updated["players"]["3"]["credits"] - snapshot["players"]["3"]["credits"] == 20
    assert updated["champion_awards"] == {"3": False}
    earned = {row["item"] for row in updated["reward_outbox"]}
    assert set(BOSSES[-1][1:]) <= earned
    assert TEST_MARK not in result and "private test" not in context_summary(updated).lower()
    assert result[:350] in updated["journal"]
    with sqlite3.connect(cheat.path) as db:
        assert db.execute("SELECT operation,value FROM campaign_test_audit WHERE operation='finish'").fetchall() == [
            ("finish", str(snapshot["revision"]))]
    with pytest.raises(CampaignError):
        cheat.apply(1, 11, 3, "test", "finish", str(updated["revision"]))
    assert cheat.load(1, 11) == updated


@pytest.mark.parametrize("invalid", ["disabled", "stale", "ordinary", "other_turn", "paused", "down", "no_boss"])
def test_finish_fails_closed_without_any_state_mutation(tmp_path, invalid):
    db, state = boss_store(tmp_path, enabled=invalid != "disabled", final=False)
    if invalid == "ordinary":
        state["encounter"]["boss"] = False
    elif invalid == "other_turn":
        state["turn"] = "9"
    elif invalid == "paused":
        state["players"]["3"]["paused"] = True
    elif invalid == "down":
        state["players"]["3"]["hp"] = 0
    elif invalid == "no_boss":
        state["encounter"] = None
    save(db, state)
    before = db.load(1, 11)
    revision = before["revision"] - int(invalid == "stale")
    with pytest.raises(CampaignError):
        db.apply(1, 11, 3, "test", "finish", str(revision))
    assert db.load(1, 11) == before


def private_fixture(monkeypatch):
    guild = NS(id=1, name="Test guild", owner_id=3, me=NS(id=99))
    channel = NS(id=11, name="neon-goon-city", guild=guild, type=discord.ChannelType.text,
                 permissions_for=lambda _: NS(view_channel=True, send_messages=True), send=AsyncMock())
    guild.text_channels = [channel]
    guild.get_channel = lambda identifier: channel if identifier == channel.id else None
    guild.fetch_channels = AsyncMock(return_value=[channel])
    bot = NS(guilds=[guild], fetch_guild=AsyncMock(return_value=guild), fetch_channel=AsyncMock(return_value=channel))
    monkeypatch.setattr(server_layout, "read_state", lambda: {"1": {"channels": {"campaign": 11}}})
    ctx = NS(guild=None, channel=NS(type=discord.ChannelType.private), author=NS(id=3, bot=False), send=AsyncMock())
    return ctx, bot, channel


@pytest.mark.asyncio
async def test_actual_private_menu_finish_sends_only_public_result_and_flushes(tmp_path, monkeypatch):
    db, original = boss_store(tmp_path, final=False)
    ctx, bot, channel = private_fixture(monkeypatch)
    cog = CyberpunkCampaignCog(bot, store=db)
    cog.hall = AsyncMock()
    cog._flush_collection = AsyncMock()
    cog._flush_champions = AsyncMock()
    await cog.cyber_cheat.callback(cog, ctx, "glitchfinish")
    updated = db.load(1, 11)
    assert updated["chapter"] == original["chapter"] + 1
    assert channel.send.await_count == 1
    public = channel.send.await_args.args[0]
    assert "Victory!" in public and public.startswith(BOSS_DEFEATS[0])
    assert TEST_MARK not in public and "cybercheat" not in public and "glitchfinish" not in public
    assert "Boss victory saved." in ctx.send.await_args.args[0]
    assert cog.hall.action.await_args.args[0].channel is channel
    assert cog.hall.action.await_args.args[2] == "fight"
    assert cog._flush_collection.await_args.args[0].channel is channel
    assert cog._flush_champions.await_args.args[0].guild is channel.guild
    await cog.cyber_cheat.callback(cog, ctx, "finish")
    assert db.load(1, 11) == updated and channel.send.await_count == 1


@pytest.mark.asyncio
async def test_owner_public_dm_and_channel_access_denials(tmp_path, monkeypatch):
    db, _ = boss_store(tmp_path, final=False)
    ctx, bot, channel = private_fixture(monkeypatch)
    cog = CyberpunkCampaignCog(bot, store=db)
    before = db.load(1, 11)
    ctx.guild = channel.guild
    ctx.channel = channel
    await cog.cyber_cheat.callback(cog, ctx, "finish")
    ctx.send.assert_not_awaited()
    ctx.guild = None
    ctx.channel = NS(type=discord.ChannelType.private)
    ctx.author.id = 4
    await cog.cyber_cheat.callback(cog, ctx, "finish")
    ctx.author.id = 3
    channel.permissions_for = lambda _: NS(view_channel=True, send_messages=False)
    await cog.cyber_cheat.callback(cog, ctx, "finish")
    assert "No boss was changed" in ctx.send.await_args.args[0]
    assert db.load(1, 11) == before
    channel.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_delivery_failure_still_saves_exactly_once(tmp_path, monkeypatch):
    db, state = boss_store(tmp_path, final=False)
    ctx, bot, channel = private_fixture(monkeypatch)
    cog = CyberpunkCampaignCog(bot, store=db)
    channel.send.side_effect = discord.Forbidden(NS(status=403, reason="Forbidden"), "denied")
    await cog.cyber_cheat.callback(cog, ctx, "finish")
    updated = db.load(1, 11)
    assert updated["wins"] == state["wins"] + 1 and updated["encounter"] is None
    assert "Boss victory and rewards are saved" in ctx.send.await_args.args[0]
    await cog.cyber_cheat.callback(cog, ctx, "finish")
    assert db.load(1, 11) == updated and channel.send.await_count == 1


def test_multiplayer_finisher_contribution_and_concurrent_no_duplicate(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    db = CampaignStore(tmp_path / "party.sqlite", High(), random.Random(42))
    db.apply(1, 11, 3, "start", "medium", "short")
    for member in (3, 4, 5):
        db.apply(1, 11, member, "create", "solo")
    db.apply(1, 11, 3, "test", "enable", "CONFIRM")
    db.apply(1, 11, 5, "pause")
    for _ in range(len(QUESTS) - 1):
        state = db.load(1, 11)
        db.apply(1, 11, int(state["turn"]), "act", "combat", "advance")
    db.rng = Low()
    for _ in range(8):
        state = db.load(1, 11)
        encounter = state["encounter"]
        if encounter and state["turn"] == "3" and "4" in encounter["contributors"]:
            break
        db.apply(1, 11, int(state["turn"]), "fight")
    before = db.load(1, 11)
    assert before["turn"] == "3" and before["encounter"]["boss"]
    assert "4" in before["encounter"]["contributors"]

    def attempt(_):
        try:
            return db.apply(1, 11, 3, "test", "finish", str(before["revision"]))
        except CampaignError:
            return None

    with ThreadPoolExecutor(2) as executor:
        results = list(executor.map(attempt, range(2)))
    assert sum(result is not None for result in results) == 1
    after = db.load(1, 11)
    assert after["wins"] == before["wins"] + 1 and after["chapter"] == len(QUESTS)
    assert after["champion_awards"] == {"3": False, "4": False}
    rows = after["reward_outbox"]
    trophy, finisher = BOSSES[-1][1:]
    assert {row["member_id"] for row in rows if row["item"] == trophy} == {"3", "4"}
    assert [row["member_id"] for row in rows if row["item"] == finisher] == ["3"]
    assert after["players"]["5"] == before["players"]["5"]
