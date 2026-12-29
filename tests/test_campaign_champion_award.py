from contextlib import closing
import json

import pytest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from cogs import cyberpunk_campaign_cog as cog_mod

from src.campaign import CampaignStore, CHAMPION_OWNER_UNASSIGNED, pending_champion_members


class High:
    def randint(self, low, high):
        return high


def test_final_boss_title_is_durable_and_not_reawarded(tmp_path):
    db = CampaignStore(tmp_path / "campaign.sqlite3", High(), High())
    db.apply(1, 2, 1, "start", "medium", "short")
    db.apply(1, 2, 1, "create", "solo", "")
    for _ in range(4):
        db.apply(1, 2, 1, "act", "combat", "reach the final chapter")
    state = db.load(1, 2)
    assert state["chapter"] == 4 and state["champion_awards"] == {}
    while state["chapter"] == 4:
        _, state = db.apply(1, 2, 1, "fight")
    assert state["champion_awards"] == {"1": False}
    assert state["champion_role_id"] is None
    db = CampaignStore(db.path, High(), High())
    assert not db.acknowledge_champion(1, 2, 1, 42)
    db.apply(1, 2, 1, "championconfig", 42)
    assert not db.acknowledge_champion(1, 2, 1, 43)
    assert db.acknowledge_champion(1, 2, 1, 42)
    assert not db.acknowledge_champion(1, 2, 1, 42)
    assert db.load(1, 2)["champion_awards"] == {"1": True}
    db.apply(1, 2, 1, "championconfig", None)
    assert db.load(1, 2)["champion_role_id"] == 0


def test_skill_only_campaign_does_not_award_boss_title(tmp_path):
    db = CampaignStore(tmp_path / "campaign.sqlite3", High(), High())
    db.apply(1, 2, 1, "start", "medium", "short")
    db.apply(1, 2, 1, "create", "solo", "")
    for _ in range(5):
        _, state = db.apply(1, 2, 1, "act", "combat", "complete objective")
    assert state["chapter"] == 5 and state["champion_awards"] == {}


def test_champion_not_a_self_assignable_reaction_role():
    from cogs.reaction_roles_cog import PROTECTED_NAMES
    assert "neon champion" in PROTECTED_NAMES


@pytest.mark.asyncio
async def test_setup_role_is_delivered_once_to_final_boss_contributor(tmp_path, monkeypatch):
    db = CampaignStore(tmp_path / "campaign.sqlite3", High(), High())
    db.apply(1, 2, 1, "start", "medium", "short")
    db.apply(1, 2, 1, "create", "solo", "")
    for _ in range(4):
        db.apply(1, 2, 1, "act", "combat", "reach final chapter")
    state = db.load(1, 2)
    while state["chapter"] == 4:
        _, state = db.apply(1, 2, 1, "fight")
    cog = cog_mod.CyberpunkCampaignCog(None, store=db)
    ctx = NS(guild=NS(id=1), channel=NS(id=2), author=NS(id=1), send=AsyncMock())
    monkeypatch.setattr(cog, "_setup_champion_role", lambda guild: 42 if guild == 1 else None)
    grant = AsyncMock(return_value="success")
    monkeypatch.setattr(cog_mod, "grant_champion_role", grant)
    await cog._flush_champions(ctx, state)
    grant.assert_awaited_once_with(ctx.guild, 1, 42)
    assert db.load(1, 2)["champion_awards"] == {"1": True}
    await cog._flush_champions(ctx, state)
    grant.assert_awaited_once()


def complete_owner_legacy(db):
    db.apply(1, 2, 1, "start", "medium", "short")
    db.apply(1, 2, 1, "create", "solo", "")
    for _ in range(4):
        db.apply(1, 2, 1, "act", "combat", "reach the final chapter")
    state = db.load(1, 2)
    while state["chapter"] == 4:
        _, state = db.apply(1, 2, 1, "fight")
    db.apply(1, 2, 1, "championconfig", 42)
    state = db.load(1, 2)
    del state["champion_unassigned"]
    with closing(db._connect()) as conn, conn:
        db._save(conn, 1, 2, state)
    return state


def context_for_owner(db):
    cog = cog_mod.CyberpunkCampaignCog(None, store=db, award_campaign=lambda *_: True)
    # No external API or actual Discord change: actual grant policy runs with
    # local stand-ins, and the actual command/transaction executes on SQLite.
    guild = NS(id=1, owner_id=1, me=NS(id=5, guild_permissions=NS(manage_roles=True)),
               fetch_member=AsyncMock(), fetch_roles=AsyncMock(), fetch_channels=AsyncMock(),
               create_role=AsyncMock())
    ctx = NS(guild=guild, channel=NS(id=2), author=NS(id=1), send=AsyncMock())
    cog.hall = NS(finale=AsyncMock(), recover_archived=AsyncMock(), flush=AsyncMock())
    cog._refresh_campaign_welcome = AsyncMock()
    return cog, ctx


