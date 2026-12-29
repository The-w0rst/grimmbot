"""Persistent, deterministic rules for Neon Goon City.

AI may narrate results but never changes the authoritative game state.
"""
from contextlib import closing
from pathlib import Path
import json
import random
import sqlite3
import uuid
from src.campaign_retention import migrate_retention, prune_audit, prune_scope
from src.campaign_loot import award_chapter_gear
from src.campaign_boss_finish import boss_defeat
from src.campaign_trade import offer_equipment_trade, resolve_equipment_trade
from src.campaign_consumables import CONSUMABLES, SABOTAGE_ITEMS, sabotage_state
from src.campaign_side_events import EVENTS, HOSTS, current_event, offer_text
from src.character_bonds import CharacterBonds

from src.campaign_progression import (
    GEAR, SLOTS, DEFAULT_LOOT, ROUTES, VILLAINS, BOSSES, CHAPTER_COLLECTIBLES,
    new_equipment, gear_effects, new_villains, selected_route, villain_id, ending_for, equipment_summary,
    charge_remaining, charge_summary, RECHARGE_PRICE, gear_allowed,
)

from src.campaign_tactics import STYLES, pattern_for, style_for, tactics_lines

DB_PATH = Path(__file__).resolve().parents[1] / "config" / "campaigns.sqlite3"
MAX_PARTY = 6
MAX_JOURNAL = 24
DIFFICULTIES = ("easy", "medium", "hard")
CAMPAIGN_LENGTHS = {"short": 1, "medium": 2, "long": 3}
START_USAGE = "Choose ?cyberstart [easy|medium|hard] [short|medium|long]."


def configured_progress_goal(difficulty, length):
    """New campaigns retain five chapters; Hard adds one milestone per chapter."""
    return CAMPAIGN_LENGTHS[length] + int(difficulty == "hard")


def progress_goal(state):
    """Use the saved target; legacy campaigns historically had exactly two points."""
    return state.get("progress_goal", 2)


def progress_summary(state):
    return f"{state['progress']}/{progress_goal(state)}"


def length_summary(state):
    length = state.get("length", "medium").title()
    goal = progress_goal(state)
    return f"Length: {length} ({goal} progress point{'s' if goal != 1 else ''} per chapter)"


def is_final_progress_point(state):
    return state["progress"] == progress_goal(state) - 1


def _start_settings(state, args):
    """Apply explicitly supplied options only; no options means resume unchanged."""
    if len(args) > 2:
        raise CampaignError(START_USAGE)
    difficulty = str(args[0]).strip().casefold() if args and args[0] else ""
    length = str(args[1]).strip().casefold() if len(args) > 1 and args[1] else ""
    # 'short' and 'long' are unambiguous by themselves; 'medium' alone is difficulty.
    if difficulty in {"short", "long"} and not length:
        difficulty, length = "", difficulty
    if (difficulty and difficulty not in DIFFICULTIES) or (length and length not in CAMPAIGN_LENGTHS):
        raise CampaignError(START_USAGE)
    if not difficulty and not length:
        return
    mode = difficulty or state["difficulty"]
    pacing = length or state["length"]
    locked = state["players"] or state["chapter"] or state["progress"] or state["encounter"]
    if locked:
        if (mode, pacing) != (state["difficulty"], state["length"]):
            raise CampaignError("Difficulty and length are locked once characters join. Resume with ?cyberstart.")
        # A pre-upgrade Hard campaign preserves its original two-point goal even
        # when the player explicitly repeats the same settings.
        return
    state["difficulty"] = mode
    state["length"] = pacing
    state["progress_goal"] = configured_progress_goal(mode, pacing)


LEGACY_TEST_MARK = "TEST MODE — cheat-assisted campaign."
TEST_MARK = "CHEAT MODE — cheat-assisted campaign."
CHAMPION_OWNER_UNASSIGNED = "server_owner"
BOND_FAVOR_THRESHOLD = 35
TEST_ACTIONS = {"enable", "next", "gear", "restore", "credits", "xp", "finish"}
_ANY_CAMPAIGN = object()
_PRIVATE_TEST_JOURNAL_ENTRY = "The owner made a private test-mode adjustment."


def difficulty_modifiers(state, override=None):
    """Modifiers scale gently with chapters; medium preserves legacy combat."""
    mode = override or state.get("difficulty", "medium")
    chapter = state["chapter"]
    if mode == "easy":
        return -2, -2 - chapter // 2, -1
    if mode == "hard":
        return 1, 1 + chapter // 2, 0
    return 0, 0, 0


SKILLS = ("combat", "tech", "stealth", "talk", "medicine")
CLASSES = {
    "solo": {"combat": 4, "tech": 0, "stealth": 1, "talk": 1, "medicine": 0},
    "netrunner": {"combat": 1, "tech": 4, "stealth": 2, "talk": 0, "medicine": 0},
    "ghost": {"combat": 2, "tech": 1, "stealth": 4, "talk": 0, "medicine": 0},
    "face": {"combat": 1, "tech": 1, "stealth": 0, "talk": 4, "medicine": 1},
    "medic": {"combat": 1, "tech": 1, "stealth": 0, "talk": 1, "medicine": 4},
    "tech": {"combat": 1, "tech": 4, "stealth": 0, "talk": 0, "medicine": 2},
}

ATTRIBUTES = {
    "solo": (2, 3, 1),
    "netrunner": (2, 2, 3),
    "ghost": (3, 3, 1),
    "face": (2, 2, 2),
    "medic": (1, 2, 3),
    "tech": (1, 2, 3),
}


def attributes(player):
    """Class attributes plus one owned cyberware bonus; values stay bounded."""
    values = dict(zip(("speed", "reflex", "intelligence"), ATTRIBUTES[player["class"].casefold()]))
    for slot in SLOTS:
        item = player.get("equipment", {}).get(slot)
        gear = GEAR.get(item)
        if (gear and gear.slot == slot and player["inventory"].get(item, 0)
                and gear_allowed(player, item, gear)):
            for key, bonus in gear.attributes:
                values[key] = max(0, min(5, values[key] + bonus))
    return values


def attribute_summary(player):
    return " | ".join(f"{key.title()}: {value}" for key, value in attributes(player).items())


def initiative_order(state):
    encounter = state.get("encounter") or {}
    return [entry["member"] for entry in encounter.get("initiative", [])] or active(state)


def initiative_summary(state):
    records = (state.get("encounter") or {}).get("initiative", [])
    if not records:
        return ""
    return "Initiative: " + " → ".join(
        f"<@{row['member']}> {row['roll']}+{row['bonus']}={row['total']}" for row in records
    )


def roll_initiative(state, rng):
    # Roll once per encounter. Paused players keep their original place.
    order = active(state)
    if len(order) < 2:
        return []
    if state["turn"] in order:
        offset = order.index(state["turn"])
        order = order[offset:] + order[:offset]
    rows = []
    for member in order:
        stats = attributes(state["players"][member])
        roll = rng.randint(1, 20)
        bonus = min(8, stats["speed"] + stats["reflex"])
        rows.append({"member": member, "roll": roll, "bonus": bonus, "total": roll + bonus,
                     "reflex": stats["reflex"]})
    return sorted(rows, key=lambda row: (-row["total"], -row["reflex"]))


ALIASES = {"fighter": "solo", "warrior": "solo", "hacker": "netrunner", "rogue": "ghost",
           "bard": "face", "cleric": "medic", "engineer": "tech", "runner": "solo"}
QUESTS = (
    ("The Midnight Blackout", "Market District", "Find the missing street-grid relay.", "malfunctioning sentinel", 11),
    ("Ghosts on the Wire", "Undercity", "Recover a courier's encrypted memory shard.", "rogue security drone", 12),
    ("The Last Encore", "Neon Theater", "Free the trapped holographic performers.", "phantom automaton", 13),
    ("The Sushi Signal", "Harbor", "Help Curse trace the mysterious signal beneath the docks.", "salvage mech", 14),
    ("The City Beneath", "Forgotten Metro", "Choose the city's future and restore the network.", "corporate guardian", 15),
)


class CampaignError(ValueError):
    """A safe user-facing rule error."""


def _clean(value, limit):
    return " ".join(str(value).split())[:limit]


