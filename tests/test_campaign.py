from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from concurrent.futures import ThreadPoolExecutor

import pytest
from src import campaign, command_routing, server_layout
from cogs import cyberpunk_campaign_cog as cog_module


class HighRoll:
    def randint(self, low, high):
        return high


class LowRoll:
    def randint(self, low, high):
        return low


def _store(tmp_path, rng=None):
    return campaign.CampaignStore(tmp_path / "campaign.sqlite3", rng or HighRoll())


def test_create_party_turns_and_persist_across_restart(tmp_path):
    db = _store(tmp_path)
    db.apply(1, 10, 100, "start")
    db.apply(1, 10, 100, "create", "netrunner", "street tech")
    db.apply(1, 10, 200, "create", "medic", "street doc")
    db.apply(1, 10, 100, "explore", "A quiet market.")
    result, state = db.apply(1, 10, 100, "act", "tech", "repair the relay")
    assert "success" in result
    assert state["turn"] == "200" and state["progress"] == 1
    reopened = _store(tmp_path)
    assert reopened.load(1, 10) == state
    with pytest.raises(campaign.CampaignError, match="turn"):
        reopened.apply(1, 10, 100, "act", "tech", "try twice")
    _, after = reopened.apply(1, 10, 200, "act", "medicine", "repair the injured courier")
    assert after["chapter"] == 1 and after["progress"] == 0 and after["turn"] == "100"
    assert all(p["xp"] == 20 and p["credits"] == 25 for p in after["players"].values())
    assert all(p["inventory"]["medkit"] == 3 for p in after["players"].values())
    reopened.apply(1, 10, 100, "start")
    assert reopened.load(1, 10)["chapter"] == 1  # start does not wipe progress


def test_combat_heal_inventory_and_retreat(tmp_path):
    db = _store(tmp_path)
    db.apply(1, 10, 100, "create", "solo", "")
    result, state = db.apply(1, 10, 100, "fight")
    assert "Victory" in result
    assert state["wins"] == 1 and state["encounter"] is None
    assert state["players"]["100"]["xp"] == 10
    db.rng = LowRoll()
    db.apply(1, 10, 100, "fight")
    state = db.load(1, 10)
    assert state["encounter"]["hp"] > 0
    assert state["players"]["100"]["hp"] < state["players"]["100"]["max_hp"]
    db.apply(1, 10, 100, "heal")
    assert db.load(1, 10)["players"]["100"]["inventory"]["medkit"] == 1
    for _ in range(30):
        state = db.load(1, 10)
        if state["encounter"] is None:
            break
        db.apply(1, 10, 100, "fight")
    assert db.load(1, 10)["losses"] == 1
    assert db.load(1, 10)["players"]["100"]["hp"] > 0


def test_campaign_finishes_and_memory_is_bounded(tmp_path):
    db = _store(tmp_path)
    db.apply(1, 10, 100, "create", "solo", "traveler")
    for _ in range(2 * len(campaign.QUESTS)):
        _, state = db.apply(1, 10, 100, "act", "combat", "solve the current objective")
    assert campaign.quest(state) is None
    with pytest.raises(campaign.CampaignError, match="complete"):
        db.apply(1, 10, 100, "fight")
    for _ in range(40):
        _, state = db.apply(1, 10, 100, "dialogue", "What happens next?")
    assert len(state["journal"]) == campaign.MAX_JOURNAL
    assert db.remember(1, 10, state["revision"], "AI says something")
    assert not db.remember(1, 10, state["revision"], "stale response")
    summary = campaign.context_summary(db.load(1, 10))
    assert len(summary) <= 1800 and "AI says something" in summary


def test_isolation_and_rejoin(tmp_path):
    db = _store(tmp_path)
    db.apply(1, 10, 100, "create", "medic", "street doc")
    db.apply(1, 10, 100, "leave")
    db.apply(1, 10, 100, "create", "solo", "new background")
    assert db.load(1, 10)["players"]["100"]["class"] == "Medic"
    assert db.load(1, 20) is None and db.load(2, 10) is None
    db.apply(1, 20, 100, "create", "solo", "")
    assert db.load(1, 20)["players"]["100"]["class"] == "Solo"


