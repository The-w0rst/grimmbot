import pytest

from src.campaign import CampaignStore, CampaignError, _new, quest, difficulty_modifiers, tactics_preview


class LowRoll:
    def randint(self, low, high):
        return low


@pytest.mark.parametrize("mode,dc,hp", [("easy", 9, 5), ("medium", 11, 7), ("hard", 12, 8)])
def test_saved_difficulty_is_locked_and_preview_matches(tmp_path, mode, dc, hp):
    store = CampaignStore(tmp_path / "campaign.sqlite3", LowRoll())
    store.apply(1, 2, 3, "start", mode)
    _, state = store.apply(1, 2, 3, "create", "solo", "")
    assert quest(state)[4] == dc
    assert f"DC {dc}" in tactics_preview(state, 3)
    _, state = store.apply(1, 2, 3, "fight")
    assert state["encounter"]["max_hp"] == hp
    assert state["encounter"]["dc"] == dc
    store = CampaignStore(tmp_path / "campaign.sqlite3", LowRoll())
    assert store.load(1, 2)["difficulty"] == mode
    other = "hard" if mode != "hard" else "easy"
    with pytest.raises(CampaignError, match="locked"):
        store.apply(1, 2, 3, "start", other)
    _, resumed = store.apply(1, 2, 3, "start")
    assert resumed["encounter"] == state["encounter"]


def test_scaling_and_default(tmp_path):
    store = CampaignStore(tmp_path / "campaign.sqlite3")
    _, state = store.apply(1, 2, 3, "start")
    assert state["difficulty"] == "medium"
    with pytest.raises(CampaignError, match="Choose"):
        store.apply(1, 2, 3, "start", "impossible")
    for chapter in range(5):
        state = _new()
        state["chapter"] = chapter
        assert difficulty_modifiers(state) == (0, 0, 0)
        state["difficulty"] = "easy"
        easy = difficulty_modifiers(state)
        state["difficulty"] = "hard"
        hard = difficulty_modifiers(state)
        assert all(a <= 0 <= b for a, b in zip(easy, hard))
