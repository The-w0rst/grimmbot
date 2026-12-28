"""Exercise every difficulty/length choice, legacy pacing and boss previews."""
from itertools import product
import json
import sqlite3
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs import cyberpunk_campaign_cog as mod
from src.campaign import (
    CampaignStore, CampaignError, DIFFICULTIES, CAMPAIGN_LENGTHS, QUESTS,
    context_summary, describe, progress_goal, tactics_preview,
)
from src.campaign_dialogue import local_dialogue
from src.campaign_progression import BOSSES


class High:
    def randint(self, low, high):
        return high


class Low:
    def randint(self, low, high):
        return low


COMBINATIONS = [(difficulty, length, points + int(difficulty == "hard"))
                for difficulty, (length, points) in product(DIFFICULTIES, CAMPAIGN_LENGTHS.items())]


def store(tmp_path, rng=None):
    return CampaignStore(tmp_path / "campaign.sqlite3", rng or High())


@pytest.mark.parametrize("difficulty,length,goal", COMBINATIONS)
def test_nine_combinations_have_real_length_and_all_five_chapters(tmp_path, difficulty, length, goal):
    db = store(tmp_path)
    result, state = db.apply(1, 10, 100, "start", difficulty, length)
    assert state["difficulty"] == difficulty and state["length"] == length
    assert progress_goal(state) == goal
    assert f"Length: {length.title()}" in result and f"0/{goal}" in result
    db.apply(1, 10, 100, "create", "solo", "")
    # Opening the save again always resumes its actual pace.
    reopened = store(tmp_path)
    _, state = reopened.apply(1, 10, 100, "start")
    assert progress_goal(state) == goal and state["length"] == length and state["difficulty"] == difficulty
    for chapter in range(len(QUESTS)):
        for milestone in range(1, goal + 1):
            result, state = reopened.apply(1, 10, 100, "act", "combat", "complete the objective")
            assert f"Quest progress: {milestone}/{goal}." in result
            if milestone < goal:
                assert state["chapter"] == chapter and state["progress"] == milestone
                assert f"{milestone}/{goal}" in describe(state)
                assert f"{milestone}/{goal}" in context_summary(state)
            else:
                assert state["chapter"] == chapter + 1 and state["progress"] == 0
                assert QUESTS[chapter][0] in result
        # Chapter rewards still issue only once per chapter, not for every check.
        assert state["players"]["100"]["xp"] == 20 * (chapter + 1)
    assert state["chapter"] == 5 and state["ending"] is not None
    assert "Campaign finished" in result
    with pytest.raises(CampaignError, match="complete"):
        reopened.apply(1, 10, 100, "act", "combat", "extra action")


@pytest.mark.parametrize("difficulty,length,goal", COMBINATIONS)
def test_boss_preview_and_actual_boss_on_last_required_point(tmp_path, difficulty, length, goal):
    db = store(tmp_path)
    db.apply(1, 10, 100, "start", difficulty, length)
    _, initial = db.apply(1, 10, 100, "create", "solo", "")
    first_preview = tactics_preview(initial, 100)
    assert f"0/{goal}" in first_preview
    assert ("Next fight: chapter boss" if goal == 1 else "Next fight: ordinary proxy") in first_preview
    # A separate disposable save demonstrates the actual first fight as well.
    db.apply(1, 20, 100, "start", difficulty, length)
    db.apply(1, 20, 100, "create", "solo", "")
    db.rng = Low()
    _, first_fight = db.apply(1, 20, 100, "fight")
    assert first_fight["encounter"]["boss"] is (goal == 1)
    # Advance to the final milestone in the original save via successful checks.
    db.rng = High()
    for _ in range(goal - 1):
        db.apply(1, 10, 100, "act", "combat", "prepare the objective")
    final_point = db.load(1, 10)
    preview = tactics_preview(final_point, 100)
    assert f"{goal - 1}/{goal}" in preview and "Next fight: chapter boss" in preview
    db.rng = Low()
    _, fighting = db.apply(1, 10, 100, "fight")
    foe = fighting["encounter"]
    assert foe["boss"] and foe["name"] == BOSSES[0][0]
    assert f"DC {foe['dc']}" in preview
    # Reopening/pausing a fight retains the real saved boss, DC and HP.
    reopened = store(tmp_path, High())
    _, resumed = reopened.apply(1, 10, 100, "start")
    assert resumed["encounter"] == foe and progress_goal(resumed) == goal
    assert "Current encounter: chapter boss" in tactics_preview(resumed, 100)
    for _ in range(10):
        result, state = reopened.apply(1, 10, 100, "fight")
        if state["encounter"] is None:
            break
    assert state["chapter"] == 1 and f"{goal}/{goal}" in result
    assert any(":boss:" in reward["event_id"] for reward in state["reward_outbox"])


