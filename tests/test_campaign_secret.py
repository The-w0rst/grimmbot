"""Fictional private action rules and consent throughout save and DM paths."""
import sqlite3
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
import pytest

from cogs.cyberpunk_campaign_cog import CyberpunkCampaignCog
from src.campaign import CampaignError, CampaignStore, context_summary
from src.campaign_action_hints import next_actions
from src.campaign_consumables import CONSUMABLES


class Low:
    def randint(self, low, high):
        return low


class High:
    def randint(self, low, high):
        return high


def make(tmp_path, users=(3, 4), rng=None):
    db = CampaignStore(tmp_path / "campaign.sqlite3", rng or Low())
    db.apply(1, 2, 3, "start")
    for user in users:
        db.apply(1, 2, user, "create", "ghost")
    return db


def test_health_and_novelty_consume_once_and_no_secret_public_purchase(tmp_path):
    db = make(tmp_path, (3,))
    db.apply(1, 2, 3, "buy", "repair_patch")
    db.apply(1, 2, 3, "buy", "rubber_duck")
    db.apply(1, 2, 3, "buy", "neon_confetti")
    with pytest.raises(CampaignError, match="private interactions"):
        db.apply(1, 2, 3, "buy", "flame_patch")
    before = db.load(1, 2)
    with pytest.raises(CampaignError, match="full health"):
        db.apply(1, 2, 3, "heal", "repair_patch")
    assert db.load(1, 2) == before
    _, state = db.apply(1, 2, 3, "act", "combat", "scout")
    assert "?cyberheal repair_patch" in next_actions(state, 3)
    _, state = db.apply(1, 2, 3, "heal", "repair_patch")
    assert state["players"]["3"]["hp"] == 12
    assert state["players"]["3"]["inventory"]["repair_patch"] == 0
    assert "?cyberheal repair_patch" not in next_actions(state, 3)
    before = db.load(1, 2)["players"]["3"]
    for item in ("rubber_duck", "neon_confetti"):
        _, state = db.apply(1, 2, 3, "novelty", item)
        assert state["players"]["3"]["inventory"][item] == 0
    after = db.load(1, 2)["players"]["3"]
    assert (after["hp"], after["xp"], after["credits"]) == (before["hp"], before["xp"], before["credits"])
    assert CONSUMABLES["trauma_kit"].heal == 10


def test_pvp_requires_both_opt_in_one_use_and_one_target_per_chapter(tmp_path):
    db = make(tmp_path, (3, 4, 5))
    baseline_journal = db.load(1, 2)["journal"]
    db.apply(1, 2, 3, "secretbuy", "glitch_chip")
    db.apply(1, 2, 5, "secretbuy", "flame_patch")
    db.apply(1, 2, 3, "secretpvp", "on")
    with pytest.raises(CampaignError, match="Both party"):
        db.apply(1, 2, 3, "secretsabotage", "glitch_chip", "4")
    assert db.load(1, 2)["players"]["3"]["inventory"]["glitch_chip"] == 1
    db.apply(1, 2, 4, "secretpvp", "on")
    db.apply(1, 2, 5, "secretpvp", "on")
    db.apply(1, 2, 3, "secretsabotage", "glitch_chip", "4")
    assert db.load(1, 2)["journal"] == baseline_journal
    with pytest.raises(CampaignError, match="already been targeted"):
        db.apply(1, 2, 5, "secretsabotage", "flame_patch", "4")
    db.apply(1, 2, 3, "act", "combat", "scout")
    result, state = db.apply(1, 2, 4, "act", "stealth", "scan")
    assert "Something went wrong" in result and "-2 accuracy" in result
    assert "glitch_chip" not in result and "3" not in result.split("Something went wrong:")[1].split(".")[0]
    assert not state["private_sabotage"]["pending"]
    assert "secret" not in context_summary(state).casefold()
    assert "glitch_chip" not in context_summary(state)
    with pytest.raises(CampaignError):
        db.apply(1, 2, 3, "secretsabotage", "glitch_chip", "5")


def test_flare_is_nonlethal_and_optout_cancels_pending_effect(tmp_path):
    db = make(tmp_path, (3, 4))
    db.apply(1, 2, 3, "secretbuy", "flame_patch")
    db.apply(1, 2, 3, "secretpvp", "on")
    db.apply(1, 2, 4, "secretpvp", "on")
    db.apply(1, 2, 3, "secretsabotage", "flame_patch", "4")
    db.apply(1, 2, 4, "secretpvp", "off")
    db.apply(1, 2, 3, "act", "combat", "scout")
    result, state = db.apply(1, 2, 4, "act", "combat", "scout")
    assert "Something went wrong" not in result
    assert not state["private_sabotage"]["pending"]
    state["private_sabotage"]["pending"]["4"] = {"chapter": 0, "item": "flame_patch", "source": "3"}
    state["private_sabotage"]["consent"]["4"] = True
    state["players"]["4"]["hp"] = 1
    with sqlite3.connect(db.path) as conn:
        db._save(conn, 1, 2, state)
    db.apply(1, 2, 3, "act", "combat", "scout")
    result, state = db.apply(1, 2, 4, "act", "combat", "scout")
    assert "0 HP lost" in result and state["players"]["4"]["hp"] == 1


