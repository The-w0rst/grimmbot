"""Offline side encounters and bounded optional friendship benefits."""
import sqlite3
from types import SimpleNamespace as NS
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import AsyncMock

import pytest

from cogs import cyberpunk_campaign_cog as mod
from src.campaign import CampaignError, CampaignStore
from src.campaign_action_hints import next_actions
from src.campaign_hall import public_action
from src.campaign_side_events import EVENTS, current_event, event_status
from src.character_bonds import CharacterBonds


class High:
    def randint(self, low, high):
        return high


class Low:
    def randint(self, low, high):
        return low


class Pick:
    def __init__(self, index):
        self.index = index

    def randint(self, low, high):
        if (low, high) == (1, 20):
            return 20
        return min(high, self.index)


def create(store, *users):
    for user in users:
        store.apply(1, 10, user, "create", "solo")


def test_all_fifteen_curated_encounters_persist_and_never_lock_route_or_advance_quest(tmp_path):
    assert len(EVENTS) == 15
    for host in ("grimm", "bloom", "curse", "squad"):
        entries = [key for key, event in EVENTS.items() if event.host == host]
        for index, key in enumerate(entries):
            store = CampaignStore(tmp_path / f"{key}.sqlite3", Pick(index * 3))
            create(store, 100)
            before = store.load(1, 10)
            offer, state = store.apply(1, 10, 100, "sideeventoffer", host)
            row = current_event(state)
            assert row["event"] == key and row["code"] in offer
            reopened = CampaignStore(store.path, High())
            assert current_event(reopened.load(1, 10)) == row
            result, updated = reopened.apply(1, 10, 100, "sideeventresolve", row["code"], "A")
            assert EVENTS[key].title in result
            assert updated["progress"] == before["progress"] == 0
            assert updated["route_locks"] == before["route_locks"] == []
            assert updated["turn"] == before["turn"]
            assert updated["encounter"] is None
            assert updated["wins"] == before["wins"] == 0
            assert updated["players"]["100"]["credits"] - before["players"]["100"]["credits"] <= 3
            if EVENTS[key].souvenir:
                assert updated["reward_outbox"][0]["item"] == EVENTS[key].souvenir
                assert len(updated["reward_outbox"]) == 1
            with pytest.raises(CampaignError, match="matching"):
                reopened.apply(1, 10, 100, "sideeventresolve", row["code"], "A")
            with pytest.raises(CampaignError, match="already used"):
                reopened.apply(1, 10, 100, "sideeventoffer", host)
            assert reopened.load(1, 10) == updated


def test_multiplayer_opt_in_and_duplicate_resolution_atomic(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", High())
    create(store, 100, 200, 300)
    _, state = store.apply(1, 10, 100, "sideeventoffer", "squad")
    row = current_event(state)
    assert row["event"] == "wandering_world_boss"
    assert row["participants"] == ["100", "200", "300"]
    create(store, 400)
    with pytest.raises(CampaignError, match="matching"):
        store.apply(1, 10, 400, "sideeventresolve", row["code"], "A")
    with pytest.raises(CampaignError, match="matching"):
        store.apply(1, 10, 200, "sideeventresolve", "stale", "A")

    def attempt():
        try:
            store.apply(1, 10, 200, "sideeventresolve", row["code"], "A")
            return True
        except CampaignError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: attempt(), range(2))) == [False, True]
    new = CampaignStore(store.path, High())
    new.apply(1, 10, 100, "sideeventdecline", row["code"])
    result, state = new.apply(1, 10, 300, "sideeventresolve", row["code"], "B")
    assert "closed" in result
    assert state["players"]["100"]["credits"] == state["players"]["400"]["credits"] == 10
    assert state["players"]["200"]["credits"] == 13
    assert state["players"]["300"]["inventory"]["repair_patch"] == 1
    assert {item["member_id"] for item in state["reward_outbox"]} == {"200", "300"}
    assert public_action(state, 300, "sideeventresolve", result, ()) == result


