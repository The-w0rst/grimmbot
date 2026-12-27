"""Persistent, deterministic rules for Neon Goon City.

AI may narrate results but never changes the authoritative game state.
"""
from contextlib import closing
from pathlib import Path
import json
import random
import sqlite3

DB_PATH = Path(__file__).resolve().parents[1] / "config" / "campaigns.sqlite3"
MAX_PARTY = 6
MAX_JOURNAL = 24
SKILLS = ("combat", "tech", "stealth", "talk", "medicine")
CLASSES = {
    "solo": {"combat": 4, "tech": 0, "stealth": 1, "talk": 1, "medicine": 0},
    "netrunner": {"combat": 1, "tech": 4, "stealth": 2, "talk": 0, "medicine": 0},
    "ghost": {"combat": 2, "tech": 1, "stealth": 4, "talk": 0, "medicine": 0},
    "face": {"combat": 1, "tech": 1, "stealth": 0, "talk": 4, "medicine": 1},
    "medic": {"combat": 1, "tech": 1, "stealth": 0, "talk": 1, "medicine": 4},
    "tech": {"combat": 1, "tech": 4, "stealth": 0, "talk": 0, "medicine": 2},
}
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
    return {"version": 1, "revision": 0, "players": {}, "chapter": 0, "progress": 0,
            "encounter": None, "turn": None, "journal": [], "rested": False, "scene": "",
            "wins": 0, "losses": 0}


def _log(state, message):
    state["journal"] = (state["journal"] + [_clean(message, 350)])[-MAX_JOURNAL:]


def quest(state):
    if state["chapter"] >= len(QUESTS):
        return None
    return QUESTS[state["chapter"]]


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
        raise CampaignError("The campaign is complete! Check ?cyberjournal or start a new campaign in another channel.")
    return chapter


def _require_turn(state, user):
    player = _player(state, user)
    if player["hp"] <= 0:
        raise CampaignError("You're down. Use a medkit or rest when combat is over.")
    allowed = ready(state)
    if state["turn"] not in allowed:
        state["turn"] = allowed[0]
    if state["turn"] != str(user):
        other = state["players"][state["turn"]]["class"]
        raise CampaignError(f"It's the {other}'s turn. Use ?cyberparty to see the turn order.")
    return player


def _advance(state, user):
    order = active(state)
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


def _progress(state):
    state["progress"] += 1
    if state["progress"] < 2:
        return "Quest progress: 1/2."
    completed = quest(state)[0]
    _reward(state, 20, 15)
    for key in participating(state):
        p = state["players"][key]
        p["inventory"]["medkit"] = min(5, p["inventory"].get("medkit", 0) + 1)
    state["chapter"] += 1
    state["progress"] = 0
    state["scene"] = ""
    state["rested"] = False
    if not quest(state):
        return f"**{completed} complete!** Neon Goon City is saved. Campaign finished."
    return f"**{completed} complete!** +20 XP, +15 credits and a medkit each. Next: {quest(state)[0]}."


def describe(state):
    chapter = quest(state)
    objective = (f"{chapter[0]} — {chapter[1]}: {chapter[2]} ({state['progress']}/2)"
                 if chapter else "All five chapters completed.")
    party = "; ".join(
        f"{p['class']} Lv{p['level']} HP {p['hp']}/{p['max_hp']}" + (" (paused)" if p.get("paused", False) else "")
        for p in state["players"].values() if p["active"]
    ) or "No players yet"
    enemy = state["encounter"]
    combat = f" | Foe: {enemy['name']} ({enemy['hp']}/{enemy['max_hp']} HP)" if enemy else ""
    return f"{objective}\nParty: {party}{combat}\nVictories: {state['wins']} | Retreats: {state['losses']}"


def context_summary(state):
    """Only concise in-game state; never Discord message history or account IDs."""
    if state is None:
        return "No saved scene yet."
    return (describe(state) + "\nScene: " + state.get("scene", "")[:350] +
            "\nRecent events:\n" + "\n".join(state.get("journal", [])[-6:]))[:1800]


