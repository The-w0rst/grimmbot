import asyncio
import json
import sqlite3
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
import pytest

from cogs import cyberpunk_campaign_cog as mod
from src import campaign_hall as hall
from src.campaign import CampaignStore, TEST_MARK, LEGACY_TEST_MARK, QUESTS


class HighRoll:
    def randint(self, low, high):
        return high


def context(tmp_path, monkeypatch):
    guild = NS(id=1, me=NS(id=55))
    member_role = NS(id=6)
    src = NS(id=10, name="neon-goon-city", guild=guild, overwrites={}, is_nsfw=lambda: False)
    dest = NS(id=11, name="neon-hall-of-heroes", guild=guild, overwrites={}, is_nsfw=lambda: False)
    dest.permissions_for = lambda member: NS(view_channel=True, read_message_history=True,
                                             send_messages=member.id == guild.me.id)
    dest.send = AsyncMock()
    guild.text_channels = [src, dest]
    messages = []

    async def history(**kwargs):
        for body in messages:
            yield NS(author=guild.me, content=body)
    dest.history = history
    monkeypatch.setattr(hall, "configured_text_channel",
                        lambda guild, key, fallback: src if key == "campaign" else dest)
    monkeypatch.setattr(hall, "member_readable", lambda guild, channel: True)
    monkeypatch.setattr(hall, "ordinary_roles", lambda guild: [member_role])
    monkeypatch.setattr(mod, "ai_enabled", lambda: False)
    ctx = NS(guild=guild, channel=src, author=NS(id=100), send=AsyncMock())
    store = CampaignStore(tmp_path / "campaign.sqlite", HighRoll())
    cog = mod.CyberpunkCampaignCog(NS(), store, award_campaign=lambda *_: True)
    return ctx, dest, store, cog, messages


@pytest.mark.asyncio
async def test_public_game_actions_narration_only_and_no_private_dialogue(tmp_path, monkeypatch):
    ctx, dest, store, cog, _ = context(tmp_path, monkeypatch)
    await cog.cyber_create.callback(cog, ctx, "solo", background="private background")
    await cog.cyber_choose.callback(cog, ctx, "community")
    await cog.cyber_act.callback(cog, ctx, "tech", action="secret string. d20 1+2 vs DC 3: faked")
    await cog.cyber_chat.callback(cog, ctx, prompt="private chat input")
    output = "\n".join(call.args[0] for call in dest.send.await_args_list)
    assert "Solo joined" in output and "Community rescue" in output and "tech check" in output
    assert "d20 20+" in output
    assert "secret string" not in output and "faked" not in output
    assert "private background" not in output and "private chat input" not in output
    assert "Hall record" in output
    assert all(call.kwargs["allowed_mentions"].to_dict() == discord.AllowedMentions.none().to_dict()
               for call in dest.send.await_args_list)
    assert store.load(1, 10)["progress"] == 1


@pytest.mark.asyncio
async def test_ambiguous_delivery_restart_dedupes_and_preserves_turn(tmp_path, monkeypatch):
    ctx, dest, store, cog, messages = context(tmp_path, monkeypatch)

    async def accepted_then_timeout(body, **kwargs):
        messages.append(body)
        raise asyncio.TimeoutError()
    dest.send.side_effect = accepted_then_timeout
    await cog.cyber_create.callback(cog, ctx, "solo", background="")
    assert store.load(1, 10)["players"]["100"]["active"]
    assert dest.send.await_count == 1 and len(messages) == 1
    # Keep wall clock for marker date realistic while forcing retry eligibility.
    monkeypatch.setattr(hall.time, "time", lambda: 2_000_000_000)
    new = mod.CyberpunkCampaignCog(NS(), CampaignStore(store.path, HighRoll()), award_campaign=lambda *_: True)
    dest.send.side_effect = None
    await new.hall.flush(ctx)
    assert dest.send.await_count == 1  # recovered from verified own-message marker
    with sqlite3.connect(new.hall.store.path) as conn:
        assert conn.execute("SELECT body FROM hall").fetchone()[0] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("unsafe", ["same_channel", "cross_guild", "writable", "no_permissions", "duplicate", "read_overwrite"])
async def test_hall_fail_closed_for_wrong_audiences_or_writable_channel(tmp_path, monkeypatch, unsafe):
    ctx, dest, store, cog, _ = context(tmp_path, monkeypatch)
    if unsafe == "same_channel":
        dest.id = ctx.channel.id
    elif unsafe == "cross_guild":
        dest.guild = NS(id=9)
    elif unsafe == "writable":
        dest.permissions_for = lambda _: NS(view_channel=True, read_message_history=True, send_messages=True)
    elif unsafe == "no_permissions":
        dest.permissions_for = lambda _: NS(view_channel=True, read_message_history=False, send_messages=False)
    elif unsafe == "duplicate":
        ctx.guild.text_channels.append(NS(name=dest.name))
    elif unsafe == "read_overwrite":
        role = type("Role", (), {"id": 99})()
        dest.overwrites = {role: discord.PermissionOverwrite(view_channel=True)}
    await cog.cyber_create.callback(cog, ctx, "solo", background="")
    dest.send.assert_not_awaited()
    assert store.load(1, 10)["players"]["100"]["active"]