@pytest.mark.asyncio
async def test_legacy_owner_completed_save_settles_title_and_rolls_over_via_command(tmp_path):
    db = CampaignStore(tmp_path / "campaign.sqlite3", High(), High())
    old = complete_owner_legacy(db)
    assert old["champion_awards"] == {"1": False}
    cog, ctx = context_for_owner(db)
    await cog.cyber_status.callback(cog, ctx)
    awarded = db.load(1, 2)
    assert awarded["champion_awards"] == {"1": False}
    assert awarded["champion_unassigned"] == {"1": CHAMPION_OWNER_UNASSIGNED}
    assert pending_champion_members(awarded) == ()
    text = "\n".join(c.args[0] for c in ctx.send.await_args_list)
    assert "earned the title" in text and "no role was assigned" in text
    assert "title(s) delivered" not in text
    await cog.cyber_champion.callback(cog, ctx, "status")
    assert "earned and recorded, no automatic role assignment (server owner)" in ctx.send.await_args.args[0]
    await cog.cyber_status.callback(cog, ctx)
    assert sum("no role was assigned" in c.args[0] for c in ctx.send.await_args_list) == 1
    assert not db.acknowledge_champion(1, 2, 1, 42, old["campaign_id"])
    assert not db.settle_owner_champion(1, 2, 1, 42, old["campaign_id"])
    await cog.cyber_new.callback(cog, ctx, "medium", "medium", "CONFIRM")
    new = db.load(1, 2)
    assert new["campaign_id"] != old["campaign_id"] and new["chapter"] == 0
    assert new["champion_role_id"] == 42 and not new["champion_awards"] and not new["champion_unassigned"]
    assert not db.settle_owner_champion(1, 2, 1, 42, old["campaign_id"])
    with closing(db._connect()) as conn:
        archives = conn.execute("SELECT data FROM campaign_completed_archive").fetchall()
    assert len(archives) == 1
    previous = json.loads(archives[0][0])
    assert previous["campaign_id"] == old["campaign_id"]
    assert previous["champion_awards"] == {"1": False}
    assert previous["champion_unassigned"] == {"1": CHAMPION_OWNER_UNASSIGNED}
    assert all(item["delivered"] for item in previous["reward_outbox"])
    assert "A new campaign begins" in ctx.send.await_args.args[0]
    ctx.guild.fetch_member.assert_not_awaited()
    ctx.guild.fetch_roles.assert_not_awaited()
    ctx.guild.fetch_channels.assert_not_awaited()
    ctx.guild.create_role.assert_not_awaited()


@pytest.mark.asyncio
async def test_direct_rollover_settles_owner_but_keeps_ordinary_blocked_reward_pending(tmp_path, monkeypatch):
    db = CampaignStore(tmp_path / "campaign.sqlite3", High(), High())
    old = complete_owner_legacy(db)
    # Another earned award cannot be silently settled as owner simply because
    # delivery was blocked (unsafe role, changed hierarchy, departed member).
    old["champion_awards"]["3"] = False
    with closing(db._connect()) as conn, conn:
        db._save(conn, 1, 2, old)
    cog, ctx = context_for_owner(db)
    original = cog_mod.grant_champion_role
    responses = iter(("blocked", "retry", "already"))

    async def grant(guild, member, role):
        if member == guild.owner_id:
            return await original(guild, member, role)
        assert member == 3 and role == 42
        return next(responses)

    monkeypatch.setattr(cog_mod, "grant_champion_role", grant)
    for _ in range(2):
        await cog.cyber_new.callback(cog, ctx, "medium", "medium", "CONFIRM")
        state = db.load(1, 2)
        assert state["campaign_id"] == old["campaign_id"] and state["chapter"] == 5
        assert state["champion_awards"] == {"1": False, "3": False}
        assert state["champion_unassigned"] == {"1": CHAMPION_OWNER_UNASSIGNED}
        assert pending_champion_members(state) == ("3",)
        assert "Champion awards are still queued" in ctx.send.await_args.args[0]
    await cog.cyber_new.callback(cog, ctx, "medium", "medium", "CONFIRM")
    new = db.load(1, 2)
    assert new["campaign_id"] != old["campaign_id"]
    with closing(db._connect()) as conn:
        previous = json.loads(conn.execute("SELECT data FROM campaign_completed_archive").fetchone()[0])
    assert previous["champion_awards"] == {"1": False, "3": True}
    assert previous["champion_unassigned"] == {"1": CHAMPION_OWNER_UNASSIGNED}


def test_owner_settlement_refuses_stale_campaign_or_role_and_nonexistent_award(tmp_path):
    db = CampaignStore(tmp_path / "campaign.sqlite3", High(), High())
    state = complete_owner_legacy(db)
    assert not db.settle_owner_champion(1, 2, 1, 43, state["campaign_id"])
    assert not db.settle_owner_champion(1, 2, 1, 42, "wrong-campaign")
    assert not db.settle_owner_champion(1, 2, 1, 42, None)
    assert not db.settle_owner_champion(1, 2, 99, 42, state["campaign_id"])
    assert db.load(1, 2)["champion_unassigned"] == {}


@pytest.mark.asyncio
async def test_direct_owner_rollover_needs_no_status_retry(tmp_path):
    db = CampaignStore(tmp_path / "campaign.sqlite3", High(), High())
    old = complete_owner_legacy(db)
    cog, ctx = context_for_owner(db)
    await cog.cyber_new.callback(cog, ctx, "medium", "medium", "CONFIRM")
    new = db.load(1, 2)
    assert new["campaign_id"] != old["campaign_id"]
    with closing(db._connect()) as conn:
        previous = json.loads(conn.execute("SELECT data FROM campaign_completed_archive").fetchone()[0])
    assert previous["champion_awards"] == {"1": False}
    assert previous["champion_unassigned"] == {"1": CHAMPION_OWNER_UNASSIGNED}
    assert all(item["delivered"] for item in previous["reward_outbox"])
    assert "A new campaign begins" in ctx.send.await_args.args[0]
    assert any("no role was assigned" in call.args[0] for call in ctx.send.await_args_list)
    ctx.guild.fetch_member.assert_not_awaited()