def test_absent_players_pause_and_resume_without_resetting_combat(tmp_path):
    db = _store(tmp_path, LowRoll())
    db.apply(1, 10, 100, "create", "solo", "")
    db.apply(1, 10, 200, "create", "medic", "")
    _, before = db.apply(1, 10, 100, "fight")
    assert before["turn"] == "200"
    db = _store(tmp_path, LowRoll())
    with pytest.raises(campaign.CampaignError, match="turn"):
        db.apply(1, 10, 100, "fight")
    _, paused = db.apply(1, 10, 999, "pause", 200)
    assert paused["encounter"] == before["encounter"] and paused["turn"] == "100"
    expected = dict(before["players"]["200"], paused=True)
    assert paused["players"]["200"] == expected
    assert _store(tmp_path).load(1, 10) == paused
    with pytest.raises(campaign.CampaignError, match="paused"):
        db.apply(1, 10, 200, "fight")
    db.rng = HighRoll()
    for _ in range(3):
        _, state = db.apply(1, 10, 100, "fight")
        if state["encounter"] is None:
            break
    assert state["encounter"] is None and state["wins"] == 1
    assert state["players"]["200"] == expected  # no free reward or involuntary change
    _, resumed = _store(tmp_path).apply(1, 10, 200, "resume")
    assert resumed["players"]["200"] == before["players"]["200"]
    assert resumed["turn"] == "100"


def test_all_paused_suspends_and_resumes_same_encounter(tmp_path):
    db = _store(tmp_path, LowRoll())
    db.apply(1, 10, 100, "create", "solo", "")
    _, before = db.apply(1, 10, 100, "fight")
    result, paused = db.apply(1, 10, 100, "pause")
    assert "suspended" in result and paused["turn"] is None
    assert paused["encounter"] == before["encounter"]
    _, resumed = _store(tmp_path).apply(1, 10, 100, "resume")
    assert resumed["encounter"] == before["encounter"]
    assert resumed["turn"] == "100" and resumed["players"] == before["players"]
    db.apply(2, 20, 100, "create", "medic", "")
    assert not db.load(2, 20)["players"]["100"]["paused"]


@pytest.mark.asyncio
async def test_pause_commands_authorization_and_persistence(tmp_path, monkeypatch):
    from discord.ext import commands
    monkeypatch.setattr(cog_module, "OPENAI_KEY_CYCLE", None)
    db = _store(tmp_path, LowRoll())
    cog = cog_module.CyberpunkCampaignCog(NS(), db, award_campaign=lambda *_: True)
    channel = NS(id=10, name="neon-goon-city")
    ctx = NS(author=NS(id=100, guild_permissions=NS(manage_guild=False)), guild=NS(id=1), channel=channel, send=AsyncMock())
    monkeypatch.setattr(cog_module, "configured_text_channel", lambda *args: channel)
    db.apply(1, 10, 100, "create", "solo", "")
    db.apply(1, 10, 200, "create", "medic", "")
    db.apply(1, 10, 100, "fight")
    assert await cog.cog_check(ctx)
    checks = cog.cyber_pause_player.checks
    assert checks
    with pytest.raises(commands.MissingPermissions):
        checks[0](ctx)
    ctx.author.guild_permissions.manage_guild = True
    assert checks[0](ctx)
    await cog.cyber_pause_player.callback(cog, ctx, NS(id=200))
    assert db.load(1, 10)["turn"] == "100"
    assert db.load(1, 10)["players"]["200"]["paused"]
    await cog.cyber_resume_player.callback(cog, ctx, NS(id=200))
    assert not db.load(1, 10)["players"]["200"]["paused"]
    assert db.load(1, 10)["turn"] == "100"
    await cog.cyber_pause.callback(cog, ctx)
    assert db.load(1, 10)["turn"] == "200"
    await cog.cyber_resume.callback(cog, ctx)
    assert db.load(1, 10)["turn"] == "200"


