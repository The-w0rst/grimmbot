from copy import deepcopy
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs.cyberpunk_campaign_cog import CyberpunkCampaignCog
from src.campaign import CampaignStore
from src.campaign_action_hints import next_actions, equip_actions


class Fixed:
    def randint(self, low, high):
        return low


def test_contextual_commands(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", Fixed())
    _, state = store.apply(1, 2, 3, "start", "medium", "medium")
    assert "?cybercreate solo" in next_actions(state, 3)
    _, state = store.apply(1, 2, 3, "create", "solo", "")
    before = deepcopy(state)
    assert "?cyberchoose community" in next_actions(state, 3)
    assert "?cyberact combat" in next_actions(state, 3)
    assert "?cyberheal" not in next_actions(state, 3)
    assert state == before
    _, state = store.apply(1, 2, 3, "fight", "standard")
    hints = next_actions(state, 3)
    assert all(f"?cyberfight {style}" in hints for style in ("standard", "aimed", "guarded", "burst"))
    assert "?cyberheal" in hints
    assert "?cyberrest" not in hints and "?cyberchoose" not in hints
    assert "wait" in next_actions(state, 50)
    assert not equip_actions(state, 3)
    _, state = store.apply(1, 2, 3, "pause")
    assert "?cyberresume" in next_actions(state, 3)
    assert "?cyberfight" not in next_actions(state, 3)


def test_out_of_turn_and_equipment(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", Fixed())
    store.apply(1, 2, 3, "create", "solo", "")
    _, state = store.apply(1, 2, 4, "create", "netrunner", "")
    other = 4 if state["turn"] == "3" else 3
    assert "Next turn:" in next_actions(state, other)
    assert f"<@{state['turn']}>" in next_actions(state, other)
    assert "?cyberfight" in next_actions(state, other)
    player = state["players"]["3"]
    player["inventory"].update({"arc_baton": 1, "netrunner_packet_veil": 1})
    choices = equip_actions(state, 3)
    assert "?cyberequip arc_baton" in choices
    assert "netrunner_packet_veil" not in choices


@pytest.mark.asyncio
async def test_live_command_reply_includes_compact_actions(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", Fixed())
    cog = CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True)
    ctx = NS(guild=NS(id=1), channel=NS(id=2), author=NS(id=3), send=AsyncMock())
    await cog.cyber_start.callback(cog, ctx, "medium", length="short")
    assert "?cybercreate solo" in ctx.send.await_args.args[0]
    await cog.cyber_create.callback(cog, ctx, "solo", background="")
    assert "?cyberexplore" in ctx.send.await_args.args[0]
    await cog.cyber_fight.callback(cog, ctx, "guarded")
    assert any("?cyberfight aimed" in item.args[0] for item in ctx.send.await_args_list)
    assert all(len(item.args[0]) <= 1900 for item in ctx.send.await_args_list)


@pytest.mark.asyncio
async def test_bloom_shop_greeting_and_real_purchase(tmp_path):
    from src.campaign_progression import MEDKIT_PRICE
    store = CampaignStore(tmp_path / "campaign.sqlite3", Fixed())
    cog = CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True)
    ctx = NS(guild=NS(id=1), channel=NS(id=2), author=NS(id=3), send=AsyncMock())
    await cog.cyber_create.callback(cog, ctx, "solo", background="")
    before = store.load(1, 2)
    await cog.cyber_shop.callback(cog, ctx)
    shop = "\n".join(call.args[0] for call in ctx.send.await_args_list)
    assert "Bloom's Neon Bazaar" in shop and "medkit" in shop and "?cyberbuy" in shop
    assert store.load(1, 2) == before
    await cog.cyber_buy.callback(cog, ctx, "medkit")
    after = store.load(1, 2)
    assert after["players"]["3"]["credits"] == before["players"]["3"]["credits"] - MEDKIT_PRICE
    assert "Bloom: Thanks for shopping" in ctx.send.await_args.args[0]


@pytest.mark.asyncio
async def test_campaign_help_all_pages(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3", Fixed())
    cog = CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True)
    ctx = NS(guild=NS(id=1), channel=NS(id=2), author=NS(id=3), send=AsyncMock())
    await cog.cyber_help.callback(cog, ctx)
    pages = [call.args[0] for call in ctx.send.await_args_list]
    assert pages and all(len(page) <= 1900 for page in pages)
    full = " ".join(pages)
    assert all(text in full for text in ("?cyberstart", "?cyberheal [item]", "?cyberuse", "?cybersecret"))
    assert "?cybercheat" not in full