def test_selection_defaults_updates_only_explicit_option_and_locks_after_join(tmp_path):
    db = store(tmp_path)
    _, state = db.apply(1, 10, 100, "start")
    assert (state["difficulty"], state["length"], progress_goal(state)) == ("medium", "medium", 2)
    _, state = db.apply(1, 10, 100, "start", " HARD ", " LONG ")
    assert (state["difficulty"], state["length"], progress_goal(state)) == ("hard", "long", 4)
    _, state = db.apply(1, 10, 100, "start", "easy")
    assert (state["difficulty"], state["length"], progress_goal(state)) == ("easy", "long", 3)
    _, state = db.apply(1, 10, 100, "start", "short")
    assert (state["difficulty"], state["length"], progress_goal(state)) == ("easy", "short", 1)
    _, state = db.apply(1, 10, 100, "start", "", "medium")
    assert (state["difficulty"], state["length"], progress_goal(state)) == ("easy", "medium", 2)
    for invalid in (("wrong",), ("easy", "tiny"), ("long", "hard"), ("easy", "long extra"), ("easy", "short", "extra")):
        before = db.load(1, 10)
        with pytest.raises(CampaignError, match="Choose"):
            db.apply(1, 10, 100, "start", *invalid)
        assert db.load(1, 10) == before
    db.apply(1, 10, 100, "create", "solo", "")
    db.apply(1, 10, 100, "leave")
    # Inactive/saved sheet still locks shared settings.
    for options in (("hard", "medium"), ("easy", "long"), ("short",)):
        before = db.load(1, 10)
        with pytest.raises(CampaignError, match="locked"):
            db.apply(1, 10, 100, "start", *options)
        assert db.load(1, 10) == before
    _, state = db.apply(1, 10, 100, "start", "easy", "medium")
    assert state["players"]["100"]["active"] is False and progress_goal(state) == 2


@pytest.mark.parametrize("difficulty", DIFFICULTIES)
def test_legacy_campaign_retains_two_points_and_exact_inflight_foe(tmp_path, difficulty):
    db = store(tmp_path)
    db.apply(1, 10, 100, "start", difficulty, "medium")
    db.apply(1, 10, 100, "create", "solo", "")
    db.apply(1, 10, 100, "act", "combat", "first legacy success")
    db.rng = Low()
    _, legacy = db.apply(1, 10, 100, "fight")
    # Reproduce a prior release save: no pace fields, already in its second-point boss battle.
    legacy["version"] = 2
    legacy.pop("length")
    legacy.pop("progress_goal")
    legacy["encounter"].update({"boss": True, "name": BOSSES[0][0], "hp": 4, "max_hp": 11, "dc": 13})
    old_foe = legacy["encounter"].copy()
    with sqlite3.connect(db.path) as conn:
        conn.execute("UPDATE campaigns SET data=?", (json.dumps(legacy),))
    reopened = store(tmp_path)
    migrated = reopened.load(1, 10)
    assert migrated["length"] == "medium" and progress_goal(migrated) == 2
    assert migrated["difficulty"] == difficulty and migrated["encounter"] == old_foe
    assert migrated["players"] == legacy["players"] and migrated["progress"] == 1
    # Even explicit repetition of a Hard Medium setting can't silently turn old 2 into 3.
    _, resumed = reopened.apply(1, 10, 100, "start", difficulty, "medium")
    assert progress_goal(resumed) == 2 and resumed["encounter"] == old_foe
    with pytest.raises(CampaignError, match="locked"):
        reopened.apply(1, 10, 100, "start", difficulty, "long")
    result, after = reopened.apply(1, 10, 100, "fight")
    assert after["chapter"] == 1 and "2/2" in result
    assert progress_goal(after) == 2
    assert store(tmp_path).load(1, 10) == after


@pytest.mark.asyncio
async def test_native_start_help_status_quest_and_dialogue_expose_saved_goal(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "OPENAI_KEY_CYCLE", None)
    db = store(tmp_path)
    cog = mod.CyberpunkCampaignCog(NS(), db, award_campaign=lambda *_: True)
    ctx = NS(author=NS(id=100), guild=NS(id=1), channel=NS(id=10), send=AsyncMock())
    await cog.cyber_start.callback(cog, ctx, "hard", length="long")
    assert "Length: Long (4 progress points per chapter)" in ctx.send.call_args.args[0]
    await cog.cyber_create.callback(cog, ctx, "solo")
    await cog.cyber_act.callback(cog, ctx, "tech", action="fix the relay")
    state = db.load(1, 10)
    assert "Progress: 1/4." in local_dialogue(state, "What is our objective?", "Curse", 100)
    assert any("Progress: 1/4." in call.args[0] for call in ctx.send.await_args_list)
    for callback in (cog.cyber_status, cog.cyber_quest, cog.cyber_tactics):
        await callback.callback(cog, ctx)
        assert "/4" in ctx.send.call_args.args[0]
    ctx.send.reset_mock()
    await cog.cyber_help.callback(cog, ctx)
    pages = [call.args[0] for call in ctx.send.await_args_list]
    guide = "\n".join(pages)
    assert all(len(page) <= 1900 for page in pages)
    assert "[short|medium|long]" in guide and "Hard adds one" in guide
    before = db.load(1, 10)
    await cog.cyber_start.callback(cog, ctx, "hard", length="long extra")
    assert "Choose ?cyberstart" in ctx.send.call_args.args[0]
    assert db.load(1, 10) == before
    await cog.cyber_start.callback(cog, ctx)
    assert "Length: Long" in ctx.send.call_args.args[0] and progress_goal(db.load(1, 10)) == 4
