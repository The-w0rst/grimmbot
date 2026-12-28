"""Original, data-driven Neon Goon City routes, gear and recurring rivals."""
from dataclasses import dataclass
from src.campaign_loot import class_gear
from src.campaign_consumables import CONSUMABLES, consumable_price_lines


@dataclass(frozen=True)
class Gear:
    label: str
    slot: str
    price: int
    skills: tuple = ()
    damage: int = 0
    guard: int = 0
    attributes: tuple = ()
    capacity: int = 0
    allowed_class: str | None = None
    rarity: str = "common"
    bonded: bool = False


GEAR = {
    "arc_baton": Gear("Arc Baton", "weapon", 12, damage=1),
    "neon_blade": Gear("Neon Blade", "weapon", 28, skills=(("combat", 1),), damage=2),
    "padded_vest": Gear("Padded Vest", "armor", 12, guard=1),
    "mirror_coat": Gear("Mirror Coat", "armor", 28, guard=2, attributes=(("speed", -1),)),
    "coil_glove": Gear("Coil Glove", "tool", 12, skills=(("tech", 2),)),
    "ghost_key": Gear("Ghost Key", "tool", 12, skills=(("stealth", 2),)),
    "med_patch": Gear("Med Patch", "tool", 12, skills=(("medicine", 2),)),
    "holo_badge": Gear("Holo Badge", "tool", 12, skills=(("talk", 2),)),
    "signal_core": Gear("Signal Core", "tool", 35, skills=(("tech", 2), ("talk", 1))),
    "focus_prism": Gear("Focus Prism", "tool", 16, skills=(("combat", 1),)),
    "spectral_wand": Gear("Spectral Wand", "weapon", 20, skills=(("combat", 2),)),
    "veil_weave": Gear("Veil Weave", "armor", 20, skills=(("stealth", 1),), guard=1),
    "synaptic_accelerator": Gear("Synaptic Accelerator", "cyberware", 20, attributes=(("reflex", 2),)),
    "kinetic_leg_augments": Gear("Kinetic Leg Augments", "cyberware", 20, attributes=(("speed", 2),)),
    "neural_coprocessor": Gear("Neural Coprocessor", "cyberware", 20, attributes=(("intelligence", 2),)),
    "reflex_dampener": Gear("Reflex Dampener", "cyberware", 20, guard=1),
    "pulse_shield": Gear("Pulse Shield", "armor", 22, guard=2, capacity=3),
}
GEAR.update(class_gear(Gear))
SLOTS = ("weapon", "armor", "tool", "cyberware")
DEFAULT_LOOT = ("arc_baton", "coil_glove", "holo_badge", "padded_vest", "signal_core")
MEDKIT_PRICE = CONSUMABLES["medkit"].price
RECHARGE_PRICE = 4


def new_equipment():
    return dict.fromkeys(SLOTS)


def gear_allowed(player, item, gear):
    """Class restrictions remain intact except individually injected test gear."""
    return (not gear.allowed_class or gear.allowed_class == player["class"].casefold()
            or item in player.get("test_gear_overrides", []))


def gear_effects(player, skill=None):
    """Add only benefits of owned, actually equipped gear."""
    skill_bonus = damage = guard = 0
    for slot, item in player.get("equipment", {}).items():
        gear = GEAR.get(item)
        if (not gear or gear.slot != slot or player["inventory"].get(item, 0) < 1
                or not gear_allowed(player, item, gear)):
            continue
        skill_bonus += sum(bonus for name, bonus in gear.skills if name == skill)
        damage += gear.damage
        if not gear.capacity or charge_remaining(player, item) > 0:
            guard += gear.guard
    return min(5, skill_bonus), min(4, damage), min(4, guard)


def charge_remaining(player, item):
    gear = GEAR.get(item)
    if not gear or not gear.capacity or not player["inventory"].get(item, 0):
        return 0
    return max(0, min(gear.capacity, player.get("charges", {}).get(item, gear.capacity)))


def charge_summary(player):
    return " | ".join(f"{g.label}: {charge_remaining(player, item)}/{g.capacity} charge"
                      for item, g in GEAR.items() if g.capacity and player["inventory"].get(item, 0))


def gear_summary(gear):
    effects = [f"{skill} {bonus:+d}" for skill, bonus in (*gear.skills, *gear.attributes)]
    if gear.damage:
        effects.append(f"damage +{gear.damage}")
    if gear.guard:
        effects.append(f"incoming damage -{gear.guard} (minimum 1)"
                       + (f"; {gear.capacity} rechargeable charges" if gear.capacity else ""))
    return ", ".join(effects)