class CampaignStore:
    def __init__(self, path=None, rng=None):
        self.path = Path(path or DB_PATH)
        self.rng = rng or random.SystemRandom()

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=10)
        conn.execute("CREATE TABLE IF NOT EXISTS campaigns (guild TEXT, channel TEXT, data TEXT NOT NULL, PRIMARY KEY(guild, channel))")
        conn.commit()
        return conn

    def load(self, guild, channel):
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT data FROM campaigns WHERE guild=? AND channel=?",
                               (str(guild), str(channel))).fetchone()
        return json.loads(row[0]) if row else None

    def _save(self, conn, guild, channel, state):
        conn.execute("INSERT INTO campaigns(guild,channel,data) VALUES(?,?,?) "
                     "ON CONFLICT(guild,channel) DO UPDATE SET data=excluded.data",
                     (str(guild), str(channel), json.dumps(state, ensure_ascii=False)))

    def apply(self, guild, channel, user, action, *args):
        """Read, validate and save the whole turn atomically under a write lock."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT data FROM campaigns WHERE guild=? AND channel=?",
                               (str(guild), str(channel))).fetchone()
            state = json.loads(row[0]) if row else None
            if state is None:
                if action not in {"start", "create"}:
                    raise CampaignError("Start with ?cyberstart and create your character.")
                state = _new()
            result = self._action(state, str(user), action, *args)
            state["revision"] += 1
            _log(state, result)
            self._save(conn, guild, channel, state)
            return result, state

    def remember(self, guild, channel, revision, line):
        """Store bounded narrative only if it belongs to the current turn."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT data FROM campaigns WHERE guild=? AND channel=?",
                               (str(guild), str(channel))).fetchone()
            if not row:
                return False
            state = json.loads(row[0])
            if state["revision"] != revision:
                return False
            _log(state, "Narration: " + _clean(line, 280))
            state["revision"] += 1
            self._save(conn, guild, channel, state)
            return True

    def _action(self, state, user, action, *args):
        if action == "start":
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
                "inventory": {"medkit": 2}, "active": True, "paused": False,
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
                state["turn"] = next(iter(ready(state)), None)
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
        chapter = _require_quest(state)
        if action == "explore":
            if state["encounter"]:
                raise CampaignError("An encounter is underway. Use ?cyberfight.")
            if not state["scene"]:
                state["scene"] = _clean(args[0] if args else chapter[2], 350)
            return f"**{chapter[1]}:** {state['scene']} Objective: {chapter[2]}"
        if action == "rest":
            if state["encounter"]:
                raise CampaignError("You cannot rest during an encounter.")
            if state["rested"]:
                raise CampaignError("The party has already rested this chapter. Try a medkit.")
            if all(state["players"][k]["hp"] == state["players"][k]["max_hp"] for k in participating(state)):
                raise CampaignError("The party is already at full HP.")
            for key in participating(state):
                p = state["players"][key]
                p["hp"] = p["max_hp"]
            state["rested"] = True
            state["turn"] = next(iter(ready(state)), None)
            return "The party rests in a safehouse. Everyone recovered HP."
        if action == "heal":
            if state["encounter"]:
                _require_turn(state, user)
            if player["inventory"].get("medkit", 0) < 1:
                raise CampaignError("No medkits left. Complete a quest or rest.")
            if player["hp"] == player["max_hp"]:
                raise CampaignError("You're already at full health.")
            player["inventory"]["medkit"] -= 1
            player["hp"] = min(player["max_hp"], player["hp"] + 6)
            if state["encounter"]:
                _advance(state, user)
            return f"{player['class']} used a medkit; HP {player['hp']}/{player['max_hp']}."
        player = _require_turn(state, user)
        if action == "act":
            if state["encounter"]:
                raise CampaignError("Finish the fight before attempting a skill check.")
            skill, intention = str(args[0]).casefold(), _clean(args[1], 180)
            if skill not in SKILLS or not intention:
                raise CampaignError("Use ?cyberact <combat|tech|stealth|talk|medicine> <action>.")
            roll = self.rng.randint(1, 20)
            bonus = CLASSES[player["class"].casefold()][skill] + player["level"] - 1
            success = roll == 20 or (roll != 1 and roll + bonus >= chapter[4])
            result = f"{player['class']} attempts {intention}. d20 {roll}+{bonus} vs DC {chapter[4]}: "
            if success:
                result += "success! " + _progress(state)
            else:
                player["hp"] = max(1, player["hp"] - 2)
                result += f"setback. HP {player['hp']}/{player['max_hp']}."
            _advance(state, user)
            return result
        if action == "fight":
            if not state["encounter"]:
                hp = 7 + 2 * state["chapter"] + 3 * (len(ready(state)) - 1)
                state["encounter"] = {"name": chapter[3], "hp": hp, "max_hp": hp}
            foe = state["encounter"]
            roll = self.rng.randint(1, 20)
            bonus = CLASSES[player["class"].casefold()]["combat"] + player["level"] - 1
            hit = roll == 20 or (roll != 1 and roll + bonus >= chapter[4])
            result = f"{player['class']} attacks {foe['name']}. d20 {roll}+{bonus}: "
            if hit:
                damage = self.rng.randint(2, 6) + (2 if roll == 20 else 0)
                foe["hp"] = max(0, foe["hp"] - damage)
                result += f"hit for {damage}. "
            else:
                result += "miss. "
            if foe["hp"] == 0:
                state["wins"] += 1
                state["encounter"] = None
                _reward(state, 10, 5)
                result += "Victory! +10 XP and +5 credits each. " + _progress(state)
            else:
                damage = self.rng.randint(1, 3) + state["chapter"] // 2
                player["hp"] = max(0, player["hp"] - damage)
                result += (f"Foe HP {foe['hp']}/{foe['max_hp']}; it strikes back for {damage}. "
                           f"Your HP {player['hp']}/{player['max_hp']}.")
                if not ready(state):
                    state["losses"] += 1
                    state["encounter"] = None
                    for key in participating(state):
                        p = state["players"][key]
                        p["hp"] = max(1, p["max_hp"] // 2)
                    result += " The party retreats, recovering half HP; quest progress is retained."
            _advance(state, user)
            return result
        raise CampaignError("Unknown campaign action.")
