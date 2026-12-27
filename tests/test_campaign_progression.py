"""Verify actual campaign commands, choices, gear and durable boss collectibles."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import json
import sqlite3

import pytest

from cogs import cyberpunk_campaign_cog as mod
from src.campaign import CampaignError, CampaignStore, quest
from src.campaign_progression import BOSSES, GEAR, CHAPTER_COLLECTIBLES


class High:
    def randint(self, low, high):
        return high


class Low:
    def randint(self, low, high):
        return low


class Rolls:
    def __init__(self, *rolls):
        self.rolls = iter(rolls)

    def randint(self, low, high):
        roll = next(self.rolls)
        assert low <= roll <= high
        return roll


def activate(db, guild=1, channel=10, member=100, kind="netrunner"):
    db.apply(guild, channel, member, "create", kind, "")


def test_branch_choice_changes_check_reward_and_persists(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", Rolls(8, 20))
    activate(store)
    out, state = store.apply(1, 10, 100, "choose", "community")
    assert "clinic" in out
    assert quest(state)[4] == 10
    assert "clinic" in quest(state)[2]
    with pytest.raises(CampaignError, match="already chosen"):
        store.apply(1, 10, 100, "choose", "broker")
    result, state = store.apply(1, 10, 100, "act", "medicine", "bring emergency power")
    assert "d20 8+2 vs DC 10: success" in result
    assert state["progress"] == 1
    store.apply(1, 10, 100, "act", "medicine", "repair the clinic relay")
    reopened = CampaignStore(store.path, High())
    saved = reopened.load(1, 10)
    assert saved["chapter"] == 1 and saved["routes"] == {"0": "community"}
    assert saved["players"]["100"]["inventory"]["med_patch"] == 1
    assert saved["players"]["100"]["credits"] == 25

    activate(reopened, guild=2)
    reopened.apply(2, 10, 100, "choose", "broker")
    assert quest(reopened.load(2, 10))[4] == 12
    for _ in range(2):
        reopened.apply(2, 10, 100, "act", "tech", "recover the broker relay")
    other = reopened.load(2, 10)["players"]["100"]
    assert other["credits"] == 30 and other["inventory"]["coil_glove"] == 1
    assert "med_patch" not in other["inventory"]


def test_route_is_locked_after_even_failed_roll(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", Low())
    activate(store)
    store.apply(1, 10, 100, "act", "tech", "attempt")
    assert store.load(1, 10)["progress"] == 0
    with pytest.raises(CampaignError, match="before the first"):
        store.apply(1, 10, 100, "choose", "broker")


def test_gear_purchase_and_equipment_have_mechanical_effect(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", High())
    activate(store, kind="solo")
    for _ in range(2):
        store.apply(1, 10, 100, "act", "combat", "save the relay")
    store.apply(1, 10, 100, "buy", "padded_vest")
    store.apply(1, 10, 100, "equip", "padded_vest")
    store.apply(1, 10, 100, "equip", "arc_baton")
    state = store.load(1, 10)
    player = state["players"]["100"]
    assert player["credits"] == 25 - GEAR["padded_vest"].price
    assert player["equipment"] == {"weapon": "arc_baton", "armor": "padded_vest", "tool": None, "cyberware": None}
    with pytest.raises(CampaignError, match="already own"):
        store.apply(1, 10, 100, "buy", "padded_vest")
    with pytest.raises(CampaignError, match="Not enough credits"):
        store.apply(1, 10, 100, "buy", "neon_blade")
    store = CampaignStore(store.path, Rolls(15, 2, 3))
    out, after = store.apply(1, 10, 100, "fight")
    assert "hit for 3" in out and "strikes back for 2" in out
    assert after["players"]["100"]["hp"] == player["hp"] - 2
    with pytest.raises(CampaignError, match="outside combat"):
        store.apply(1, 10, 100, "unequip", "weapon")
    assert after["encounter"]["villain"] == "switchback"


def test_recurring_rival_escalates_and_boss_trophies_only_for_contributors(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", High())
    for member in (100, 200, 300):
        activate(store, member=member, kind="solo")
    # First objective progress from member 100, then the rest fight the boss.
    store.apply(1, 10, 100, "act", "combat", "secure the relay")
    _, state = store.apply(1, 10, 200, "fight")
    assert state["encounter"]["boss"] and state["encounter"]["contributors"] == ["200"]
    assert state["encounter"]["hp"] == 8
    # Reopen while the boss is active: next attack is the decisive one.
    store = CampaignStore(store.path, High())
    out, state = store.apply(1, 10, 300, "fight")
    assert "Boss defeated" in out and state["chapter"] == 1
    pending = state["reward_outbox"]
    boss_rewards = [r for r in pending if ":boss:" in r["event_id"]]
    assert {(r["member_id"], r["item"]) for r in boss_rewards} == {
        ("200", BOSSES[0][1]), ("300", BOSSES[0][1]), ("300", BOSSES[0][2])
    }
    assert {r["rarity"] for r in boss_rewards} == {"rare", "legendary"}
    assert all(r["event_id"].startswith(f"campaign:{state['campaign_id']}:boss:1:") for r in boss_rewards)
    assert state["villains"]["switchback"]["defeats"] == 1
    # The same rival returns with stronger defenses, without another old trophy.
    out, after = store.apply(1, 10, 100, "fight")
    assert "Switchback" in out and "improved defenses" in out
    assert after["encounter"]["max_hp"] == 7 + 2 + 6 + 2
    assert after["reward_outbox"] == pending
    assert after["villains"]["switchback"]["encounters"] == 2


def test_boss_retreat_has_no_trophy_and_paused_contributors_are_excluded(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", High())
    activate(store, kind="solo")
    activate(store, member=200, kind="solo")
    store.apply(1, 10, 100, "act", "combat", "find relay")
    store.rng = Low()
    for _ in range(50):
        state = store.load(1, 10)
        if state["losses"]:
            break
        store.apply(1, 10, int(state["turn"]), "fight")
    state = store.load(1, 10)
    assert state["losses"] == 1 and state["progress"] == 1
    assert [r["item"] for r in state["reward_outbox"]] == [CHAPTER_COLLECTIBLES[0]["objective"].name]
    assert state["villains"]["switchback"]["retreats"] == 1

    # The first current player contributes, then pauses; the remaining player finishes.
    store.rng = High()
    first = store.load(1, 10)["turn"]
    store.apply(1, 10, int(first), "fight")
    assert store.load(1, 10)["encounter"]["contributors"] == [first]
    store.apply(1, 10, int(first), "pause")
    remaining = "100" if first == "200" else "200"
    for _ in range(5):
        state = store.load(1, 10)
        if not state["encounter"]:
            break
        store.apply(1, 10, int(remaining), "fight")
    state = store.load(1, 10)
    assert state["chapter"] == 1
    boss_rewards = [row for row in state["reward_outbox"] if ":boss:" in row["event_id"]]
    assert len(boss_rewards) == 2
    assert {row["member_id"] for row in boss_rewards} == {remaining}


def test_version_one_save_keeps_sheet_and_existing_fight(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", High())
    activate(store, kind="solo")
    state = store.load(1, 10)
    state["version"] = 1
    for key in ("routes", "route_locks", "villains", "ending", "campaign_id", "reward_outbox", "chapter_contributors"):
        state.pop(key)
    player = state["players"]["100"]
    player.pop("equipment")
    player["credits"] = 53
    state["encounter"] = {"name": "old foe", "hp": 6, "max_hp": 7}
    state["progress"] = 1
    with sqlite3.connect(store.path) as conn:
        conn.execute("UPDATE campaigns SET data = ?", (json.dumps(state),))
    reopened = CampaignStore(store.path, High())
    migrated = reopened.load(1, 10)
    assert migrated["encounter"] == state["encounter"]
    assert migrated["players"]["100"]["credits"] == 53
    assert migrated["players"]["100"]["equipment"] == {"weapon": None, "armor": None, "tool": None, "cyberware": None}
    out, after = reopened.apply(1, 10, 100, "fight")
    assert "old foe" in out and "DC 11" in out
    assert after["chapter"] == 1 and after["campaign_id"]
    assert [r["item"] for r in after["reward_outbox"]] == [CHAPTER_COLLECTIBLES[0]["combat"].name]
    # Only the newly observed winning attack counts; legacy opponents never become retroactive bosses.


def test_ending_reflects_prior_branch_choices_without_boss_trophies(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", High())
    activate(store)
    activate(store, guild=2)
    for gid, choices in ((1, ("community", "witness", "liberate", "rescue", "accord")),
                         (2, ("broker", "splice", "deal", "hunt", "accord"))):
        for route in choices:
            store.apply(gid, 10, 100, "choose", route)
            for _ in range(2):
                store.apply(gid, 10, 100, "act", "tech", "solve current route")
    first, second = store.load(1, 10), store.load(2, 10)
    assert "people's accord" in first["ending"]
    assert "Negotiated accord" in second["ending"]
    for state in (first, second):
        assert len(state["reward_outbox"]) == 10
        assert all(row["event_id"].endswith((":objective", ":route")) for row in state["reward_outbox"])


@pytest.mark.asyncio
async def test_actual_offline_commands_gear_boss_outbox_and_retry(tmp_path, monkeypatch):
    # A configured key must not override the explicit AI-off setting.
    monkeypatch.setenv("CURSE_GPT_ENABLED", "false")
    monkeypatch.setattr(mod, "OPENAI_KEY_CYCLE", object())
    completion = AsyncMock(side_effect=AssertionError("API must not be called"))
    monkeypatch.setattr(mod, "chat_completion", completion)
    store = CampaignStore(tmp_path / "campaign.sqlite3", High())
    channel = NS(id=10, name="neon-goon-city")
    ctx = NS(author=NS(id=100), guild=NS(id=1), channel=channel, send=AsyncMock())
    monkeypatch.setattr(mod, "configured_text_channel", lambda *args: channel)
    grants = set()
    attempts = []

    def award(guild, member, event, item, rarity):
        # The victory and outbox are already committed before collection I/O.
        saved = store.load(guild, channel.id)
        assert any(row["event_id"] == event and row["member_id"] == str(member) for row in saved["reward_outbox"])
        key = (guild, member, event, item, rarity)
        attempts.append(key)
        if key not in grants and rarity == "legendary":
            grants.add(key)  # Simulate the remote DB committing before a local acknowledgment failure.
            raise RuntimeError("ack interrupted")
        grants.add(key)
        return True

    cog = mod.CyberpunkCampaignCog(NS(), store, award_campaign=award)
    assert await cog.cog_check(ctx)
    await cog.cyber_start.callback(cog, ctx)
    await cog.cyber_create.callback(cog, ctx, "solo", background="street runner")
    await cog.cyber_quest.callback(cog, ctx)
    assert "community" in ctx.send.call_args.args[0]
    await cog.cyber_choose.callback(cog, ctx, "community")
    await cog.cyber_act.callback(cog, ctx, "medicine", action="repair clinic relay")
    # Solo boss takes two high attacks: first eight damage, second decisive.
    for _ in range(3):
        await cog.cyber_fight.callback(cog, ctx)
        if store.load(1, 10)["chapter"] == 1:
            break
    state = store.load(1, 10)
    assert state["chapter"] == 1 and state["players"]["100"]["inventory"]["med_patch"] == 1
    assert len(state["reward_outbox"]) == len(grants) == 5
    assert len([r for r in state["reward_outbox"] if r["delivered"]]) == 4

    # A different cog/process retries the pending stable event, not a second grant.
    restarted = mod.CyberpunkCampaignCog(NS(), CampaignStore(store.path, High()), award_campaign=award)
    await restarted.cyber_status.callback(restarted, ctx)
    assert all(row["delivered"] for row in store.load(1, 10)["reward_outbox"])
    assert len(grants) == 5 and len(attempts) == 6
    await restarted.cyber_villains.callback(restarted, ctx)
    assert "Switchback" in ctx.send.call_args.args[0]
    await restarted.cyber_shop.callback(restarted, ctx)
    assert "padded_vest" in ctx.send.call_args.args[0]
    await restarted.cyber_buy.callback(restarted, ctx, "padded_vest")
    await restarted.cyber_equip.callback(restarted, ctx, "padded_vest")
    await restarted.cyber_inventory.callback(restarted, ctx)
    assert "Padded Vest" in ctx.send.call_args.args[0]
    assert len(attempts) == 6
    completion.assert_not_called()


@pytest.mark.asyncio
async def test_campaign_boss_awards_real_member_collection(tmp_path, monkeypatch):
    """Exercise the production collector, not a replacement reward callback."""
    from src import gift_schedule as gifts

    collection_path = tmp_path / "gift_collection.sqlite3"
    monkeypatch.setattr(gifts, "DB_PATH", collection_path)
    monkeypatch.setenv("CURSE_GPT_ENABLED", "false")
    monkeypatch.setattr(mod, "OPENAI_KEY_CYCLE", object())
    completion = AsyncMock(side_effect=AssertionError("API must not be called"))
    monkeypatch.setattr(mod, "chat_completion", completion)
    campaign = CampaignStore(tmp_path / "campaign.sqlite3", High())
    channel = NS(id=10, name="neon-goon-city")
    ctx = NS(author=NS(id=100), guild=NS(id=1), channel=channel, send=AsyncMock())
    monkeypatch.setattr(mod, "configured_text_channel", lambda *args: channel)
    cog = mod.CyberpunkCampaignCog(NS(), campaign)
    await cog.cyber_start.callback(cog, ctx)
    await cog.cyber_create.callback(cog, ctx, "solo", background="street runner")
    await cog.cyber_choose.callback(cog, ctx, "community")
    await cog.cyber_act.callback(cog, ctx, "medicine", action="repair clinic relay")
    for _ in range(3):
        await cog.cyber_fight.callback(cog, ctx)
        if campaign.load(1, 10)["chapter"] == 1:
            break
    collection = gifts.GiftSchedule(collection_path)
    won = collection.collection(1, 100, "cyber")
    assert len(won) == 5 and {row[2] for row in won} == {"common", "rare", "legendary"}
    assert sum(row[-1] for row in won) == 5
    assert {row[1] for row in won} == set(BOSSES[0][1:]) | {
        CHAPTER_COLLECTIBLES[0][key].name for key in ("objective", "combat", "route")
    }
    assert not collection.collection(1, 200) and not collection.collection(2, 100)
    resumed = mod.CyberpunkCampaignCog(NS(), CampaignStore(campaign.path, High()))
    await resumed.cyber_status.callback(resumed, ctx)
    assert collection.collection(1, 100, "cyber") == won
    assert all(row["delivered"] for row in campaign.load(1, 10)["reward_outbox"])
    completion.assert_not_called()
