import pytest

from src.campaign import CampaignError, CampaignStore, attributes, tactics_preview
from src.campaign_progression import charge_remaining, gear_effects


class Sequence:
    def __init__(self, *values):
        self.values = iter(values)

    def randint(self, low, high):
        value = next(self.values)
        assert low <= value <= high
        return value


class High:
    def randint(self, low, high):
        return high


class MissAndHit:
    def randint(self, low, high):
        return low if high == 20 else high


def test_initiative_rolled_once_persisted_and_paused_players_skipped(tmp_path):
    db = CampaignStore(tmp_path / "campaign.sqlite3", Sequence(1, 20, 1, 3))
    db.apply(1, 2, 100, "create", "solo", "")
    db.apply(1, 2, 200, "create", "ghost", "")
    intro, state = db.apply(1, 2, 100, "fight")
    assert "acts first" in intro and state["turn"] == "200"
    assert state["encounter"]["contributors"] == []
    init = state["encounter"]["initiative"]
    assert [row["member"] for row in init] == ["200", "100"]
    assert [row["roll"] for row in init] == [20, 1]
    with pytest.raises(CampaignError, match="turn"):
        db.apply(1, 2, 100, "fight")
    db = CampaignStore(db.path, Sequence(1, 3))
    result, state = db.apply(1, 2, 200, "fight")
    assert "miss" in result and state["turn"] == "100"
    assert state["encounter"]["initiative"] == init
    _, state = db.apply(1, 2, 100, "pause")
    assert state["turn"] == "200"
    _, state = db.apply(1, 2, 100, "resume")
    assert state["encounter"]["initiative"] == init


def test_cyberware_and_heavy_armor_are_sidegrades(tmp_path):
    db = CampaignStore(tmp_path / "campaign.sqlite3", High())
    db.apply(1, 2, 100, "create", "ghost", "")
    for _ in range(4):
        db.apply(1, 2, 100, "act", "stealth", "sneak")
    db.apply(1, 2, 100, "buy", "kinetic_leg_augments")
    db.apply(1, 2, 100, "equip", "kinetic_leg_augments")
    p = db.load(1, 2)["players"]["100"]
    assert attributes(p)["speed"] == 5
    db.apply(1, 2, 100, "buy", "synaptic_accelerator")
    db.apply(1, 2, 100, "equip", "synaptic_accelerator")
    p = db.load(1, 2)["players"]["100"]
    assert attributes(p)["speed"] == 3 and attributes(p)["reflex"] == 5
    p["inventory"]["mirror_coat"] = 1
    p["equipment"]["armor"] = "mirror_coat"
    assert attributes(p)["speed"] == 2 and gear_effects(p)[2] == 2


def test_shield_charge_consumption_and_safe_recovery(tmp_path):
    db = CampaignStore(tmp_path / "campaign.sqlite3", High())
    db.apply(1, 2, 100, "create", "solo", "")
    for _ in range(2):
        db.apply(1, 2, 100, "act", "combat", "repair relay")
    db.apply(1, 2, 100, "buy", "pulse_shield")
    db.apply(1, 2, 100, "equip", "pulse_shield")
    state = db.load(1, 2)
    assert "3/3 charge" in tactics_preview(state, 100)
    db.rng = MissAndHit()
    for remaining in (2, 1, 0):
        result, state = db.apply(1, 2, 100, "fight")
        assert f"charge {remaining}/3" in result
        assert charge_remaining(state["players"]["100"], "pulse_shield") == remaining
    db = CampaignStore(db.path, MissAndHit())
    prev = state["players"]["100"]["hp"]
    _, state = db.apply(1, 2, 100, "fight")
    assert state["players"]["100"]["hp"] == prev - 3
    assert gear_effects(state["players"]["100"])[2] == 0
    with pytest.raises(CampaignError, match="outside combat"):
        db.apply(1, 2, 100, "charge", "pulse_shield")
    db.rng = High()
    while state["encounter"]:
        _, state = db.apply(1, 2, 100, "fight")
    db.apply(1, 2, 100, "unequip", "armor")
    _, state = db.apply(1, 2, 100, "equip", "pulse_shield")
    assert charge_remaining(state["players"]["100"], "pulse_shield") == 0
    credits = state["players"]["100"]["credits"]
    _, state = db.apply(1, 2, 100, "charge", "pulse_shield")
    assert charge_remaining(state["players"]["100"], "pulse_shield") == 3
    assert state["players"]["100"]["credits"] == credits - 4
    with pytest.raises(CampaignError, match="fully charged"):
        db.apply(1, 2, 100, "charge", "pulse_shield")
    db.rng = MissAndHit()
    _, state = db.apply(1, 2, 100, "fight")
    assert charge_remaining(state["players"]["100"], "pulse_shield") == 2
    db.rng = High()
    while state["encounter"]:
        _, state = db.apply(1, 2, 100, "fight")
    _, state = db.apply(1, 2, 100, "rest")
    assert charge_remaining(state["players"]["100"], "pulse_shield") == 3


def test_neural_coprocessor_affects_tech_and_reflex_guard_preview(tmp_path):
    db = CampaignStore(tmp_path / "campaign.sqlite3", High())
    db.apply(1, 2, 1, "create", "netrunner", "")
    db.apply(1, 2, 1, "act", "tech", "repair")
    db.apply(1, 2, 1, "act", "tech", "repair")
    db.apply(1, 2, 1, "buy", "neural_coprocessor")
    db.apply(1, 2, 1, "equip", "neural_coprocessor")
    db.rng = Sequence(7)
    result, state = db.apply(1, 2, 1, "act", "tech", "decode")
    assert attributes(state["players"]["1"])["intelligence"] == 5
    assert "d20 7+5 vs DC 12: success" in result
    # Reflex equipment is independent of the intelligence slot.
    p = state["players"]["1"]
    p["inventory"]["synaptic_accelerator"] = 1
    p["equipment"]["cyberware"] = "synaptic_accelerator"
    assert attributes(p)["reflex"] == 4 and attributes(p)["intelligence"] == 3
    assert "guarded:" in tactics_preview(state, 1)