def shop_summary():
    return "Gear shop (credits)\n**Equipment**\n" + "\n".join(
        f"{item} — {gear.label}, {gear.slot}, {gear.price} credits; {gear_summary(gear)}"
        for item, gear in GEAR.items() if not gear.allowed_class
    ) + "\n**Health supplies**\n" + "\n".join(consumable_price_lines("health")) + (
        "\n**Novelty items**\n" + "\n".join(consumable_price_lines("novelty"))
    ) + (
        "\nBuy with ?cyberbuy <item>; equip with ?cyberequip <item>."
    )


def class_catalog(role, page=1):
    entries = [(item, gear) for item, gear in GEAR.items() if gear.allowed_class == role]
    if not entries or page not in (1, 2):
        return "Choose solo, netrunner, ghost, face, medic or tech and page 1 or 2."
    selected = entries[(page - 1) * 10:page * 10]
    lines = [f"**{role.title()} campaign gear** — page {page}/2 (earned, not sold)"]
    for item, gear in selected:
        bound = " • neural-bound" if gear.bonded else ""
        lines.append(f"{item} — {gear.label} [{gear.rarity.title()}{bound}], {gear.slot}; {gear_summary(gear)}")
    return "\n".join(lines)


def equipment_summary(player):
    return " | ".join(f"{slot}: {GEAR[item].label if item in GEAR else 'empty'}"
                      for slot, item in player.get("equipment", new_equipment()).items())


@dataclass(frozen=True)
class Route:
    label: str
    objective: str
    foe: str
    villain: str
    favored: str
    dc_delta: int
    loot: str
    extra_credits: int = 0


ROUTES = (
    {
        "community": Route("Community rescue", "Repair the relay and divert emergency power to the market clinic.",
                           "clinic perimeter proxy", "switchback", "medicine", -1, "med_patch"),
        "broker": Route("Broker's bargain", "Accept a fixer contract and recover the relay before the blackout spreads.",
                        "contract sentinel", "velvet", "tech", 1, "coil_glove", 5),
    },
    {
        "witness": Route("Protect the witness", "Escort the courier and recover the memory shard intact.",
                         "courier interceptor", "switchback", "talk", -1, "holo_badge"),
        "splice": Route("Intercept the signal", "Slip into the corporate relay and copy the hidden records before they vanish.",
                        "encrypted relay proxy", "velvet", "stealth", 1, "ghost_key", 5),
    },
    {
        "liberate": Route("Free the performers", "Help the trapped holographic performers leave the theater safely.",
                          "stage warden", "velvet", "talk", -1, "mirror_coat"),
        "deal": Route("Cut a backstage deal", "Recover the stage controller by negotiating access to corporate equipment.",
                      "backstage automaton", "switchback", "tech", 1, "arc_baton", 5),
    },
    {
        "rescue": Route("Harbor rescue", "Guide the dockworkers to safety and trace Curse's signal together.",
                        "dock salvage proxy", "switchback", "medicine", -1, "padded_vest"),
        "hunt": Route("Chase the rival", "Intercept the rival's escape transport and seize the harbor signal.",
                      "harbor interceptor", "velvet", "combat", 1, "neon_blade", 5),
    },
    {
        "commons": Route("Open city network", "Place the restored network under shared community stewardship.",
                         "network guardian", "velvet", "tech", 0, "signal_core"),
        "accord": Route("Negotiated accord", "Bring the rival factions to an agreement and restore the network under a public charter.",
                        "charter guardian", "switchback", "talk", 0, "mirror_coat", 5),
    },
)

VILLAINS = {
    "switchback": ("Switchback", "A slippery relay hijacker who rebuilds defeated proxies."),
    "velvet": ("Velvet Relay", "A corporate hologram broker who remembers every setback."),
}
DEFAULT_VILLAINS = ("switchback", "switchback", "velvet", "switchback", "velvet")
# Every chapter has a distinct boss encounter and collectible set. These are fictional
# trophies, separate from usable campaign equipment.
BOSSES = (
    ("Midnight Relay Prime", "Midnight Relay Trophy", "Midnight Relay Final Spark"),
    ("Wireghost Sentinel", "Wireghost Memory Trophy", "Wireghost Final Signal"),
    ("Encore Prism Avatar", "Encore Prism Trophy", "Encore Standing Ovation"),
    ("Harbor Beacon Colossus", "Harbor Beacon Trophy", "Harbor Last Light"),
    ("City Core Guardian", "Neon City Core Trophy", "Neon City Final Spark"),
)


@dataclass(frozen=True)
class Collectible:
    name: str
    rarity: str


