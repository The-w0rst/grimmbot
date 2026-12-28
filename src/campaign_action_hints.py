"""Compact, copyable optional actions from the committed campaign state."""
from src.campaign import CLASSES, MAX_PARTY, active, ready, quest
from src.campaign_consumables import available_healing
from src.campaign_side_events import current_event
from src.campaign_progression import GEAR, ROUTES, charge_remaining, gear_allowed, selected_route


def next_actions(state, viewer_id):
    """A read-only footer, never an execution or a permission check."""
    viewer = str(viewer_id)
    players = state["players"]
    player = players.get(viewer)
    encounter = state.get("encounter")
    chapter = quest(state)
    if not chapter:
        return "Next: `?cyberjournal` (ending) | Manager: `?cybernew medium medium CONFIRM` (new campaign)"
    if not player or not player["active"]:
        if encounter:
            return "An encounter is active; wait for it to finish before joining. `?cyberparty`"
        if len(active(state)) >= MAX_PARTY:
            return "Party full (6/6). `?cyberparty`"
        if player:
            return f"Rejoin: `?cybercreate {player['class'].casefold()}` | `?cyberparty`"
        return ("Join: `?cybercreate solo` | `?cybercreate netrunner` | `?cybercreate ghost` | "
                "`?cybercreate face` | `?cybercreate medic` | `?cybercreate tech`")
    if player.get("paused"):
        return "Return: `?cyberresume` | `?cyberparty`"
    turn = state.get("turn")
    if turn != viewer and turn in ready(state):
        return f"Next turn: <@{turn}> | " + next_actions(state, turn).removeprefix("Next: ")
    if encounter:
        if player["hp"] <= 0:
            return "You're down; wait for the encounter to finish. `?cyberparty`"
        commands = [f"`?cyberfight {style}`" for style in ("standard", "aimed", "guarded", "burst")]
        if player["hp"] < player["max_hp"]:
            commands.extend(f"`?cyberheal {item}`" for item in available_healing(player))
        commands.append("`?cybertactics`")
        return "Next: " + " | ".join(commands)
    commands = []
    if player["hp"] > 0:
        if state["chapter"] not in state.get("route_locks", []) and not selected_route(state):
            commands.extend(f"`?cyberchoose {key}`" for key in ROUTES[state["chapter"]])
        commands.append("`?cyberexplore`")
        row = current_event(state)
        if row is None or (row["result"] == "pending" and viewer in row.get("participants", [row["actor"]])
                           and viewer not in row.get("responses", {})):
            commands.append("`?cyberevent`")
        # One example using the class's strongest base skill; other skills stay available.
        skill = max(CLASSES[player["class"].casefold()], key=CLASSES[player["class"].casefold()].get)
        commands.extend((f"`?cyberact {skill} {chapter[2].rstrip('.')}`", "`?cyberfight`"))
    if player["hp"] < player["max_hp"]:
        commands.extend(f"`?cyberheal {item}`" for item in available_healing(player))
    needs_rest = any(
        p["hp"] < p["max_hp"] or any(
            gear.capacity and p["inventory"].get(item, 0) and charge_remaining(p, item) < gear.capacity
            for item, gear in GEAR.items())
        for p in players.values() if p["active"] and not p.get("paused"))
    if not state.get("rested") and needs_rest:
        commands.append("`?cyberrest`")
    commands.extend(("`?cyberinventory`", "`?cyberquest`"))
    return "Next: " + " | ".join(commands)


def equip_actions(state, viewer_id):
    player = state["players"].get(str(viewer_id))
    if not player or not player["active"] or player.get("paused") or state.get("encounter"):
        return ""
    choices = [f"`?cyberequip {item}`" for item, qty in player["inventory"].items()
               if qty and item in GEAR and gear_allowed(player, item, GEAR[item])
               and player["equipment"].get(GEAR[item].slot) != item]
    if not choices:
        return ""
    return "Equip: " + " | ".join(choices[:4]) + (" | More in inventory above." if len(choices) > 4 else "")
