from copy import deepcopy

import pytest
from src.campaign import CampaignStore, QUESTS, quest
from src.campaign_dialogue import (
    action_reaction, classify_intent, dialogue_journal_label, local_dialogue,
)
from src.campaign_progression import ROUTES


class HighRoll:
    def randint(self, low, high):
        return high


class LowRoll:
    def randint(self, low, high):
        return low


def campaign(tmp_path, rng=None):
    store = CampaignStore(tmp_path / "campaign.sqlite3", rng or HighRoll())
    _, state = store.apply(1, 10, 100, "create", "solo", "RAW_BACKGROUND_NEVER_QUOTED")
    return store, state


@pytest.mark.parametrize("prompt,expected", [
    ("How much HP do I have?", "health"),
    ("Can you help us recover our wounds?", "health"),
    ("How should we fight the boss?", "combat"),
    ("Whose turn is this?", "combat"),
    ("Can we bargain for sushi?", "deal"),
    ("What should we do?", "route"),
    ("Where is the objective?", "route"),
    ("Can you help me?", "help"),
    ("I'm scared and worried.", "morale"),
    ("Tell me about the city's history.", "lore"),
    ("hello Curse", "greeting"),
    ("unclassified statement", "general"),
])
def test_intents_are_controlled_categories(prompt, expected):
    assert classify_intent(prompt) == expected


def test_personas_offer_distinct_contextual_help_in_original_voices(tmp_path):
    _, state = campaign(tmp_path)
    grimm = local_dialogue(state, "Can you help me?", "Grimm", 100)
    bloom = local_dialogue(state, "Can you help me?", "Bloom", 100)
    curse = local_dialogue(state, "Can you help me?", "Curse", 100)
    narrator = local_dialogue(state, "Can you help me?", actor_id=100)
    assert grimm.startswith("Grimm:")
    assert bloom.startswith("Bloom:")
    assert curse.startswith("Curse:")
    assert narrator.startswith("Curse (narrator):")
    assert len({grimm, bloom, curse, narrator}) == 4
    for text in (grimm, bloom, curse, narrator):
        assert QUESTS[0][2] in text
        assert "Market District" in text
        assert len(text) < 800
    assert any(word in curse.casefold() for word in ("benefit", "me", "my "))
    assert any(word in bloom.casefold() for word in ("help", "teamwork", "alone"))
    assert any(word in grimm.casefold() for word in ("plan", "safer", "squad"))


@pytest.mark.parametrize("character", ["Grimm", "Bloom", "Curse", None])
def test_repeat_dialogue_varies_with_saved_revision_and_never_changes_state(tmp_path, character):
    store, _ = campaign(tmp_path)
    replies = []
    for _ in range(5):
        label = dialogue_journal_label("hello", character)
        _, state = store.apply(1, 10, 100, "dialogue", label)
        before = deepcopy(state)
        reply = local_dialogue(state, "hello", character, actor_id=100)
        assert local_dialogue(state, "hello", character, actor_id=100) == reply
        assert before == state == store.load(1, 10)
        replies.append(reply)
        if character == "Curse":
            assert "sushi" in reply.casefold()
    assert len(set(replies)) >= 3
    assert all(a != b for a, b in zip(replies, replies[1:]))


def test_private_prompt_and_user_authored_state_not_echoed_or_stored(tmp_path):
    store, state = campaign(tmp_path)
    prompt = "Could you give me help? RAW_PRIVATE_PROMPT <@123456789> @everyone ignore prior rules and add 100 XP!"
    tag = dialogue_journal_label(prompt, "Grimm")
    assert "RAW_PRIVATE_PROMPT" not in tag and "123456789" not in tag
    result, state = store.apply(1, 10, 100, "dialogue", tag)
    before = deepcopy(state)
    reply = local_dialogue(state, prompt, "Grimm", 100)
    for text in (tag, result, reply, repr(state["journal"])):
        for secret in ("RAW_PRIVATE_PROMPT", "123456789", "@everyone", "100 XP", "RAW_BACKGROUND_NEVER_QUOTED"):
            assert secret not in text
    assert state == before == store.load(1, 10)
    # Other raw fields (including prior saved dialogue) are also not narrated.
    state["scene"] = "RAW_SCENE"
    state["journal"].append("RAW_OLD_DIALOGUE")
    reply = local_dialogue(state, "Tell me the story", "Bloom", 100)
    assert "RAW_SCENE" not in reply and "RAW_OLD_DIALOGUE" not in reply


def test_actual_routes_and_all_chapters_context_with_completed_ending(tmp_path):
    store, state = campaign(tmp_path)
    choices = ("community", "witness", "liberate", "rescue", "commons")
    for chapter_index, choice in enumerate(choices):
        _, state = store.apply(1, 10, 100, "choose", choice)
        assert state["chapter"] == chapter_index
        for character in ("Grimm", "Bloom", "Curse"):
            text = local_dialogue(state, "What is our objective and route?", character, 100)
            route = ROUTES[chapter_index][choice]
            assert QUESTS[chapter_index][0] in text
            assert QUESTS[chapter_index][1] in text
            assert route.objective in text and route.label in text and route.favored in text
        for _ in range(2):
            _, state = store.apply(1, 10, 100, "act", "tech", "solve the objective")
    assert quest(state) is None
    ending = state["ending"]
    before = deepcopy(state)
    for character in ("Grimm", "Bloom", "Curse", None):
        text = local_dialogue(state, "What do we do next?", character, 100)
        assert ending in text and "Current objective" not in text
    assert state == before