def test_npc_check_consumes_turn_and_applies_one_bounded_weakness(tmp_path):
    db = make(tmp_path, (3, 4), High())
    db.apply(1, 2, 3, "secretbuy", "glitch_chip")
    db.apply(1, 2, 4, "secretbuy", "glitch_chip")
    with pytest.raises(CampaignError, match="turn"):
        db.apply(1, 2, 4, "secretsabotage", "glitch_chip", "npc")
    result, state = db.apply(1, 2, 3, "secretsabotage", "glitch_chip", "npc")
    assert "success" in result and state["turn"] == "4"
    assert state["private_sabotage"]["npc"]["item"] == "glitch_chip"
    db.rng = Low()
    result, state = db.apply(1, 2, 4, "fight")
    assert state["encounter"]["dc"] == 10
    assert "defenses flickered" in result
    assert not state["private_sabotage"]["npc"].get("item")
    assert "glitch_chip" not in context_summary(state)


def test_brick_group_consent_single_exchange_and_solo_detour(tmp_path):
    db = make(tmp_path, (3, 4))
    db.apply(1, 2, 3, "secretbuy", "glitch_brick")
    with pytest.raises(CampaignError, match="Every party"):
        db.apply(1, 2, 3, "secretsabotage", "glitch_brick", "party")
    for user in (3, 4):
        db.apply(1, 2, user, "secretpvp", "on")
    _, queued = db.apply(1, 2, 3, "secretsabotage", "glitch_brick", "party")
    result, stalled = db.apply(1, 2, 3, "fight")
    assert "No damage dealt" in result
    assert stalled["players"] == queued["players"] and stalled["turn"] == "4"
    assert not stalled["private_sabotage"]["brick"]["pending"]
    result, state = db.apply(1, 2, 4, "fight")
    assert state["encounter"] and "everyone stalled" not in result
    # Solo can voluntarily spend a disruption without group consent.
    solo_path = tmp_path / "solo"
    solo = make(solo_path, (3,))
    solo.apply(1, 2, 3, "secretbuy", "glitch_brick")
    solo.apply(1, 2, 3, "secretsabotage", "glitch_brick", "party")
    result, state = solo.apply(1, 2, 3, "explore", "Scout")
    assert "harmless detour" in result and state["turn"] == "3"
    result, state = solo.apply(1, 2, 3, "explore", "Scout")
    assert "harmless detour" not in result and state["scene"] == "Scout"


@pytest.mark.asyncio
async def test_secret_dm_target_resolution_consent_notice_and_public_silence(tmp_path, monkeypatch):
    from src import server_layout
    monkeypatch.setattr(server_layout, "read_state", lambda: {"1": {"channels": {"campaign": 2}}})
    db = make(tmp_path)
    guild = NS(id=1, name="Test")
    members = {uid: NS(id=uid, guild=guild, display_name=f"Player {uid}", bot=False, send=AsyncMock()) for uid in (3, 4)}
    guild.fetch_member = AsyncMock(side_effect=lambda uid: members[uid])
    channel = NS(id=2, type=discord.ChannelType.text, guild=guild,
                 permissions_for=lambda member: NS(view_channel=True), send=AsyncMock())
    bot = NS(guilds=[guild], fetch_channel=AsyncMock(return_value=channel))
    cog = CyberpunkCampaignCog(bot, store=db)
    ctx = NS(guild=None, channel=NS(type=discord.ChannelType.private),
             author=members[3], send=AsyncMock(), command=NS(name="cybersecret"))
    target_ctx = NS(guild=None, channel=ctx.channel, author=members[4], send=AsyncMock(), command=ctx.command)
    await cog.cyber_secret.callback(cog, ctx, "pvp", value="on")
    await cog.cyber_secret.callback(cog, target_ctx, "pvp", value="on")
    await cog.cyber_secret.callback(cog, ctx, "buy", value="glitch_chip")
    await cog.cyber_secret.callback(cog, ctx)
    assert "1. Player 4" in ctx.send.await_args.args[0]
    await cog.cyber_secret.callback(cog, ctx, "sabotage", value="glitch_chip 1")
    assert "queued" in ctx.send.await_args.args[0]
    notice = members[4].send.await_args.args[0]
    assert "Player 3" not in notice and "opt" in notice
    before = db.load(1, 2)
    ctx.guild = guild
    ctx.channel = channel
    ctx.send.reset_mock()
    await cog.cyber_secret.callback(cog, ctx, "buy", value="glitch_chip")
    ctx.send.assert_not_awaited()
    channel.send.assert_not_awaited()
    assert db.load(1, 2) == before


@pytest.mark.asyncio
async def test_private_sabotage_owned_items_not_in_public_inventory(tmp_path):
    db = make(tmp_path, (3,))
    db.apply(1, 2, 3, "secretbuy", "glitch_chip")
    cog = CyberpunkCampaignCog(NS(), db, award_campaign=lambda *_: True)
    ctx = NS(guild=NS(id=1), channel=NS(id=2), author=NS(id=3), send=AsyncMock())
    await cog.cyber_inventory.callback(cog, ctx)
    assert "glitch_chip" not in ctx.send.await_args.args[0]
    assert db.load(1, 2)["players"]["3"]["inventory"]["glitch_chip"] == 1
