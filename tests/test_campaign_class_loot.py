from collections import Counter
import pytest

from src.campaign import CampaignError, CampaignStore, finale_bonus
from src.campaign_loot import award_chapter_gear
from src.campaign_progression import GEAR, class_catalog, gear_effects, shop_summary


class High:
    def randint(self, low, high):
        return high


class Low:
    def randint(self, low, high):
        return low


def test_catalog_exact_sizes_and_legendary_binding():
    classes = ("solo", "netrunner", "ghost", "face", "medic", "tech")
    assert len(GEAR) == 113
    for role in classes:
        entries = {key: gear for key, gear in GEAR.items() if gear.allowed_class == role}
        assert Counter(g.rarity for g in entries.values()) == {
            "common": 5, "uncommon": 3, "rare": 2, "legendary": 6,
        }
        assert all(g.bonded == (g.rarity == "legendary") for g in entries.values())
        assert sum(g.slot == "cyberware" for g in entries.values() if g.bonded) == 5
        assert sum(g.slot == "weapon" for g in entries.values() if g.bonded) == 1
        assert all(len(class_catalog(role, page)) < 1900 for page in (1, 2))
        assert all(key not in shop_summary() for key in entries)


def test_real_campaign_earns_exactly_one_relic_before_finale(tmp_path):
    db = CampaignStore(tmp_path / "campaign.sqlite3", High(), Low())
    db.apply(1, 2, 1, "create", "netrunner", "")
    for _ in range(8):
        _, state = db.apply(1, 2, 1, "act", "tech", "finish objective")
    assert state["chapter"] == 4
    award = state["legendary_award"]
    p = state["players"]["1"]
    assert award["member"] == "1" and GEAR[award["item"]].bonded
    assert len(state["gear_loot_awards"]) == 4
    assert len(set(state["gear_loot_awards"].values())) == 4
    db = CampaignStore(db.path, High(), Low())
    db.apply(1, 2, 1, "equip", award["item"])
    state = db.load(1, 2)
    assert finale_bonus(state, state["players"]["1"], True) == 2
    assert finale_bonus(state, state["players"]["1"], False) == 0
    db.apply(1, 2, 1, "unequip", "cyberware")
    assert finale_bonus(db.load(1, 2), db.load(1, 2)["players"]["1"], True) == 0
    assert p["inventory"][award["item"]] == 1
    for _ in range(2):
        _, state = db.apply(1, 2, 1, "act", "tech", "finish finale")
    assert state["chapter"] == 5 and state["legendary_award"] == award
    assert sum(GEAR[x].bonded for x in state["players"]["1"]["inventory"] if x in GEAR) == 1


def test_personal_loot_is_contributor_only_and_no_duplicate_after_trade():
    players = {str(i): {"class": "Solo", "inventory": {}} for i in (1, 2, 3)}
    state = {"chapter": 3, "players": players}
    text = award_chapter_gear(state, ["1", "2"], GEAR, Low())
    assert "permanently neural-bound" in text
    assert state["legendary_award"]["member"] == "1"
    assert players["3"]["inventory"] == {}
    awarded = state["gear_loot_awards"]["3:1"]
    players["1"]["inventory"].pop(awarded)
    assert not award_chapter_gear(state, ["1", "2"], GEAR, Low())
    assert awarded not in players["1"]["inventory"]
    state["chapter"] = 4
    award_chapter_gear(state, ["1"], GEAR, Low())
    assert awarded not in players["1"]["inventory"]
    assert sum(GEAR[x].bonded for p in players.values() for x in p["inventory"]) == 1


def test_gear_cannot_be_purchased_and_wrong_class_effects_ignored(tmp_path):
    db = CampaignStore(tmp_path / "campaign.sqlite3", High())
    db.apply(1, 2, 1, "create", "medic", "")
    with pytest.raises(CampaignError, match="earned"):
        db.apply(1, 2, 1, "buy", "solo_streetline_baton")
    p = db.load(1, 2)["players"]["1"]
    p["inventory"]["solo_streetline_baton"] = 1
    p["equipment"]["weapon"] = "solo_streetline_baton"
    assert gear_effects(p, "combat") == (0, 0, 0)


def test_long_campaign_extra_loot_and_legendary_weapon(tmp_path):
    db = CampaignStore(tmp_path / "campaign.sqlite3", High(), High())
    db.apply(1, 2, 1, "start", "hard", "long")
    db.apply(1, 2, 1, "create", "solo", "")
    for _ in range(16):
        _, state = db.apply(1, 2, 1, "act", "combat", "finish milestone")
    assert state["chapter"] == 4 and len(state["gear_loot_awards"]) == 12
    item = state["legendary_award"]["item"]
    assert GEAR[item].slot == "weapon" and GEAR[item].bonded
    assert len({x for x in state["gear_loot_awards"].values() if x}) == 10
    _, state = db.apply(1, 2, 1, "equip", item)
    assert finale_bonus(state, state["players"]["1"], True) == 2
    db.apply(1, 2, 1, "unequip", "weapon")
    assert db.load(1, 2)["players"]["1"]["inventory"][item] == 1