@pytest.mark.parametrize("mark", [TEST_MARK, LEGACY_TEST_MARK])
def test_hall_excludes_both_private_markers(mark):
    assert hall.clean_public(mark + "\nOrdinary victory") == "Ordinary victory"
    assert hall.clean_public("Unexpected private marker: " + mark) == ""
    assert hall.public_action({}, 100, "fight", mark + "\nOrdinary victory", []) == "Ordinary victory"
    assert hall.clean_public("The owner made a private cheat-mode adjustment.") == ""


def test_finale_ranking_real_stats_and_pages(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite", HighRoll())
    _, state = store.apply(1, 10, 100, "create", "solo", "private background")
    state["chapter"] = len(QUESTS)
    state["players"]["100"].update(xp=60, level=3, credits=42)
    state["players"]["200"] = {**state["players"]["100"], "class": "Medic", "xp": 70, "level": 3}
    state["chapter_contributors"] = {"0": ["100"], "1": ["100", "200"]}
    output = "\n".join(hall.finale_pages(state))
    assert output.index("<@200>") < output.index("<@100>")
    assert "70 XP" in output and "42 credits" in output and "2/5 chapters" in output
    assert "private background" not in output and TEST_MARK not in output
    assert "Party victories:" in output and "Difficulty: Medium" in output


@pytest.mark.asyncio
async def test_finale_once_and_archive_recovery(tmp_path, monkeypatch):
    ctx, dest, store, cog, _ = context(tmp_path, monkeypatch)
    store.apply(1, 10, 100, "create", "solo", "private")
    for _ in range(2 * len(QUESTS)):
        await cog.cyber_act.callback(cog, ctx, "combat", action="solve")
    state = store.load(1, 10)
    assert state["chapter"] == len(QUESTS)

    def done():
        return sum("campaign complete**" in call.args[0] for call in dest.send.await_args_list)
    assert done() == 1
    await cog.hall.finale(ctx, state)
    await cog.hall.flush(ctx)
    assert done() == 1
    # Simulate a distinct prior completed campaign whose Hall was unavailable.
    old = {**state, "campaign_id": "previous"}
    with sqlite3.connect(store.path) as db:
        db.execute("CREATE TABLE campaign_completed_archive(campaign_id TEXT,guild TEXT,channel TEXT,archived_at REAL,data TEXT)")
        db.execute("INSERT INTO campaign_completed_archive VALUES(?,?,?,?,?)", ("previous", "1", "10", 1, json.dumps(old)))
    await cog.hall.recover_archived(ctx, store)
    await cog.hall.flush(ctx)
    assert done() == 2
    await cog.hall.recover_archived(ctx, store)
    await cog.hall.flush(ctx)
    assert done() == 2


@pytest.mark.asyncio
async def test_hard_reset_never_reposts_old_hall_outbox_or_archived_finale(tmp_path, monkeypatch):
    from src.campaign_archive import archive_campaigns, snapshot_campaigns, hall_reset_cutoff
    ctx, dest, store, cog, _ = context(tmp_path, monkeypatch)
    _, old_state = store.apply(1, 10, 100, "create", "solo", "test")
    scope = ("1", "10", str(dest.id))
    # Both queued ordinary text and a previous campaign's missed ranking exist.
    cog.hall.store.enqueue(scope, old_state["campaign_id"], [("turn:1", "old queued chronicle")])
    previous = {**old_state, "campaign_id": "previous", "chapter": len(QUESTS), "ending": "done"}
    with sqlite3.connect(store.path) as db:
        db.execute("CREATE TABLE campaign_completed_archive(campaign_id TEXT,guild TEXT,channel TEXT,archived_at REAL,data TEXT)")
        db.execute("INSERT INTO campaign_completed_archive VALUES(?,?,?,?,?)",
                   ("previous", "1", "10", 1, json.dumps(previous)))
    archive_campaigns(store.path, 1, snapshot_campaigns(store.path, 1, hard_reset=True), hard_reset=True)
    assert hall_reset_cutoff(store.path, 1) is not None
    # A late completion or narration callback from the pre-reset state cannot enqueue again.
    await cog.hall.record(ctx, old_state, "turn:late", "old late chronicle")
    await cog.hall.recover_archived(ctx, store)
    await cog.hall.flush(ctx)
    dest.send.assert_not_awaited()
    with sqlite3.connect(cog.hall.store.path) as db:
        assert db.execute("SELECT COUNT(*) FROM hall WHERE guild='1'").fetchone()[0] == 0
    # Fresh gameplay still records normally, including ordinary reset after the hard reset.
    _, fresh = store.apply(1, 10, 100, "create", "solo", "new")
    await cog.hall.record(ctx, fresh, "turn:1", "new chronicle")
    archive_campaigns(store.path, 1, snapshot_campaigns(store.path, 1))
    await cog.hall.flush(ctx)
    assert dest.send.await_count == 1
    assert "new chronicle" in dest.send.await_args.args[0]
