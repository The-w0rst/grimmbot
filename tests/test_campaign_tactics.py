"""Tactical modes are optional, transparent, saved, and tested without paid services."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs import cyberpunk_campaign_cog as mod
from src.campaign import CampaignError, CampaignStore, tactics_preview
from src.campaign_tactics import STYLES, hit_chance, pattern_for, style_for


class Rolls:
    def __init__(self, *rolls):
        self.rolls = iter(rolls)

    def randint(self, low, high):
        result = next(self.rolls)
        assert low <= result <= high
        return result


class High:
    def randint(self, low, high):
        return high


def create(store, kind="solo"):
    store.apply(1, 10, 100, "create", kind, "")


def test_standard_preserves_default_and_aimed_tradeoff_is_saved(tmp_path):
    default = CampaignStore(tmp_path / "default.sqlite3", Rolls(9, 4, 3))
    explicit = CampaignStore(tmp_path / "explicit.sqlite3", Rolls(9, 4, 3))
    for store in (default, explicit):
        create(store)
    result, state = default.apply(1, 10, 100, "fight")
    other, explicit_state = explicit.apply(1, 10, 100, "fight", "standard")
    assert result == other and "hit for 4" in result
    assert state["players"] == explicit_state["players"] and state["encounter"] == explicit_state["encounter"]
    store = CampaignStore(tmp_path / "aimed.sqlite3", Rolls(5, 4, 3))
    create(store)
    before = store.load(1, 10)
    assert "Exposed hologram" in tactics_preview(before, 100)
    assert "aimed: 80% hit" in tactics_preview(before, 100)
    assert store.load(1, 10) == before
    result, state = store.apply(1, 10, 100, "fight", "aimed")
    assert "hit for 4" in result and "Charged pulse" in result
    assert state["encounter"]["exchange"] == 1 and state["players"]["100"]["hp"] == 13
    reopened = CampaignStore(store.path, Rolls(1, 3))
    assert "Charged pulse" in tactics_preview(reopened.load(1, 10), 100)
    result, state = reopened.apply(1, 10, 100, "fight", "guarded")
    assert "strikes back for 1" in result and "Fractured ward" in result
    assert state["players"]["100"]["hp"] == 12 and state["encounter"]["exchange"] == 2


def test_burst_pattern_gear_and_role_odds(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", High())
    create(store, "netrunner")
    for _ in range(2):
        store.apply(1, 10, 100, "act", "tech", "repair")
    store.apply(1, 10, 100, "buy", "spectral_wand")
    store.apply(1, 10, 100, "equip", "spectral_wand")
    state = store.load(1, 10)
    assert state["chapter"] == 1
    preview = tactics_preview(state, 100)
    assert "Charged pulse" in preview and "standard:" in preview
    assert "burst: " in preview
    # Unable to change gear mid-encounter; combat role and actual own equipment matter.
    store.rng = Rolls(1, 1)
    store.apply(1, 10, 100, "fight", "burst")
    with pytest.raises(CampaignError, match="outside combat"):
        store.apply(1, 10, 100, "unequip", "weapon")
    before = store.load(1, 10)
    assert "Fractured ward" in tactics_preview(before, 100)
    store.rng = Rolls(20, 2, 1)
    result, state = store.apply(1, 10, 100, "fight", "burst")
    assert "hit for 6" in result and "strikes back for 2" in result
    with pytest.raises(CampaignError, match="Choose standard"):
        store.apply(1, 10, 100, "fight", "invalid")
    assert store.load(1, 10) == state


@pytest.mark.asyncio
async def test_actual_tactics_command_no_api_or_turn_spent(tmp_path, monkeypatch):
    monkeypatch.setenv("CURSE_GPT_ENABLED", "false")
    monkeypatch.setattr(mod, "OPENAI_KEY_CYCLE", object())
    completion = AsyncMock(side_effect=AssertionError("No API"))
    monkeypatch.setattr(mod, "chat_completion", completion)
    store = CampaignStore(tmp_path / "campaign.sqlite3", Rolls(5, 4, 3))
    ctx = NS(author=NS(id=100), guild=NS(id=1), channel=NS(id=10), send=AsyncMock())
    cog = mod.CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True)
    await cog.cyber_create.callback(cog, ctx, "solo")
    before = store.load(1, 10)
    await cog.cyber_tactics.callback(cog, ctx)
    assert "80% hit" in ctx.send.call_args.args[0]
    assert len(ctx.send.call_args.args[0]) < 1900 and store.load(1, 10) == before
    ctx.send.reset_mock()
    await cog.cyber_fight.callback(cog, ctx, "aimed")
    assert any("Charged pulse" in call.args[0] for call in ctx.send.await_args_list)
    completion.assert_not_called()


@pytest.mark.parametrize("chapter,dc,bonus,damage,guard", [(0, 11, 4, 0, 0), (2, 14, 5, 1, 1), (4, 17, 7, 2, 2)])
def test_exhaustive_balance_tradeoffs(chapter, dc, bonus, damage, guard):
    # Enumerate all d20, d5 and d3 combinations for directions, not random flaky assertions.
    # For a surviving foe, ranged averages show intended damage/defense trades.
    for boss in (False, True):
        for exchange in range(3):
            pattern = pattern_for(chapter, boss, exchange)
            outcomes = {}
            for name in STYLES:
                mode = style_for(name, pattern)
                hit_rate = hit_chance(dc, bonus + mode.accuracy)
                attack = sum(
                    max(1, d + damage + mode.damage + (2 if roll == 20 else 0))
                    if roll == 20 or (roll != 1 and roll + bonus + mode.accuracy >= dc) else 0
                    for roll in range(1, 21) for d in range(2, 7)
                ) / 100
                retaliation = sum(max(1, d + chapter // 2 - guard - mode.protection) for d in range(1, 4)) / 3
                assert 5 <= hit_rate <= 95 and attack > 0 and retaliation >= 1
                outcomes[name] = (hit_rate, attack, retaliation)
            assert outcomes["aimed"][0] > outcomes["standard"][0] > outcomes["burst"][0]
            assert outcomes["burst"][1] >= outcomes["standard"][1]
            assert outcomes["guarded"][2] <= outcomes["standard"][2] < outcomes["burst"][2]
            assert outcomes["guarded"][1] < outcomes["standard"][1]