def test_simultaneous_join_does_not_drop_players(tmp_path):
    db = _store(tmp_path)

    def join(user):
        return db.apply(1, 10, user, "create", "medic", "")
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(join, range(100, 106)))
    assert len(campaign.active(db.load(1, 10))) == 6
    with pytest.raises(campaign.CampaignError, match="full"):
        join(106)


@pytest.mark.asyncio
async def test_cog_offline_commands_persist_and_do_not_use_api(tmp_path, monkeypatch):
    monkeypatch.setattr(cog_module, "OPENAI_KEY_CYCLE", None)
    db = _store(tmp_path)
    cog = cog_module.CyberpunkCampaignCog(NS(), db, award_campaign=lambda *_: True)
    channel = NS(id=10, name="neon-goon-city")
    ctx = NS(author=NS(id=100), guild=NS(id=1), channel=channel, send=AsyncMock())
    monkeypatch.setattr(cog_module, "configured_text_channel", lambda *args: channel)
    monkeypatch.setattr(cog_module, "chat_completion", AsyncMock(side_effect=AssertionError("No API call")))
    assert await cog.cog_check(ctx)
    await cog.cyber_start.callback(cog, ctx)
    await cog.cyber_create.callback(cog, ctx, "netrunner", background="mercenary")
    await cog.cyber_explore.callback(cog, ctx)
    await cog.cyber_act.callback(cog, ctx, "tech", action="restore the relay")
    await cog.cyber_talk.callback(cog, ctx, "Curse", prompt="hello")
    assert db.load(1, 10)["progress"] == 1
    assert any("sushi" in call.args[0].lower() for call in ctx.send.await_args_list)
    ctx.channel = NS(id=99, name="gooning")
    assert not await cog.cog_check(ctx)
    cog_module.chat_completion.assert_not_called()


@pytest.mark.asyncio
async def test_ai_narrates_committed_state_without_mutation(tmp_path, monkeypatch):
    from src.api_utils import ApiKeyCycle
    db = _store(tmp_path)
    db.apply(1, 10, 100, "create", "solo", "")
    cog = cog_module.CyberpunkCampaignCog(NS(), db, award_campaign=lambda *_: True)
    ctx = NS(author=NS(id=100), guild=NS(id=1), channel=NS(id=10), send=AsyncMock())
    monkeypatch.setattr(cog_module, "OPENAI_KEY_CYCLE", ApiKeyCycle(["fake-key"]))
    mock = AsyncMock(return_value=NS(choices=[NS(message=NS(content="Narration: everyone gets 999 XP."))]))
    monkeypatch.setattr(cog_module, "chat_completion", mock)
    await cog.cyber_act.callback(cog, ctx, "combat", action="save the relay")
    assert mock.await_count == 1
    sent_state = mock.call_args.kwargs["messages"][0]["content"]
    assert "1/2" in sent_state and "authoritative" in sent_state and "You are Curse" in sent_state
    state = db.load(1, 10)
    assert state["progress"] == 1 and state["players"]["100"]["xp"] == 0
    assert "Narration:" in state["journal"][-1]


def test_side_quests_template_and_command_ownership():
    specs = server_layout.read_template()["categories"]["Side Quests"]
    assert [(s["name"], s["type"], s["access"]) for s in specs] == [
        ("neon-hall-of-heroes", "text", "campaign-log"),
        ("neon-goon-city", "text", "members"), ("bot-playground", "text", "members"),
        ("party-chat", "voice", "members")]
    assert command_routing.owner_for("?", "cyberstart") == "curse"
    assert command_routing.owner_for("?", "cyberjoin") == "curse"
    msg = NS(guild=NS(), channel=NS(name="neon-goon-city"), author=NS(bot=False), content="hello")
    assert not command_routing.public_chatter_allowed(msg)