# Four additional, distinct souvenirs per chapter. Both optional route
# branches grant the same souvenir so the catalog is attainable in one run.
CHAPTER_COLLECTIBLES = (
    {
        "scout": Collectible("Market Blackout Pass", "common"),
        "objective": Collectible("Relay Calibration Seal", "common"),
        "combat": Collectible("Sentinel Circuit Shard", "rare"),
        "route": Collectible("Midnight Route Charter", "rare"),
    },
    {
        "scout": Collectible("Undercity Wayfinder Chip", "common"),
        "objective": Collectible("Courier Checksum Seal", "common"),
        "combat": Collectible("Wireguard Proxy Coil", "rare"),
        "route": Collectible("Ghostwire Passage Token", "rare"),
    },
    {
        "scout": Collectible("Backstage Holo Ticket", "common"),
        "objective": Collectible("Encore Cue Crystal", "common"),
        "combat": Collectible("Prism Warden Fragment", "rare"),
        "route": Collectible("Neon Theater Playbill", "rare"),
    },
    {
        "scout": Collectible("Harbor Tide Tag", "common"),
        "objective": Collectible("Sushi Signal Marker", "common"),
        "combat": Collectible("Salvage Proxy Bearing", "rare"),
        "route": Collectible("Dockworker's Route Flag", "rare"),
    },
    {
        "scout": Collectible("Forgotten Metro Token", "common"),
        "objective": Collectible("Network Handshake Seal", "common"),
        "combat": Collectible("Guardian Proxy Lens", "rare"),
        "route": Collectible("City Charter Emblem", "rare"),
    },
)
COLLECTIBLE_UNLOCKS = {
    "scout": "explore this chapter while conscious, outside combat",
    "objective": "personally pass a skill check in this chapter",
    "combat": "contribute to a won proxy or boss battle",
    "route": "contribute a successful check or won battle and complete either chosen branch",
    "boss": "contribute to defeating this chapter's boss",
    "finisher": "deliver the decisive attack on this chapter's boss",
}


def catalog_entries(chapter):
    """Return all six chapter rewards with labels, rarities and unlocks."""
    _, boss_item, finisher_item = BOSSES[chapter]
    items = {**CHAPTER_COLLECTIBLES[chapter],
             "boss": Collectible(boss_item, "rare"), "finisher": Collectible(finisher_item, "legendary")}
    return [(item.name, item.rarity, COLLECTIBLE_UNLOCKS[key]) for key, item in items.items()]


def new_villains():
    return {name: {"encounters": 0, "defeats": 0, "retreats": 0} for name in VILLAINS}


def selected_route(state):
    chapter = state["chapter"]
    if chapter >= len(ROUTES):
        return None
    return ROUTES[chapter].get(state.get("routes", {}).get(str(chapter)))


def villain_id(state):
    route = selected_route(state)
    return route.villain if route else DEFAULT_VILLAINS[state["chapter"]]


def route_summary(state):
    chapter = state["chapter"]
    if chapter >= len(ROUTES):
        return state.get("ending") or "The city is safe."
    route = selected_route(state)
    if route:
        return f"Route: {route.label} • {route.favored} +2 • {route.dc_delta:+d} DC • loot: {GEAR[route.loot].label}"
    if state["progress"] or state["encounter"] or chapter in state.get("route_locks", []):
        return "Classic route in progress. Choose another route at the start of the next chapter."
    lines = ["Classic route is available automatically. Choose an alternative before your first action:"]
    for key, option in ROUTES[chapter].items():
        lines.append(f"?cyberchoose {key} — {option.label}; {option.favored} +2, {option.dc_delta:+d} DC, "
                     f"loot {GEAR[option.loot].label}" + (f", +{option.extra_credits} credits" if option.extra_credits else ""))
    return "\n".join(lines)


def villain_summary(state):
    lines = []
    for key, (label, description) in VILLAINS.items():
        record = state["villains"][key]
        lines.append(f"{label} — {description} Encounters {record['encounters']}, defeats {record['defeats']}, "
                     f"party retreats {record['retreats']}.")
    return "\n".join(lines)


def ending_for(state):
    choices = state.get("routes", {})
    community = sum(choices.get(str(i)) == name for i, name in enumerate(("community", "witness", "liberate", "rescue")))
    if choices.get("4") == "commons":
        if community >= 2:
            return "Community dawn: trusted allies open the network to every district."
        return "Community dawn: the public network opens, with the crew helping rebuild trust."
    if choices.get("4") == "accord":
        if community >= 2:
            return "The people's accord: community voices secure a lasting seat at the negotiating table."
        return "Negotiated accord: the factions restore the grid under a shared public charter."
    return "Classic resolution: the network is restored and Neon Goon City is safe."