def _new():
    return {"version": 3, "difficulty": "medium", "length": "medium", "progress_goal": 2,
            "revision": 0, "players": {}, "chapter": 0, "progress": 0,
            "encounter": None, "turn": None, "journal": [], "rested": False, "scene": "",
            "wins": 0, "losses": 0, "routes": {}, "route_locks": [], "villains": new_villains(), "ending": None,
            "campaign_id": uuid.uuid4().hex, "reward_outbox": [], "chapter_contributors": {}, "companion_favors": {},
            "champion_role_id": None, "champion_awards": {}, "champion_unassigned": {},
            "cheat_assisted": False, "side_events": {}}


def _upgrade(state):
    """Upgrade old saved sheets in place without changing rolls, HP or inventory."""
    state["version"] = 3
    state.setdefault("difficulty", "medium")
    state.setdefault("length", "medium")
    # Every previously saved campaign, including Hard, used two milestones.
    # Preserve that exact pacing, progress and any encounter's saved HP/DC/boss.
    state.setdefault("progress_goal", 2)
    state.setdefault("routes", {})
    state.setdefault("route_locks", [])
    if (state["progress"] or state["encounter"]) and state["chapter"] not in state["route_locks"]:
        state["route_locks"].append(state["chapter"])
    state.setdefault("villains", new_villains())
    state.setdefault("ending", None)
    state.setdefault("campaign_id", None)
    state.setdefault("reward_outbox", [])
    state.setdefault("chapter_contributors", {})
    state.setdefault("companion_favors", {})
    state.setdefault("side_events", {})
    state.setdefault("champion_role_id", None)
    state.setdefault("champion_awards", {})
    # Existing False/True award values remain pending/delivered. Only a
    # separately recorded, terminal owner disposition may settle a pending role.
    state.setdefault("champion_unassigned", {})
    state.setdefault("cheat_assisted", False)
    # Old releases publicly journaled private adjustments; retain only the
    # separate durable owner audit history for those adjustments.
    journal = []
    for line in state.get("journal", []):
        if line == _PRIVATE_TEST_JOURNAL_ENTRY or TEST_MARK in line or LEGACY_TEST_MARK in line:
            continue
        for mode in DIFFICULTIES:
            prefix = f"Test override: {mode.title()} for this encounter only. "
            if line.startswith(prefix):
                line = line.removeprefix(prefix)
                break
        journal.append(line)
    state["journal"] = journal[-MAX_JOURNAL:]
    for player in state["players"].values():
        player.setdefault("equipment", new_equipment())
        player["equipment"].setdefault("cyberware", None)
        player.setdefault("charges", {})
        player.setdefault("grimm_guard_chapter", None)
        player.setdefault("grimm_guard_bonus", 2)
    return state


def pending_champion_members(state):
    """Retain earned-but-undelivered awards; skip only the settled owner exception."""
    unassigned = state.get("champion_unassigned", {})
    return tuple(member for member, delivered in state.get("champion_awards", {}).items()
                 if not delivered and unassigned.get(member) != CHAMPION_OWNER_UNASSIGNED)


def champion_award_status(state, member_id, role_enabled):
    member = str(member_id)
    earned = state.get("champion_awards", {}).get(member)
    if earned is True:
        return "delivered"
    if earned is False:
        if state.get("champion_unassigned", {}).get(member) == CHAMPION_OWNER_UNASSIGNED:
            return "earned and recorded, no automatic role assignment (server owner)"
        return "earned, pending role delivery" if role_enabled else "earned, role delivery disabled"
    return "not earned"


def _log(state, message):
    state["journal"] = (state["journal"] + [_clean(message, 350)])[-MAX_JOURNAL:]


def quest(state):
    if state["chapter"] >= len(QUESTS):
        return None
    chapter = QUESTS[state["chapter"]]
    route = selected_route(state)
    dc = chapter[4] + difficulty_modifiers(state)[0]
    return (chapter[0], chapter[1], route.objective, route.foe, dc + route.dc_delta) if route else (*chapter[:4], dc)


def active(state):
    return [key for key, player in state["players"].items() if player["active"]]


def participating(state):
    return [key for key in active(state) if not state["players"][key].get("paused", False)]


def ready(state):
    return [key for key in participating(state) if state["players"][key]["hp"] > 0]


def _player(state, user, allow_paused=False):
    player = state["players"].get(str(user))
    if not player or not player["active"]:
        raise CampaignError("Create a character first with ?cybercreate <class> <background>.")
    if player.get("paused", False) and not allow_paused:
        raise CampaignError("Your character is paused. Use ?cyberresume to return to the party.")
    return player


def _require_quest(state):
    chapter = quest(state)
    if not chapter:
        raise CampaignError("The campaign is complete! Check ?cyberjournal; a manager can start anew with ?cybernew medium medium CONFIRM.")
    return chapter


def _require_turn(state, user):
    player = _player(state, user)
    if player["hp"] <= 0:
        raise CampaignError("You're down. Use a medkit or rest when combat is over.")
    allowed = [key for key in initiative_order(state) if key in ready(state)]
    if state["turn"] not in allowed:
        state["turn"] = allowed[0]
    if state["turn"] != str(user):
        other = state["players"][state["turn"]]["class"]
        raise CampaignError(f"It's the {other}'s turn. Use ?cyberparty to see the turn order.")
    return player


def _advance(state, user):
    order = initiative_order(state)
    candidates = ready(state)
    if not candidates:
        state["turn"] = None
        return
    offset = order.index(str(user)) if str(user) in order else -1
    state["turn"] = next(order[(offset + step) % len(order)] for step in range(1, len(order) + 1)
                         if order[(offset + step) % len(order)] in candidates)


def _reward(state, xp, credits):
    for key in participating(state):
        p = state["players"][key]
        p["xp"] += xp
        p["credits"] += credits
        old = p["level"]
        p["level"] = 1 + p["xp"] // 30
        if p["level"] > old:
            p["max_hp"] += 3 * (p["level"] - old)
            p["hp"] = min(p["max_hp"], p["hp"] + 3 * (p["level"] - old))


def _contribute(foe, user):
    """Capture actual combat actions for both ordinary encounters and bosses."""
    contributors = foe.setdefault("contributors", [])
    if user not in contributors:
        contributors.append(user)


def _queue_reward(state, member, event, item, rarity):
    """Keep delivered rows as an idempotency record independent of collection trades."""
    queued = state["reward_outbox"]
    if any(row["event_id"] == event and row["member_id"] == member for row in queued):
        return False
    queued.append({"event_id": event, "member_id": member, "item": item, "rarity": rarity, "delivered": False})
    return True


def _eligible_contributors(state, contributors):
    return [member for member in participating(state) if member in contributors]


def _record_chapter_contributors(state, contributors):
    chapter = state["chapter_contributors"].setdefault(str(state["chapter"]), [])
    for member in _eligible_contributors(state, contributors):
        if member not in chapter:
            chapter.append(member)


def _queue_chapter_collectible(state, key, contributors):
    """Queue the actual chapter milestone once for each eligible participant."""
    item = CHAPTER_COLLECTIBLES[state["chapter"]][key]
    event = f"campaign:{state['campaign_id']}:chapter:{state['chapter'] + 1}:{key}"
    count = sum(
        _queue_reward(state, member, event, item.name, item.rarity)
        for member in _eligible_contributors(state, contributors)
    )
    return f" Collection souvenir queued: {item.name} ({count} player(s))." if count else ""


def _queue_boss_rewards(state, foe, finisher):
    """Queue collectible rewards inside the same atomic victory commit."""
    if not foe.get("boss"):
        return ""
    boss, party_item, finisher_item = BOSSES[state["chapter"]]
    eligible = _eligible_contributors(state, foe["contributors"])
    prefix = f"campaign:{state['campaign_id']}:boss:{state['chapter'] + 1}"
    # Preserve original boss trophy IDs and names for existing saves.
    for member in eligible:
        _queue_reward(state, member, prefix + ":party", party_item, "rare")
    if finisher in eligible:
        _queue_reward(state, finisher, prefix + ":finisher", finisher_item, "legendary")
    if state["chapter"] == 4:
        for member in eligible:
            state.setdefault("champion_awards", {}).setdefault(member, False)
    return (f" **Boss defeated: {boss}!** Collection rewards queued: {party_item} for {len(eligible)} contributing player(s); "
            f"{finisher_item} for the finisher ({state['players'][finisher]['class']})."
            + (" Neon Champion title earned by the contributing party." if state["chapter"] == 4 else ""))