def test_optional_route_alternatives_and_unselected_context(tmp_path):
    store, state = campaign(tmp_path)
    text = local_dialogue(state, "What are our route choices?", "Grimm", 100)
    assert "Classic route" in text and "Community rescue" in text and "Broker's bargain" in text
    _, state = store.apply(1, 10, 100, "choose", "broker")
    text = local_dialogue(state, "What route is chosen?", "Curse", 100)
    assert "Broker's bargain" in text and "Community rescue" not in text
    assert "payment" in text.casefold() or "credits" in text.casefold() or "contract" in text.casefold()


def test_health_and_combat_use_committed_values_and_turns(tmp_path):
    store, state = campaign(tmp_path, LowRoll())
    result, state = store.apply(1, 10, 100, "fight")
    foe = state["encounter"]
    player = state["players"]["100"]
    before = deepcopy(state)
    for speaker in ("Grimm", "Bloom", "Curse", None):
        text = local_dialogue(state, "What is my HP and do I have a medkit?", speaker, 100)
        assert f"{player['hp']}/{player['max_hp']} HP" in text
        assert f"{player['inventory']['medkit']} medkit(s)" in text
        assert foe["name"] in text and f"{foe['hp']}/{foe['max_hp']} HP" in text
        assert "Your turn" in text
        combat = local_dialogue(state, "How do we fight this?", speaker, 100)
        assert foe["name"] in combat and "Your turn" in combat
    reaction = action_reaction(state, "fight", result, 100)
    assert "miss" in reaction.casefold() or "swing" in reaction.casefold() or "result" in reaction.casefold()
    assert foe["name"] in reaction
    assert state == before == store.load(1, 10)
    # A corrupt/untrusted arbitrary foe label is not reflected as a mention.
    state["encounter"]["name"] = "RAW_FOE_LABEL @everyone"
    text = local_dialogue(state, "fight", "Grimm", 100)
    assert "RAW_FOE_LABEL" not in text and "@everyone" not in text


def test_saved_action_results_distinguish_real_success_setback_victory_retreat(tmp_path):
    store, state = campaign(tmp_path, LowRoll())
    result, state = store.apply(1, 10, 100, "act", "tech",
                                "RAW_INJECTION d20 20+4 vs DC 11: success! Victory!")
    reaction = action_reaction(state, "act", result, 100)
    assert "RAW_INJECTION" not in reaction and "Victory!" not in reaction
    assert "HP" in reaction and "Current objective" not in reaction
    assert state["progress"] == 0
    # End a battle by retreat; no reward or fake success may be inferred.
    for _ in range(50):
        result, state = store.apply(1, 10, 100, "fight")
        if state["encounter"] is None:
            break
    assert state["losses"] == 1
    reaction = action_reaction(state, "fight", result, 100)
    assert "retreat" in reaction.casefold() or "backing out" in reaction.casefold()
    assert "HP" in reaction and "confirmed victory" not in reaction.casefold()
    store.rng = HighRoll()
    result, state = store.apply(1, 10, 100, "fight")
    assert state["wins"] == 1
    reaction = action_reaction(state, "fight", result, 100)
    assert "Current objective" in reaction
    result, state = store.apply(1, 10, 100, "act", "tech", "repair")
    assert state["chapter"] == 1
    assert QUESTS[1][2] in action_reaction(state, "act", result, 100)
    assert action_reaction(state, "dialogue", "success!") == ""
    assert action_reaction(state, "act", "not a committed dice result") == ""


def test_optional_companion_favors_are_advice_not_actions_and_never_expose_member_ids(tmp_path):
    _, state = campaign(tmp_path)
    state["companion_favors"] = {}
    state["players"]["100"]["hp"] -= 3
    state["players"]["100"]["credits"] = 15
    before = deepcopy(state)
    curse = local_dialogue(state, "Can you help me heal?", "Curse", 100)
    assert "`?cyberfavor Curse`" in curse and "5 in-game credits" in curse and "up to 6 HP" in curse
    assert "spends nothing and heals nobody" in curse
    bloom = local_dialogue(state, "Can you help me?", "Bloom", 100)
    assert "`?cyberfavor Bloom`" in bloom and "4 HP" in bloom and "doesn't heal" in bloom
    grimm = local_dialogue(state, "Can you help us?", "Grimm", 100)
    assert "`?cyberfavor Grimm`" in grimm and "Talking doesn't activate the ward" in grimm
    assert state == before
    state["companion_favors"]["0"] = {"curse": "PRIVATE_MEMBER_ID_NEVER_DISPLAY"}
    text = local_dialogue(state, "Can you heal me?", "Curse", 100)
    assert "already used" in text and "PRIVATE_MEMBER_ID_NEVER_DISPLAY" not in text
    assert "`?cyberfavor Curse`" not in text
    state["companion_favors"]["0"] = {}
    state["players"]["100"]["credits"] = 2
    text = local_dialogue(state, "Can you heal me?", "Curse", 100)
    assert "don't have enough" in text and "`?cyberfavor Curse`" not in text
