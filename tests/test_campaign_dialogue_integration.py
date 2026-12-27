from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs import cyberpunk_campaign_cog as mod
from src.api_utils import ApiKeyCycle
from src.campaign import CampaignStore


class High:
    def randint(self, low, high):
        return high


@pytest.mark.asyncio
async def test_actual_dialogue_commands_offline_and_api_failure(tmp_path, monkeypatch):
    store = CampaignStore(tmp_path / "campaign.sqlite3", High())
    cog = mod.CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True)
    ctx = NS(author=NS(id=100), guild=NS(id=1), channel=NS(id=10), send=AsyncMock())
    monkeypatch.setenv("CURSE_GPT_ENABLED", "false")
    monkeypatch.setattr(mod, "OPENAI_KEY_CYCLE", ApiKeyCycle(["fake-key"]))
    api = AsyncMock(side_effect=RuntimeError("test connection failure"))
    monkeypatch.setattr(mod, "chat_completion", api)
    await cog.cyber_create.callback(cog, ctx, "solo", background="runner")
    await cog.cyber_talk.callback(cog, ctx, "Bloom", prompt="help me heal RAW_QA_PRIVATE")
    assert any("Bloom:" in call.args[0] for call in ctx.send.await_args_list)
    assert all("RAW_QA_PRIVATE" not in call.args[0] for call in ctx.send.await_args_list)
    assert "RAW_QA_PRIVATE" not in str(store.load(1, 10)["journal"])
    await cog.cyber_talk.callback(cog, ctx, "Curse", prompt="hello")
    assert "sushi" in ctx.send.await_args.args[0].casefold()
    await cog.cyber_talk.callback(cog, ctx, "Grimm", prompt="what's the plan?")
    assert "Grimm:" in ctx.send.await_args.args[0]
    assert api.await_count == 0
    monkeypatch.setenv("CURSE_GPT_ENABLED", "true")
    await cog.cyber_talk.callback(cog, ctx, "Bloom", prompt="help")
    assert api.await_count == 1
    assert "Bloom:" in ctx.send.await_args.args[0]
    await cog.cyber_act.callback(cog, ctx, "combat", action="secure the relay")
    assert store.load(1, 10)["progress"] == 1
    assert api.await_count == 2
    assert any("offline storytelling" in call.args[0] for call in ctx.send.await_args_list)


@pytest.mark.asyncio
async def test_offline_action_reactions_follow_real_committed_state(tmp_path, monkeypatch):
    store = CampaignStore(tmp_path / "campaign.sqlite3", High())
    cog = mod.CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True)
    ctx = NS(author=NS(id=100), guild=NS(id=1), channel=NS(id=10), send=AsyncMock())
    monkeypatch.setenv("CURSE_GPT_ENABLED", "false")
    await cog.cyber_create.callback(cog, ctx, "solo", background="runner")
    await cog.cyber_choose.callback(cog, ctx, "community")
    assert "Current objective:" in ctx.send.await_args.args[0]
    assert "Bloom:" in ctx.send.await_args.args[0] or "Grimm:" in ctx.send.await_args.args[0]
    await cog.cyber_act.callback(cog, ctx, "medicine", action="repair the clinic relay")
    assert store.load(1, 10)["progress"] == 1
    assert "Curse" in ctx.send.await_args.args[0]