def _progress(state, loot_rng=None):
    state["progress"] += 1
    if state["progress"] < progress_goal(state):
        result = f"Quest progress: {progress_summary(state)}."
        if state["progress"] >= 2:
            contributors = state["chapter_contributors"].get(str(state["chapter"]), [])
            loot = award_chapter_gear(state, _eligible_contributors(state, contributors), GEAR,
                                      loot_rng or random.SystemRandom(), milestone=state["progress"])
            if loot:
                result += "\nPersonal loot:\n" + loot
        return result
    completed = quest(state)[0]
    route = selected_route(state)
    contributors = state["chapter_contributors"].get(str(state["chapter"]), [])
    collection = _queue_chapter_collectible(state, "route", contributors) if route else ""
    gear_loot = award_chapter_gear(state, _eligible_contributors(state, contributors), GEAR, loot_rng or random.SystemRandom())
    if gear_loot:
        collection += "\nPersonal loot:\n" + gear_loot
    loot = route.loot if route else DEFAULT_LOOT[state["chapter"]]
    credits = 15 + (route.extra_credits if route else 0)
    _reward(state, 20, credits)
    for key in participating(state):
        p = state["players"][key]
        p["inventory"]["medkit"] = min(5, p["inventory"].get("medkit", 0) + 1)
        p["inventory"][loot] = 1  # Unique gear, never stack or farm a duplicate.
    state["chapter"] += 1
    state["progress"] = 0
    state["scene"] = ""
    state["rested"] = False
    reward = (f"Quest progress: {progress_goal(state)}/{progress_goal(state)}. "
              f"+20 XP, +{credits} credits, a medkit (cap five) and {GEAR[loot].label} (if not owned) each.")
    if not quest(state):
        state["ending"] = ending_for(state)
        return f"**{completed} complete!** {reward} {state['ending']} Campaign finished." + collection
    return f"**{completed} complete!** {reward} Next: {quest(state)[0]}." + collection


def describe(state):
    chapter = quest(state)
    objective = (f"{chapter[0]} — {chapter[1]}: {chapter[2]} ({progress_summary(state)})"
                 if chapter else "All five chapters completed. " + (state.get("ending") or ""))
    party = "; ".join(
        f"{p['class']} Lv{p['level']} HP {p['hp']}/{p['max_hp']}" + (" (paused)" if p.get("paused", False) else "")
        for p in state["players"].values() if p["active"]
    ) or "No players yet"
    route = selected_route(state)
    if route:
        objective += f" | Route: {route.label}"
    enemy = state["encounter"]
    combat = f" | Foe: {enemy['name']} ({enemy['hp']}/{enemy['max_hp']} HP)" if enemy else ""
    if enemy:
        telegraph = pattern_for(state["chapter"], enemy.get("boss", False), enemy.get("exchange", 0))
        combat += f" | Next: {telegraph.label}"
    if enemy and enemy.get("villain") in VILLAINS:
        combat += f" ({VILLAINS[enemy['villain']][0]} returns)"
    return (f"Difficulty: {state.get('difficulty', 'medium').title()} | {length_summary(state)} | {objective}\nParty: {party}{combat}\n"
            f"Victories: {state['wins']} | Retreats: {state['losses']}")


def finale_bonus(state, player, boss):
    if state["chapter"] != 4 or not boss:
        return 0
    for slot in ("weapon", "cyberware"):
        item = player.get("equipment", {}).get(slot)
        gear = GEAR.get(item)
        if (gear and gear.bonded and gear.slot == slot and player["inventory"].get(item, 0)
                and gear_allowed(player, item, gear)):
            return 2
    return 0


def next_encounter_modifiers(state):
    """Return encounter DC delta, absolute HP adjustment and retaliation adjustment."""
    override = state.get("next_test_difficulty") if state.get("cheat_assisted") else None
    normal_dc, _, _ = difficulty_modifiers(state)
    dc, hp, retaliation = difficulty_modifiers(state, override)
    return dc - normal_dc, hp, retaliation, override


def tactics_preview(state, user):
    """Read-only personalized odds, including the next saved enemy telegraph."""
    player = _player(state, user)
    chapter = _require_quest(state)
    foe = state["encounter"]
    boss = foe.get("boss", False) if foe else is_final_progress_point(state)
    delta, _, next_retaliation, _ = next_encounter_modifiers(state)
    dc = foe.get("dc", chapter[4]) if foe else (
        chapter[4] + min(2, state["villains"][villain_id(state)]["defeats"]) + int(boss) + delta
    )
    if not foe and state.get("private_sabotage", {}).get("npc") == {"chapter": state["chapter"], "item": "glitch_chip"}:
        dc -= 1
    retaliation = (foe.get("test_retaliation", difficulty_modifiers(state)[2]) if foe else next_retaliation)
    skill_bonus, damage, guard = gear_effects(player, "combat")
    route = selected_route(state)
    bonus = (CLASSES[player["class"].casefold()]["combat"] + player["level"] - 1 + skill_bonus
             + (2 if route and route.favored == "combat" else 0))
    relic = finale_bonus(state, player, boss)
    stage = ("Current encounter: " if foe else "Next fight: ") + ("chapter boss" if boss else "ordinary proxy")
    return (f"{length_summary(state)} | Chapter progress: {progress_summary(state)} | {stage}\n"
            + tactics_lines(state["chapter"], boss, foe.get("exchange", 0) if foe else 0,
                            dc, bonus + relic, damage + relic, guard, retaliation=retaliation,
                            reflex_guard=int(attributes(player)["reflex"] >= 4)) + "\n" + charge_summary(player))


def context_summary(state):
    """Only concise in-game state; never Discord message history or account IDs."""
    if state is None:
        return "No saved scene yet."
    gear = "; ".join(f"{p['class']}: {equipment_summary(p)}" for p in state["players"].values() if p["active"])
    rivals = ", ".join(f"{VILLAINS[key][0]}: {record['defeats']} defeats"
                       for key, record in state.get("villains", {}).items())
    return (describe(state) + "\nGear: " + gear[:340] + "\nRivals: " + rivals + "\nScene: " + state.get("scene", "")[:350] +
            "\nRecent events:\n" + "\n".join(state.get("journal", [])[-6:]))[:1800]