def test_side_encounters_do_not_interrupt_combat_and_never_penalize_failed_check(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", Low())
    create(store, 100)
    _, state = store.apply(1, 10, 100, "sideeventoffer", "curse")
    code = current_event(state)["code"]
    before = state["players"]["100"].copy()
    result, state = store.apply(1, 10, 100, "sideeventresolve", code, "A")
    assert "setback" in result and state["players"]["100"] == before
    assert not state["reward_outbox"]
    store.apply(1, 10, 100, "fight")
    before = store.load(1, 10)
    with pytest.raises(CampaignError, match="Finish combat"):
        store.apply(1, 10, 100, "sideeventoffer", "grimm")
    assert store.load(1, 10) == before


def test_bonded_perks_share_party_limits_and_respect_opt_out(tmp_path):
    bonds = CharacterBonds(tmp_path / "character_bonds.sqlite3")
    for persona in ("grimm", "bloom", "curse"):
        bonds.join(1, 100, persona)
        # Build an old compatible trusted profile directly; the public progression system separately tests rate limits.
        with sqlite3.connect(bonds.path) as con:
            con.execute("UPDATE character_bonds SET affinity=35 WHERE persona=?", (persona,))
    store = CampaignStore(tmp_path / "campaign.sqlite3", Low(), bond_store=bonds)
    create(store, 100, 200)
    before = store.load(1, 10)
    with pytest.raises(CampaignError, match="35 affinity"):
        store.apply(1, 10, 200, "favor", "grimm", "bonded")
    assert store.load(1, 10) == before
    result, state = store.apply(1, 10, 100, "favor", "grimm", "bonded")
    assert "up to 3 damage" in result and state["players"]["100"]["grimm_guard_bonus"] == 3
    with pytest.raises(CampaignError, match="already been used"):
        store.apply(1, 10, 200, "favor", "grimm")
    result, state = store.apply(1, 10, 100, "buy", "medkit", "bonded")
    assert "5 credits" in result and state["players"]["100"]["inventory"]["medkit"] == 3
    assert state["companion_favors"]["0"]["bloom"] == "100"
    with pytest.raises(CampaignError, match="already been used"):
        store.apply(1, 10, 200, "favor", "bloom")
    store.apply(1, 10, 100, "act", "combat", "check")
    bonds.leave(1, 100, "curse")
    with pytest.raises(CampaignError, match="35 affinity"):
        store.apply(1, 10, 100, "favor", "curse", "bonded")
    # Existing unclaimed ordinary favor survives opt-out; earned items are retained.
    result, state = store.apply(1, 10, 100, "favor", "curse")
    assert "Five credits" in result and state["players"]["100"]["inventory"]["medkit"] == 3


def test_bonded_curse_discount_and_bloom_heal(tmp_path):
    bonds = NS(get=lambda *args: NS(affinity=35))
    store = CampaignStore(tmp_path / "campaign.sqlite3", Low(), bond_store=bonds)
    create(store, 100)
    for _ in range(3):
        store.apply(1, 10, 100, "act", "combat", "check")
    result, state = store.apply(1, 10, 100, "favor", "bloom", "bonded")
    assert "restored 5 HP" in result
    result, state = store.apply(1, 10, 100, "favor", "curse", "bonded")
    assert "Four credits" in result and state["players"]["100"]["credits"] == 6


@pytest.mark.asyncio
async def test_live_command_callbacks_offline_and_contextual_hints(tmp_path, monkeypatch):
    monkeypatch.setenv("CURSE_GPT_ENABLED", "false")
    monkeypatch.setattr(mod, "OPENAI_KEY_CYCLE", object())
    completion = AsyncMock(side_effect=AssertionError("No paid request"))
    monkeypatch.setattr(mod, "chat_completion", completion)
    store = CampaignStore(tmp_path / "campaign.sqlite3", High(), bond_store=NS(get=lambda *args: NS(affinity=35)))
    ctx = NS(author=NS(id=100), guild=NS(id=1), channel=NS(id=10), send=AsyncMock())
    cog = mod.CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True)
    await cog.cyber_create.callback(cog, ctx, "solo")
    assert "?cyberevent" in next_actions(store.load(1, 10), 100)
    await cog.cyber_event.callback(cog, ctx, "catalog")
    assert "Wandering World Boss" in ctx.send.call_args.args[0]
    await cog.cyber_event.callback(cog, ctx, "start", value="bloom")
    row = current_event(store.load(1, 10))
    assert row["code"] in event_status(store.load(1, 10), 100)
    await cog.cyber_event.callback(cog, ctx, "choose", value=f"{row['code']} A")
    assert current_event(store.load(1, 10))["result"] == "closed"
    await cog.cyber_buy.callback(cog, ctx, "repair_patch", "bonded")
    assert store.load(1, 10)["players"]["100"]["credits"] == 8
    completion.assert_not_called()


@pytest.mark.asyncio
async def test_campaign_help_and_full_catalog_include_side_encounters(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", High())
    ctx = NS(author=NS(id=100), guild=NS(id=1), channel=NS(id=10), send=AsyncMock())
    cog = mod.CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True)
    await cog.cyber_help.callback(cog, ctx)
    pages = [call.args[0] for call in ctx.send.await_args_list]
    assert all(len(page) <= 1900 for page in pages)
    text = "\n".join(pages)
    assert "?cyberevent" in text and "local character dialogue; optional AI" in text
    assert "CHEAT MODE" not in text
    ctx.send.reset_mock()
    await cog.cyber_catalog.callback(cog, ctx, None)
    pages = [call.args[0] for call in ctx.send.await_args_list]
    assert all(len(page) <= 1900 for page in pages)
    text = "\n".join(pages)
    assert "30 main-chapter" in text and "Optional side-encounter souvenirs" in text
    assert all(event.souvenir in text for event in EVENTS.values() if event.souvenir)
