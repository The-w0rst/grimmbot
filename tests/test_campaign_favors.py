from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs import cyberpunk_campaign_cog as mod
from src.campaign import CampaignError, CampaignStore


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


def create(store, user=100):
    store.apply(1, 10, user, "create", "solo", "")


def test_healing_favors_are_paid_or_free_once_per_party_and_persist(tmp_path):
    path = tmp_path / "campaign.sqlite3"
    store = CampaignStore(path, Low())
    create(store)
    create(store, 200)
    with pytest.raises(CampaignError, match="full HP"):
        store.apply(1, 10, 100, "favor", "curse")
    before = store.load(1, 10)
    assert before["players"]["100"]["credits"] == 10 and not before["companion_favors"]
    store.apply(1, 10, 100, "act", "combat", "attempt relay")
    store.apply(1, 10, 200, "act", "combat", "attempt relay")
    result, state = store.apply(1, 10, 100, "favor", "curse")
    assert "Five credits" in result and "restored 2 HP" in result
    assert state["players"]["100"]["credits"] == 5 and state["players"]["100"]["hp"] == 16
    reopened = CampaignStore(path, Low())
    with pytest.raises(CampaignError, match="already been used"):
        reopened.apply(1, 10, 200, "favor", "curse")
    result, state = reopened.apply(1, 10, 200, "favor", "bloom")
    assert "no charge" in result and state["players"]["200"]["hp"] == 16
    assert state["players"]["200"]["credits"] == 10
    assert state["companion_favors"] == {"0": {"curse": "100", "bloom": "200"}}
    assert state["turn"] == "100" and state["progress"] == 0 and not state["reward_outbox"]
    with pytest.raises(CampaignError, match="already been used"):
        reopened.apply(1, 10, 100, "favor", "bloom")
    reopened.rng = High()
    reopened.apply(1, 10, 100, "act", "combat", "restore")
    reopened.apply(1, 10, 200, "act", "combat", "restore")
    assert reopened.load(1, 10)["chapter"] == 1
    reopened.rng = Low()
    reopened.apply(1, 10, 100, "act", "combat", "obstacle")
    reopened.apply(1, 10, 100, "favor", "bloom")
    assert reopened.load(1, 10)["companion_favors"]["1"] == {"bloom": "100"}


def test_favor_rejects_insufficient_credits_combat_pause_without_side_effects(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", Low())
    create(store)
    store.apply(1, 10, 100, "buy", "medkit")
    store.apply(1, 10, 100, "act", "combat", "try relay")
    before = store.load(1, 10)
    with pytest.raises(CampaignError, match="5 campaign credits"):
        store.apply(1, 10, 100, "favor", "curse")
    assert store.load(1, 10) == before
    store.apply(1, 10, 100, "pause")
    with pytest.raises(CampaignError, match="paused"):
        store.apply(1, 10, 100, "favor", "bloom")
    store.apply(1, 10, 100, "resume")
    store.apply(1, 10, 100, "fight")
    before = store.load(1, 10)
    with pytest.raises(CampaignError, match="outside combat"):
        store.apply(1, 10, 100, "favor", "grimm")
    assert store.load(1, 10) == before


def test_grimm_ward_persists_softens_one_hit_and_expires_between_chapters(tmp_path):
    path = tmp_path / "campaign.sqlite3"
    store = CampaignStore(path, Rolls(1, 1, 1, 3, 1, 3))
    create(store)
    result, state = store.apply(1, 10, 100, "favor", "grimm")
    assert "ward" in result and state["players"]["100"]["grimm_guard_chapter"] == 0
    assert state["turn"] == "100" and state["progress"] == 0
    store.apply(1, 10, 100, "fight")  # one damage cannot be reduced; ward remains.
    reopened = CampaignStore(path, Rolls(1, 3, 1, 3))
    assert reopened.load(1, 10)["players"]["100"]["grimm_guard_chapter"] == 0
    result, state = reopened.apply(1, 10, 100, "fight")
    assert "ward absorbs 2 damage" in result
    assert state["players"]["100"]["hp"] == 14 and state["players"]["100"]["grimm_guard_chapter"] is None
    result, state = reopened.apply(1, 10, 100, "fight")
    assert "strikes back for 3" in result and "ward absorbs" not in result
    assert state["players"]["100"]["hp"] == 11

    new = CampaignStore(tmp_path / "other.sqlite3", High())
    create(new)
    new.apply(1, 10, 100, "favor", "grimm")
    for _ in range(2):
        new.apply(1, 10, 100, "act", "combat", "finish chapter")
    new.rng = Rolls(1, 3)
    result, state = new.apply(1, 10, 100, "fight")
    assert state["chapter"] == 1 and "strikes back for 3" in result and "ward absorbs" not in result


@pytest.mark.asyncio
async def test_actual_favor_command_shows_cost_and_runs_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("CURSE_GPT_ENABLED", "false")
    monkeypatch.setattr(mod, "OPENAI_KEY_CYCLE", object())
    completion = AsyncMock(side_effect=AssertionError("No API"))
    monkeypatch.setattr(mod, "chat_completion", completion)
    store = CampaignStore(tmp_path / "campaign.sqlite3", Low())
    ctx = NS(author=NS(id=100), guild=NS(id=1), channel=NS(id=10), send=AsyncMock())
    cog = mod.CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True)
    await cog.cyber_create.callback(cog, ctx, "solo")
    await cog.cyber_favor.callback(cog, ctx)
    assert "5 campaign credits" in ctx.send.call_args.args[0]
    await cog.cyber_act.callback(cog, ctx, "combat", action="try relay")
    ctx.send.reset_mock()
    await cog.cyber_favor.callback(cog, ctx, "curse")
    assert any("Five credits" in call.args[0] for call in ctx.send.await_args_list)
    await cog.cyber_favor.callback(cog, ctx, "grimm")
    await cog.cyber_status.callback(cog, ctx)
    assert "Grimm's ward is active" in ctx.send.call_args.args[0]
    state = store.load(1, 10)
    assert state["players"]["100"]["credits"] == 5
    assert state["players"]["100"]["hp"] == 16
    assert not state["reward_outbox"] and state["progress"] == 0
    completion.assert_not_called()
