import pytest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from cogs import cyberpunk_campaign_cog as cog_mod

from src.campaign import CampaignStore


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