class CampaignStore:
    def __init__(self, path=None, rng=None, loot_rng=None, bond_store=None):
        self.path = Path(path or DB_PATH)
        self.rng = rng or random.SystemRandom()
        self.loot_rng = loot_rng or random.SystemRandom()
        self.bond_store = bond_store

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=10)
        conn.execute("CREATE TABLE IF NOT EXISTS campaigns (guild TEXT, channel TEXT, data TEXT NOT NULL, PRIMARY KEY(guild, channel))")
        conn.commit()
        try:
            migrate_retention(conn)
        except BaseException:
            conn.close()
            raise
        return conn

    def load(self, guild, channel):
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT data FROM campaigns WHERE guild=? AND channel=?",
                               (str(guild), str(channel))).fetchone()
        return _upgrade(json.loads(row[0])) if row else None

    def _save(self, conn, guild, channel, state):
        conn.execute("INSERT INTO campaigns(guild,channel,data) VALUES(?,?,?) "
                     "ON CONFLICT(guild,channel) DO UPDATE SET data=excluded.data",
                     (str(guild), str(channel), json.dumps(state, ensure_ascii=False)))

    @staticmethod
    def _checkpoint(conn, guild, channel, campaign_id, revision, chapter, data):
        """Write a private bounded previous-state snapshot in the turn transaction."""
        conn.execute("""CREATE TABLE IF NOT EXISTS campaign_checkpoints (
            guild TEXT NOT NULL, channel TEXT NOT NULL, campaign_id TEXT NOT NULL,
            revision INTEGER NOT NULL, chapter INTEGER NOT NULL, data TEXT NOT NULL,
            PRIMARY KEY(guild,channel,campaign_id,revision))""")
        key = (str(guild), str(channel), campaign_id)
        conn.execute("INSERT OR IGNORE INTO campaign_checkpoints VALUES(?,?,?,?,?,?)",
                     (*key, revision, chapter, data))
        # A new checkpoint supersedes the previous full recovery snapshot.
        prune_scope(conn, guild, channel, "checkpoint")

    def apply(self, guild, channel, user, action, *args, expected_campaign_id=_ANY_CAMPAIGN, expected_revision=None):
        """Read, validate and save the whole turn atomically under a write lock."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT data FROM campaigns WHERE guild=? AND channel=?",
                               (str(guild), str(channel))).fetchone()
            state = _upgrade(json.loads(row[0])) if row else None
            if expected_campaign_id is not _ANY_CAMPAIGN:
                if state is None or state["campaign_id"] != expected_campaign_id or (quest(state) is None and action != "championconfig"):
                    raise CampaignError("That campaign is no longer active. Reopen the private campaign menu.")
            if expected_revision is not None and (state is None or state["revision"] != expected_revision):
                raise CampaignError("The campaign changed; reopen your private menu and retry.")
            if state is None:
                if action not in {"start", "create", "test"}:
                    raise CampaignError("Start with ?cyberstart and create your character.")
                state = _new()
            if state["campaign_id"] is None:
                state["campaign_id"] = uuid.uuid4().hex
            # Only an explicit request uses relationship data. Ordinary play never reads it.
            bonded = action in {"favor", "buy"} and len(args) == 2 and args[1] == "bonded"
            if bonded:
                persona = str(args[0]).casefold() if action == "favor" else "bloom"
                if persona not in {"grimm", "bloom", "curse"}:
                    raise CampaignError("Choose Grimm, Bloom or Curse.")
                bonds = self.bond_store
                if bonds is None:
                    path = self.path.with_name("character_bonds.sqlite3")
                    if not path.exists():
                        raise CampaignError("This optional favor needs a trusted character bond (35 affinity).")
                    bonds = CharacterBonds(path)
                profile = bonds.get(guild, user, persona)
                if not profile or profile.affinity < BOND_FAVOR_THRESHOLD:
                    raise CampaignError("This optional favor needs a trusted character bond (35 affinity).")
            previous_chapter, previous_revision = state["chapter"], state["revision"]
            # Serialize only turns capable of advancing a chapter (including the private boss finish).
            backup = (json.dumps(state, ensure_ascii=False)
                      if row is not None and (action in {"fight", "act"} or action == "test" and args[0] == "finish")
                      else None)
            result = (self._action(state, str(user), action, *args, bonded=True) if bonded
                      else self._action(state, str(user), action, *args))
            if backup is not None and state["chapter"] != previous_chapter:
                self._checkpoint(conn, guild, channel, state["campaign_id"], previous_revision, previous_chapter, backup)
            state["revision"] += 1
            # No public breadcrumb for owner-only adjustments. The audit below
            # still records the exact validated action atomically with the save.
            if (action not in {"test", "secretbuy", "secretpvp", "secretsabotage", "sideeventoffer", "sideeventdecline"}
                    or (action == "test" and args[0] == "finish")):
                _log(state, result)
            self._save(conn, guild, channel, state)
            if action == "test":
                conn.execute("""CREATE TABLE IF NOT EXISTS campaign_test_audit (
                    guild TEXT NOT NULL, channel TEXT NOT NULL, campaign_id TEXT NOT NULL,
                    actor TEXT NOT NULL, operation TEXT NOT NULL, value TEXT NOT NULL,
                    revision INTEGER NOT NULL, recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
                conn.execute("INSERT INTO campaign_test_audit (guild,channel,campaign_id,actor,operation,value,revision) "
                             "VALUES (?,?,?,?,?,?,?)", (str(guild), str(channel), state["campaign_id"], str(user),
                                                        args[0], str(args[1]), state["revision"]))
                prune_audit(conn, guild, channel)
            return result, state

    def remember(self, guild, channel, revision, line):
        """Store bounded narrative only if it belongs to the current turn."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT data FROM campaigns WHERE guild=? AND channel=?",
                               (str(guild), str(channel))).fetchone()
            if not row:
                return False
            state = _upgrade(json.loads(row[0]))
            if state["revision"] != revision:
                return False
            _log(state, "Narration: " + _clean(line, 280))
            state["revision"] += 1
            self._save(conn, guild, channel, state)
            return True

    def acknowledge_award(self, guild, channel, event_id, member_id):
        """Mark delivery in the latest state without changing the gameplay revision."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT data FROM campaigns WHERE guild=? AND channel=?",
                               (str(guild), str(channel))).fetchone()
            if not row:
                return False
            state = _upgrade(json.loads(row[0]))
            for reward in state["reward_outbox"]:
                if reward["event_id"] == event_id and reward["member_id"] == str(member_id):
                    if reward["delivered"]:
                        return False
                    reward["delivered"] = True
                    self._save(conn, guild, channel, state)
                    return True
            return False

    def _settle_champion(self, guild, channel, member_id, role_id, campaign_id, *, owner_unassigned=False):
        """Settle only this campaign's queued award under the still-configured role."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT data FROM campaigns WHERE guild=? AND channel=?",
                               (str(guild), str(channel))).fetchone()
            if not row:
                return False
            state = _upgrade(json.loads(row[0]))
            member = str(member_id)
            if (not role_id or (campaign_id is not None and state["campaign_id"] != campaign_id)
                    or state["champion_role_id"] != role_id
                    or state["champion_awards"].get(member) is not False
                    or member not in pending_champion_members(state)):
                return False
            if owner_unassigned:
                # Keep the award as earned but never claim Discord delivered it.
                state["champion_unassigned"][member] = CHAMPION_OWNER_UNASSIGNED
            else:
                state["champion_awards"][member] = True
            self._save(conn, guild, channel, state)
            return True

    def acknowledge_champion(self, guild, channel, member_id, role_id, campaign_id=None):
        """Acknowledge a verified role delivery; never rewrite a settled owner award."""
        return self._settle_champion(guild, channel, member_id, role_id, campaign_id)

    def settle_owner_champion(self, guild, channel, member_id, role_id, campaign_id):
        """Record the earned title without a role after the Discord owner check."""
        if not campaign_id:
            return False
        return self._settle_champion(guild, channel, member_id, role_id, campaign_id,
                                     owner_unassigned=True)

    def _test(self, state, user, operation, value):
        if operation not in TEST_ACTIONS:
            raise CampaignError("Unknown cheat action.")
        if operation == "enable":
            if value != "CONFIRM":
                raise CampaignError("Use the private Curse cheat command with enable CONFIRM to permanently mark this campaign.")
            if state.get("cheat_assisted"):
                raise CampaignError("This save is already permanently marked as cheat mode.")
            state["cheat_assisted"] = True
            return TEST_MARK + " This mark cannot be removed in place."
        if not state.get("cheat_assisted"):
            raise CampaignError("Enable cheat mode explicitly before using cheats.")
        if operation == "next":
            mode = value.casefold()
            if mode not in (*DIFFICULTIES, "normal"):
                raise CampaignError("Choose easy, medium, hard or normal (clear override).")
            _require_quest(state)
            if state["encounter"]:
                raise CampaignError("Finish the current encounter before configuring the next one.")
            state["next_test_difficulty"] = None if mode == "normal" else mode
            return ("Next encounter returns to campaign difficulty." if mode == "normal"
                    else f"Next encounter uses {mode.title()} difficulty; one encounter only.")
        if operation == "finish":
            # A DM selection is bound to the exact saved revision, not merely
            # the campaign ID; never finish a different encounter after a race.
            if value != str(state["revision"]):
                raise CampaignError("The encounter changed. Reopen the private cheat menu and try again.")
            _require_quest(state)
            foe = state["encounter"]
            if (not foe or not foe.get("boss") or foe["hp"] <= 0
                    or not is_final_progress_point(state) or foe["name"] != BOSSES[state["chapter"]][0]):
                raise CampaignError("Finish requires a current active boss encounter.")
            if state["turn"] != user:
                raise CampaignError("Finish can only be used on your current turn.")
            _require_turn(state, user)
            _contribute(foe, user)
            foe["hp"] = 0
            result = boss_defeat(self.rng) + " " + self._victory(state, foe, user)
            _advance(state, user)
            return result
        player = _player(state, user)
        if state["encounter"] and operation != "restore":
            raise CampaignError("Grant gear, credits or XP outside combat.")
        if operation == "gear":
            item = value.casefold()
            gear = GEAR.get(item)
            if not gear:
                raise CampaignError("Unknown equipment key. Use ?cybershop or ?cybergear <class> [page].")
            if player["inventory"].get(item):
                raise CampaignError("You already own that equipment.")
            player["inventory"][item] = 1
            if gear.allowed_class and gear.allowed_class != player["class"].casefold():
                player.setdefault("test_gear_overrides", []).append(item)
            return f"Cheat equipment granted: {gear.label}. Equip via ?cyberequip {item} outside combat."
        if operation == "restore":
            if value:
                raise CampaignError("Use the private Curse cheat command with restore and no value.")
            player["hp"] = player["max_hp"]
            for item, gear in GEAR.items():
                if gear.capacity and player["inventory"].get(item, 0):
                    player.setdefault("charges", {})[item] = gear.capacity
            if state["turn"] not in ready(state):
                state["turn"] = next(iter(ready(state)), None)
            return "Cheat restoration: your HP and rechargeable gear are full; no turn spent."
        cap = 1000 if operation == "credits" else 300
        if not value.isdecimal() or len(value) > 4 or not 1 <= int(value) <= cap:
            raise CampaignError(f"Choose a number from 1 to {cap}.")
        amount = int(value)
        if player[operation] + amount > cap:
            raise CampaignError(f"Cheat {operation} cannot exceed {cap} total.")
        player[operation] += amount
        if operation == "xp":
            old = player["level"]
            player["level"] = 1 + player["xp"] // 30
            increase = 3 * (player["level"] - old)
            player["max_hp"] += increase
            player["hp"] = min(player["max_hp"], player["hp"] + increase)
        return f"Cheat {operation} added: {amount}. Total {player[operation]}."

    def _secret(self, state, user, action, *args):
        chapter = _require_quest(state)
        flags = sabotage_state(state)
        if action == "secretpvp":
            option = args[0]
            if option not in {"on", "off"}:
                raise CampaignError("Choose ?cybersecret pvp on or off.")
            player = _player(state, user, allow_paused=option == "off")
            if option == "on" and player["hp"] <= 0:
                raise CampaignError("Recover HP before opting in.")
            flags["consent"][user] = option == "on"
            if option == "off":
                flags["pending"].pop(user, None)
                for target, pending in list(flags["pending"].items()):
                    if pending.get("source") == user:
                        flags["pending"].pop(target)
            return f"Fictional party sabotage consent {'enabled' if option == 'on' else 'disabled'} for this campaign."
        player = _player(state, user)
        if player["hp"] <= 0:
            raise CampaignError("Only conscious campaign characters can use private actions.")
        if state["encounter"] and not (action == "secretsabotage" and args[0] == "glitch_brick"):
            raise CampaignError("Private purchases and targeted sabotage are available outside combat.")
        if action == "secretbuy":
            key = args[0]
            if key not in SABOTAGE_ITEMS:
                raise CampaignError("Choose glitch_chip, flame_patch or glitch_brick.")
            return self._action(state, user, "buy", key, True)
        item, target = args
        if item not in SABOTAGE_ITEMS:
            raise CampaignError("Choose glitch_chip, flame_patch or glitch_brick.")
        if player["inventory"].get(item, 0) < 1:
            raise CampaignError("You do not have that item. Use ?cybersecret buy <item>.")
        phase = state["chapter"]
        if flags["used"].get(user) == phase:
            raise CampaignError("You have already attempted one secret action this chapter.")
        if item == "glitch_brick":
            if target != "party":
                raise CampaignError("Use glitch_brick with party as the target.")
            _require_turn(state, user)
            roster = active(state)
            if len(roster) > 1 and not all(flags["consent"].get(member) for member in roster):
                raise CampaignError("Every party character must opt in before a Glitch Brick can affect the group.")
            if flags.get("brick", {}).get("chapter") == phase:
                raise CampaignError("The party has already had a Glitch Brick disruption this chapter.")
            flags["brick"] = {"chapter": phase, "pending": True}
            result = "A one-move fictional group disruption is queued."
        elif target == "npc":
            _require_turn(state, user)
            if flags["npc"].get("chapter") == phase:
                raise CampaignError("This chapter's NPC has already been targeted.")
            if phase not in state["route_locks"]:
                state["route_locks"].append(phase)
            roll = self.rng.randint(1, 20)
            route = selected_route(state)
            bonus = (CLASSES[player["class"].casefold()]["stealth"] + player["level"] - 1
                     + gear_effects(player, "stealth")[0] + (2 if route and route.favored == "stealth" else 0))
            success = roll == 20 or (roll != 1 and roll + bonus >= chapter[4])
            flags["npc"] = {"chapter": phase, "item": item if success else None}
            result = f"Secret fictional NPC check: d20 {roll}+{bonus} vs DC {chapter[4]}: " + ("success." if success else "setback.")
            _advance(state, user)
        else:
            target_player = _player(state, target)
            if target == user or target_player["hp"] <= 0:
                raise CampaignError("Choose a different conscious party character.")
            if not flags["consent"].get(user) or not flags["consent"].get(target):
                raise CampaignError("Both party characters must opt into fictional sabotage privately.")
            if flags["targeted"].get(target) == phase:
                raise CampaignError("That character has already been targeted this chapter.")
            flags["targeted"][target] = phase
            flags["pending"][target] = {"chapter": phase, "item": item, "source": user}
            result = "Secret fictional party effect queued for their next attack or skill check."
        player["inventory"][item] -= 1
        flags["used"][user] = phase
        return result + " One item consumed."

    @staticmethod
    def _trigger_brick(state):
        flags = state.get("private_sabotage", {})
        brick = flags.get("brick", {})
        if brick.get("chapter") != state["chapter"] or not brick.get("pending"):
            return False
        brick["pending"] = False
        roster = active(state)
        return len(roster) == 1 or all(flags["consent"].get(member) for member in roster)

    @staticmethod
    def _trigger_sabotage(state, user, player):
        flags = state.get("private_sabotage", {})
        pending = flags.get("pending", {}).pop(user, None)
        if (not pending or pending["chapter"] != state["chapter"] or not flags["consent"].get(user)
                or not flags["consent"].get(pending.get("source"))):
            return 0, ""
        if pending["item"] == "glitch_chip":
            return -2, "Something went wrong: your aim faltered (-2 accuracy). "
        if pending["item"] == "flame_patch":
            damage = min(2, max(0, player["hp"] - 1))
            player["hp"] -= damage
            return 0, f"Something went wrong: a fictional flare singed your gear ({damage} HP lost). "
        return 0, ""

    def _victory(self, state, foe, user):
        """The single normal encounter-victory path, including all earned rewards."""
        state["wins"] += 1
        if foe.get("villain") in VILLAINS:
            state["villains"][foe["villain"]]["defeats"] += 1
        state["encounter"] = None
        _reward(state, 10, 5)
        _record_chapter_contributors(state, foe["contributors"])
        collection = _queue_chapter_collectible(state, "combat", foe["contributors"])
        collection += _queue_boss_rewards(state, foe, user)
        return "Victory! +10 XP and +5 credits each. " + _progress(state, self.loot_rng) + collection

    def _side_event(self, state, user, action, *args):
        """One durable, token-bound optional offer/choice per party and chapter."""
        _require_quest(state)
        player = _player(state, user)
        if state["encounter"]:
            raise CampaignError("Finish combat before starting or resolving an optional side encounter.")
        if player["hp"] <= 0:
            raise CampaignError("Recover HP before joining an optional side encounter.")
        row = current_event(state)
        if action == "sideeventoffer":
            host = str(args[0] if args else "random").casefold()
            if host not in HOSTS:
                raise CampaignError("Choose grimm, bloom, curse, squad or random.")
            if row is not None:
                raise CampaignError("The party already used this chapter's offer. Check ?cyberevent.")
            choices = [key for key, event in EVENTS.items() if host == "random" or event.host == host]
            history = {event["event"] for event in state["side_events"].values()}
            candidates = [key for key in choices if key not in history] or choices
            # Wandering World Boss is rare compared to ordinary side scenes.
            if len(candidates) > 1:
                candidates = [key for key in candidates for _ in range(1 if key == "wandering_world_boss" else 3)]
            key = candidates[self.rng.randint(0, len(candidates) - 1)]
            participants = ready(state) if EVENTS[key].host == "squad" else [user]
            row = {"event": key, "actor": user, "code": uuid.uuid4().hex[:10], "result": "pending",
                   "participants": participants, "responses": {}}
            state["side_events"][str(state["chapter"])] = row
            return offer_text(row)
        if (not row or row["result"] != "pending" or user not in row["participants"]
                or user in row["responses"] or str(args[0]).casefold() != row["code"]):
            raise CampaignError("No matching side encounter offer for you. Check ?cyberevent.")
        if action == "sideeventdecline":
            summary = self._close_event(state, row, user, {"answer": "declined", "success": False})
            return "Side encounter declined. Nothing spent." + summary
        answer = str(args[1]).upper()
        event = EVENTS[row["event"]]
        letters = "ABC"[:len(event.choices)]
        if answer not in letters:
            raise CampaignError("Choose " + ", ".join(letters) + " from the current offer.")
        option = event.choices[letters.index(answer)]
        # Party-size/difficulty scaling is gentle; the optional encounter does not advance combat or route.
        dc = max(7, min(18, 10 + state["chapter"] + (len(ready(state)) - 1) // 2 + difficulty_modifiers(state)[0]))
        bonus = min(8, CLASSES[player["class"].casefold()][option.skill] + player["level"] - 1
                    + gear_effects(player, option.skill)[0])
        roll = self.rng.randint(1, 20)
        success = roll == 20 or (roll != 1 and roll + bonus >= dc)
        summary = self._close_event(state, row, user, {"answer": answer, "success": success})
        result = f"{event.title}: {option.label}. {option.skill} d20 {roll}+{bonus} vs DC {dc}. "
        if not success:
            return result + "The trio laughs off the setback. No resources, route or quest progress lost." + summary
        result += option.success + " "
        reward = option.reward
        if reward == "credits":
            player["credits"] += 3
            result += "+3 campaign credits."
        elif reward == "heal":
            restored = min(3, player["max_hp"] - player["hp"])
            player["hp"] += restored
            result += f"Restored {restored} HP."
        else:
            item = {"patch": "repair_patch", "duck": "rubber_duck", "confetti": "neon_confetti"}[reward]
            if player["inventory"].get(item, 0) < CONSUMABLES[item].cap:
                player["inventory"][item] = player["inventory"].get(item, 0) + 1
                result += f"Received one {CONSUMABLES[item].label}."
            else:
                result += f"{CONSUMABLES[item].label.title()} inventory already at cap."
        if event.souvenir:
            event_id = f"campaign:{state['campaign_id']}:side:{state['chapter'] + 1}:{row['event']}"
            if _queue_reward(state, user, event_id, event.souvenir, "rare"):
                result += f" Collection souvenir queued: {event.souvenir}."
        return result + summary

    @staticmethod
    def _close_event(state, row, user, response):
        """Every group choice is explicit; normal play never waits for a response."""
        row["responses"][user] = response
        remaining = [member for member in row["participants"]
                     if member in ready(state) and member not in row["responses"]]
        if remaining:
            return f" {len(remaining)} available party member(s) may still choose or decline."
        row["result"] = "closed"
        if row["event"] == "family_feud":
            votes = {letter: sum(value["answer"] == letter for value in row["responses"].values())
                     for letter in "ABC"}
            winning = [key for key, value in votes.items() if value and value == max(votes.values())]
            if len(winning) == 1:
                return " Vote settled: " + ("Bloom’s flowers", "Grimm’s lights", "Curse’s sushi fountain")["ABC".index(winning[0])] + "!"
            return " The trio accepts the tie or abstention and agrees to a mixed display."
        return " This chapter’s side encounter is closed."

    def _action(self, state, user, action, *args, bonded=False):
        if action == "test":
            return self._test(state, user, *args)
        if action in {"sideeventoffer", "sideeventresolve", "sideeventdecline"}:
            return self._side_event(state, user, action, *args)
        if action in {"secretbuy", "secretpvp", "secretsabotage"}:
            return self._secret(state, user, action, *args)
        if action == "championconfig":
            # Only the owner-authorized Discord command calls this with validated role ID.
            state["champion_role_id"] = int(args[0]) if args and args[0] is not None else 0
            return ("Neon Champion cosmetic awards enabled." if state["champion_role_id"]
                    else "Neon Champion role awards disabled; existing earned titles are retained.")
        if action in {"geartrade", "gearaccept", "geardecline", "gearcancel"}:
            try:
                if action == "geartrade":
                    return offer_equipment_trade(state, user, str(args[0]), args[1], args[2])
                return resolve_equipment_trade(state, user, args[0], action.removeprefix("gear"))
            except ValueError as exc:
                raise CampaignError(str(exc)) from exc
        if action == "start":
            _start_settings(state, args)
            return "Welcome to Neon Goon City. Your progress is saved. " + describe(state)
        if action == "create":
            kind = str(args[0]).casefold()
            kind = ALIASES.get(kind, kind)
            if kind not in CLASSES:
                raise CampaignError("Classes: " + ", ".join(CLASSES) + ".")
            old = state["players"].get(user)
            if old and old["active"]:
                if old.get("paused", False):
                    raise CampaignError("Your saved character is paused. Use ?cyberresume instead.")
                raise CampaignError("Your character already exists; use ?cyberstatus.")
            if old is None and len(state["players"]) >= 50:
                raise CampaignError("This campaign has reached its saved character limit.")
            if len(active(state)) >= MAX_PARTY:
                raise CampaignError("This party is full (six players).")
            if state["encounter"]:
                raise CampaignError("Wait until the current encounter ends before joining.")
            if old:
                old["active"] = True
                old["paused"] = False
                if state["turn"] is None and old["hp"] > 0:
                    state["turn"] = user
                return f"{old['class']} rejoined with saved progress."
            hp = 16 if kind == "solo" else 12
            state["players"][user] = {
                "class": kind.title(), "background": _clean(args[1] if len(args) > 1 else "", 100),
                "hp": hp, "max_hp": hp, "level": 1, "xp": 0, "credits": 10,
                "inventory": {"medkit": 2}, "equipment": new_equipment(), "active": True, "paused": False,
                "grimm_guard_chapter": None, "grimm_guard_bonus": 2, "charges": {},
            }
            if state["turn"] is None:
                state["turn"] = user
            return f"{kind.title()} joined the party with {hp} HP and two medkits."
        if action in {"pause", "resume"}:
            target = str(args[0]) if args else user
            player = _player(state, target, allow_paused=True)
            was_paused = player.get("paused", False)
            if action == "pause":
                if was_paused:
                    raise CampaignError("That character is already paused.")
                player["paused"] = True
                if state["turn"] == target or state["turn"] not in ready(state):
                    _advance(state, target)
                result = f"{player['class']} paused. Their HP, gear and progress are saved."
                if state["encounter"] and not ready(state):
                    result += " The encounter is suspended until a conscious player resumes."
                return result
            if not was_paused:
                raise CampaignError("That character is already participating.")
            player["paused"] = False
            if state["turn"] not in ready(state):
                state["turn"] = next((key for key in initiative_order(state) if key in ready(state)), None)
            return f"{player['class']} resumed with their saved sheet. Check ?cyberparty for turn order."
        player = _player(state, user, allow_paused=action == "leave")
        if action == "leave":
            if state["encounter"]:
                raise CampaignError("Use ?cyberpause to step away during combat; you can leave when it ends.")
            player["active"] = False
            player["paused"] = False
            if state["turn"] == user:
                state["turn"] = next(iter(ready(state)), None)
            return f"{player['class']} left the party; their sheet is saved."
        if action == "dialogue":
            return f"{player['class']} asks: {_clean(args[0], 200)}"
        if action in {"buy", "equip", "unequip", "charge"}:
            if state["encounter"]:
                raise CampaignError("Manage equipment outside combat.")
            item = str(args[0]).casefold()
            if action == "charge":
                gear = GEAR.get(item)
                if not gear or not gear.capacity or not player["inventory"].get(item, 0):
                    raise CampaignError("Choose an owned rechargeable item, such as pulse_shield.")
                if charge_remaining(player, item) == gear.capacity:
                    raise CampaignError("That item is already fully charged.")
                if player["credits"] < RECHARGE_PRICE:
                    raise CampaignError("Not enough credits to recharge.")
                player["credits"] -= RECHARGE_PRICE
                player.setdefault("charges", {})[item] = gear.capacity
                return f"{gear.label} recharged to {gear.capacity}/{gear.capacity} for {RECHARGE_PRICE} credits."
            if action == "buy":
                gear = GEAR.get(item)
                consumable = CONSUMABLES.get(item)
                if consumable:
                    if consumable.category == "sabotage" and not (len(args) == 2 and args[1] is True):
                        raise CampaignError("That item is only available through private interactions.")
                    if player["inventory"].get(item, 0) >= consumable.cap:
                        raise CampaignError(f"You already carry the maximum {consumable.cap} {consumable.label}(s).")
                    price = consumable.price
                elif gear:
                    if gear.allowed_class:
                        raise CampaignError("Class gear is earned through campaign loot, not sold.")
                    if player["inventory"].get(item, 0):
                        raise CampaignError("You already own that gear.")
                    price = gear.price
                else:
                    raise CampaignError("Unknown item. Use ?cybershop for available gear.")
                if bonded:
                    _require_quest(state)
                    if not consumable or consumable.category != "health":
                        raise CampaignError("Bloom's bonded discount applies only to ordinary healing consumables.")
                    used = state["companion_favors"].setdefault(str(state["chapter"]), {})
                    if "bloom" in used:
                        raise CampaignError("Bloom's favor has already been used by the party this chapter.")
                    price = max(1, price - 1)
                    used["bloom"] = user
                if player["credits"] < price:
                    raise CampaignError("Not enough credits.")
                player["credits"] -= price
                player["inventory"][item] = player["inventory"].get(item, 0) + 1
                return (f"Purchased {gear.label if gear else consumable.label} for {price} credits. Balance: {player['credits']}."
                        + (" Bloom's one-credit favor discount used this chapter." if bonded else ""))
            if action == "equip":
                gear = GEAR.get(item)
                if gear is None or not player["inventory"].get(item):
                    raise CampaignError("Equip an owned item from ?cyberinventory.")
                if not gear_allowed(player, item, gear):
                    raise CampaignError("That gear belongs to a different class.")
                player["equipment"][gear.slot] = item
                return f"Equipped {gear.label} in the {gear.slot} slot."
            if item not in SLOTS:
                raise CampaignError("Use ?cyberunequip <weapon|armor|tool|cyberware>.")
            if player["equipment"][item] is None:
                raise CampaignError("That equipment slot is already empty.")
            player["equipment"][item] = None
            return f"Unequipped your {item}; the item remains in your inventory."
        chapter = _require_quest(state)
        if action == "favor":
            if state["encounter"]:
                raise CampaignError("Companion favors must be requested outside combat.")
            companion = str(args[0]).casefold()
            if companion not in {"curse", "bloom", "grimm"}:
                raise CampaignError("Choose ?cyberfavor curse, bloom or grimm.")
            used = state["companion_favors"].setdefault(str(state["chapter"]), {})
            if companion in used:
                raise CampaignError(f"{companion.title()}'s favor has already been used by the party this chapter.")
            if companion == "grimm":
                if player["hp"] <= 0:
                    raise CampaignError("Regain HP before asking Grimm to guard you.")
                player["grimm_guard_chapter"] = state["chapter"]
                player["grimm_guard_bonus"] = 3 if bonded else 2
                result = ("Grimm grumbles, then raises a ward. Your next incoming hit that can be reduced "
                          f"is softened by up to {player['grimm_guard_bonus']} damage.")
                if bonded:
                    result += " Grimm: 'Watch the enemy telegraph. Even a good ward is no excuse for recklessness.'"
            else:
                if player["hp"] >= player["max_hp"]:
                    raise CampaignError("You're already at full HP. No favor spent.")
                curse_price = 4 if bonded else 5
                if companion == "curse" and player["credits"] < curse_price:
                    raise CampaignError(f"Curse demands {curse_price} campaign credits for his emergency sushi. No favor spent.")
                old_hp = player["hp"]
                if companion == "curse":
                    player["credits"] -= curse_price
                    player["hp"] = min(player["max_hp"], old_hp + 6)
                    price_line = "Four credits, for an accomplice." if bonded else "Five credits, nonnegotiable."
                    result = (f"Curse: '{price_line}' His emergency sushi restored {player['hp'] - old_hp} HP. "
                              f"Balance: {player['credits']}.")
                else:
                    player["hp"] = min(player["max_hp"], old_hp + (5 if bonded else 4))
                    result = f"Bloom: 'I've got you!' She restored {player['hp'] - old_hp} HP, no charge."
                if state["turn"] not in ready(state):
                    state["turn"] = next(iter(ready(state)), None)
            used[companion] = user
            return result
        if action == "choose":
            _require_turn(state, user)
            if state["chapter"] in state["route_locks"]:
                raise CampaignError("Choose a route before the first skill check or battle in a chapter.")
            key = str(args[0]).casefold()
            route = ROUTES[state["chapter"]].get(key)
            if route is None:
                raise CampaignError("Choose: " + ", ".join(ROUTES[state["chapter"]]) + ". Use ?cyberquest to compare.")
            if selected_route(state) is not None:
                raise CampaignError("This chapter's route is already chosen; it cannot be changed.")
            state["routes"][str(state["chapter"])] = key
            state["scene"] = ""
            return f"Route chosen: **{route.label}**. {route.objective} {route.favored} checks gain +2."
        if action == "explore":
            if state["encounter"]:
                raise CampaignError("An encounter is underway. Use ?cyberfight.")
            brick = state.get("private_sabotage", {}).get("brick", {})
            if brick.get("chapter") == state["chapter"] and brick.get("pending") and state["turn"] == user:
                if self._trigger_brick(state):
                    _advance(state, user)
                    return "Something went wrong: the party took a harmless detour. This turn is spent."

            if not state["scene"]:
                state["scene"] = _clean(args[0] if args else chapter[2], 350)
            collection = _queue_chapter_collectible(state, "scout", [user]) if player["hp"] > 0 else ""
            return f"**{chapter[1]}:** {state['scene']} Objective: {chapter[2]}" + collection
        if action == "rest":
            if state["encounter"]:
                raise CampaignError("You cannot rest during an encounter.")
            if state["rested"]:
                raise CampaignError("The party has already rested this chapter. Try a medkit.")
            if all(state["players"][k]["hp"] == state["players"][k]["max_hp"] and
                   all(charge_remaining(state["players"][k], item) == g.capacity
                       for item, g in GEAR.items() if g.capacity and state["players"][k]["inventory"].get(item, 0))
                   for k in participating(state)):
                raise CampaignError("The party is already at full HP and equipment charge.")
            for key in participating(state):
                p = state["players"][key]
                p["hp"] = p["max_hp"]
                for item, gear in GEAR.items():
                    if gear.capacity and p["inventory"].get(item, 0):
                        p.setdefault("charges", {})[item] = gear.capacity
            state["rested"] = True
            state["turn"] = next(iter(ready(state)), None)
            return "The party rests in a safehouse. Everyone recovered HP and equipment charge."
        if action == "heal":
            if state["encounter"]:
                _require_turn(state, user)
            key = str(args[0]).casefold() if args else "medkit"
            item = CONSUMABLES.get(key)
            if not item or not item.heal:
                raise CampaignError("Choose ?cyberheal <repair_patch|medkit|trauma_kit>.")
            if player["inventory"].get(key, 0) < 1:
                raise CampaignError(f"No {item.label}s left. Check ?cybershop or rest.")
            if player["hp"] == player["max_hp"]:
                raise CampaignError("You're already at full health.")
            player["inventory"][key] -= 1
            player["hp"] = min(player["max_hp"], player["hp"] + item.heal)
            if state["encounter"]:
                _contribute(state["encounter"], user)
                _advance(state, user)
            return f"{player['class']} used a {item.label}; HP {player['hp']}/{player['max_hp']}."
        if action == "novelty":
            item = CONSUMABLES.get(args[0])
            if state["encounter"] or not item or item.category != "novelty" or not player["inventory"].get(args[0], 0):
                raise CampaignError("Choose an owned rubber_duck or neon_confetti outside combat.")
            player["inventory"][args[0]] -= 1
            if args[0] == "rubber_duck":
                return "The rubber duck squeaks with immense conviction. Curse judges it silently. No gameplay bonus."
            return "A ridiculous holographic cloud bursts into neon confetti. No gameplay bonus."
        player = _require_turn(state, user)
        if action == "act":
            if state["encounter"]:
                raise CampaignError("Finish the fight before attempting a skill check.")
            skill, intention = str(args[0]).casefold(), _clean(args[1], 180)
            if skill not in SKILLS or not intention:
                raise CampaignError("Use ?cyberact <combat|tech|stealth|talk|medicine> <action>.")
            if self._trigger_brick(state):
                _advance(state, user)
                return "Something went wrong: the party took a harmless detour. This turn is spent."
            if state["chapter"] not in state["route_locks"]:
                state["route_locks"].append(state["chapter"])
            roll = self.rng.randint(1, 20)
            route = selected_route(state)
            bonus = (CLASSES[player["class"].casefold()][skill] + player["level"] - 1 + gear_effects(player, skill)[0]
                     + (2 if route and route.favored == skill else 0)
                     + (max(0, attributes(player)["intelligence"] - 2) // 2 if skill == "tech" else 0))
            penalty, surprise = self._trigger_sabotage(state, user, player)
            bonus += penalty
            success = roll == 20 or (roll != 1 and roll + bonus >= chapter[4])
            result = surprise + f"{player['class']} attempts {intention}. d20 {roll}+{bonus} vs DC {chapter[4]}: "
            if success:
                _record_chapter_contributors(state, [user])
                collection = _queue_chapter_collectible(state, "objective", [user])
                result += "success! " + _progress(state, self.loot_rng) + collection
            else:
                player["hp"] = max(1, player["hp"] - 2)
                result += f"setback. HP {player['hp']}/{player['max_hp']}."
            _advance(state, user)
            return result
        if action == "fight":
            mode = str(args[0]).casefold() if args else "standard"
            if mode not in STYLES:
                raise CampaignError("Choose standard, aimed, guarded, or burst with ?cyberfight. See ?cybertactics.")
            if state["chapter"] not in state["route_locks"]:
                state["route_locks"].append(state["chapter"])
            if self._trigger_brick(state):
                _advance(state, user)
                return "Something went wrong: everyone stalled for this exchange. No damage dealt."
            intro = ""
            if not state["encounter"]:
                rival = villain_id(state)
                history = state["villains"][rival]
                hp_boost = min(4, 2 * history["defeats"])
                dc_boost = min(2, history["defeats"])
                boss = is_final_progress_point(state)
                delta, hp_mod, retaliation, override = next_encounter_modifiers(state)
                hp = max(3, 7 + 2 * state["chapter"] + 3 * (len(ready(state)) - 1)
                         + hp_boost + (3 if boss else 0) + hp_mod)
                npc = state.get("private_sabotage", {}).get("npc", {})
                if npc.get("chapter") == state["chapter"] and npc.get("item"):
                    item = npc.pop("item")
                    if item == "glitch_chip":
                        delta -= 1
                    elif item == "flame_patch":
                        hp = max(3, hp - 2)
                    intro = "Something went wrong: the foe's defenses flickered. "
                name = BOSSES[state["chapter"]][0] if boss else chapter[3]
                state["encounter"] = {"name": name, "hp": hp, "max_hp": hp, "villain": rival,
                                      "dc": chapter[4] + dc_boost + (1 if boss else 0) + delta, "boss": boss, "contributors": [], "exchange": 0}
                if override:
                    state["encounter"]["test_difficulty"] = override
                    state["encounter"]["test_retaliation"] = retaliation
                    state["next_test_difficulty"] = None
                defenses = f" with improved defenses (+{hp_boost} HP, +{dc_boost} DC)" if hp_boost else ""
                intro += f"{VILLAINS[rival][0]} deploys {'a boss' if boss else 'a proxy'}{defenses}. "
                history["encounters"] += 1
                initiative = roll_initiative(state, self.rng)
                if initiative:
                    state["encounter"]["initiative"] = initiative
                    state["turn"] = next(key for key in initiative_order(state) if key in ready(state))
                    intro += initiative_summary(state) + ". "
                    if state["turn"] != user:
                        return intro + f"<@{state['turn']}> acts first. Use ?cyberfight on your turn."
            foe = state["encounter"]
            pattern = pattern_for(state["chapter"], foe.get("boss", False), foe.get("exchange", 0))
            style = style_for(mode, pattern)
            foe["exchange"] = foe.get("exchange", 0) + 1
            _contribute(foe, user)
            roll = self.rng.randint(1, 20)
            route = selected_route(state)
            skill_bonus, damage_bonus, guard = gear_effects(player, "combat")
            bonus = (CLASSES[player["class"].casefold()]["combat"] + player["level"] - 1 + skill_bonus
                     + (2 if route and route.favored == "combat" else 0))
            relic = finale_bonus(state, player, foe.get("boss", False))
            penalty, surprise = self._trigger_sabotage(state, user, player)
            bonus += style.accuracy + relic + penalty
            damage_bonus += relic
            # Existing in-flight version-one encounters retain the old DC and HP.
            dc = foe.get("dc", chapter[4])
            hit = roll == 20 or (roll != 1 and roll + bonus >= dc)
            result = intro + surprise + f"{player['class']} attacks {foe['name']} ({mode}; {pattern.label}). d20 {roll}+{bonus} vs DC {dc}: "
            if hit:
                damage = max(1, self.rng.randint(2, 6) + (2 if roll == 20 else 0) + damage_bonus + style.damage)
                foe["hp"] = max(0, foe["hp"] - damage)
                result += f"hit for {damage}. "
            else:
                result += "miss. "
            if foe["hp"] == 0:
                result += self._victory(state, foe, user)
            else:
                raw = (self.rng.randint(1, 3) + state["chapter"] // 2 - guard - style.protection
                       + foe.get("test_retaliation", difficulty_modifiers(state)[2])
                       - int(mode == "guarded" and attributes(player)["reflex"] >= 4))
                damage = max(1, raw)
                ward_line = ""
                shield = player["equipment"].get("armor")
                shield_gear = GEAR.get(shield)
                if shield_gear and shield_gear.capacity and charge_remaining(player, shield):
                    absorbed = max(1, raw + shield_gear.guard) - damage
                    if absorbed > 0:
                        remaining = charge_remaining(player, shield) - 1
                        player.setdefault("charges", {})[shield] = remaining
                        ward_line = f" {shield_gear.label} absorbed {absorbed}; charge {remaining}/{shield_gear.capacity}."

                if player.get("grimm_guard_chapter") == state["chapter"] and damage > 1:
                    reduced = max(1, damage - min(3, player.get("grimm_guard_bonus", 2)))
                    ward_line += f" Grimm's ward absorbs {damage - reduced} damage and fades."
                    damage = reduced
                    player["grimm_guard_chapter"] = None
                    player["grimm_guard_bonus"] = 2
                player["hp"] = max(0, player["hp"] - damage)
                result += (f"Foe HP {foe['hp']}/{foe['max_hp']}; it strikes back for {damage}. "
                           f"Your HP {player['hp']}/{player['max_hp']}." + ward_line)
                if not ready(state):
                    state["losses"] += 1
                    if foe.get("villain") in VILLAINS:
                        state["villains"][foe["villain"]]["retreats"] += 1
                    state["encounter"] = None
                    for key in participating(state):
                        p = state["players"][key]
                        p["hp"] = max(1, p["max_hp"] // 2)
                    result += " The party retreats, recovering half HP; quest progress is retained."
            if state["encounter"]:
                upcoming = pattern_for(state["chapter"], foe.get("boss", False), foe["exchange"])
                result += f" Next: {upcoming.label}. {upcoming.explanation}"
            _advance(state, user)
            return result
        raise CampaignError("Unknown campaign action.")
