"""Original class-specific loot and one persistent, bonded finale implant."""
# Each row is (display name, slot, skill bonuses, damage, guard, attributes).
# The first ten are five common, three uncommon and two rare sidegrades.
# The final five are neural-bound legendary implants, all in the cyberware slot.
CLASS_LOOT = {
    "solo": (
        ("Streetline Baton", "weapon", (), 1, 0, (("speed", 1),)),
        ("Bulwark Mesh", "armor", (), 0, 2, (("speed", -1),)),
        ("Breacher Sensor", "tool", (("combat", 1), ("tech", 1)), 0, 0, ()),
        ("Quickstep Weave", "armor", (), 0, 1, (("speed", 1),)),
        ("Impact Knuckles", "weapon", (("combat", 1),), 1, 0, ()),
        ("Ironheart Frame", "cyberware", (), 0, 1, (("reflex", 1),)),
        ("Glare Edge", "weapon", (("combat", 2),), 1, 0, ()),
        ("Watchtower Plating", "armor", (), 0, 3, (("speed", -2),)),
        ("Vanguard Prism", "tool", (("combat", 2),), 0, 0, (("reflex", 1),)),
        ("Meteor Edge", "weapon", (), 3, 0, (("speed", -1),)),
        ("Aegis Marrow", "cyberware", (), 0, 2, (("reflex", 2),)),
        ("Redline Spine", "cyberware", (), 1, 0, (("speed", 3),)),
        ("Thunder Heart", "cyberware", (("combat", 2),), 2, 0, ()),
        ("Sentinel Cortex", "cyberware", (("combat", 2),), 0, 1, (("intelligence", 2),)),
        ("Last Stand Lattice", "cyberware", (), 1, 1, (("reflex", 2),)),
    ),
    "netrunner": (
        ("Patch Cord", "tool", (("tech", 2),), 0, 0, ()),
        ("Circuit Needle", "weapon", (("combat", 1), ("tech", 1)), 0, 0, ()),
        ("Packet Veil", "armor", (("stealth", 1),), 0, 1, ()),
        ("Syntax Lens", "tool", (("tech", 1),), 0, 0, (("intelligence", 1),)),
        ("Latency Chip", "cyberware", (), 0, 0, (("speed", 2),)),
        ("Ghost Protocol", "tool", (("tech", 2), ("stealth", 1)), 0, 0, ()),
        ("Proxy Lance", "weapon", (("combat", 2),), 0, 0, (("reflex", 1),)),
        ("Firewall Mantle", "armor", (("tech", 1),), 0, 2, (("speed", -1),)),
        ("Quantum Decoder", "tool", (("tech", 3),), 0, 0, (("intelligence", 1),)),
        ("Signal Breaker", "weapon", (("combat", 1), ("tech", 1)), 2, 0, ()),
        ("Null Cathedral", "cyberware", (("tech", 3),), 0, 1, (("intelligence", 2),)),
        ("Zero Latency", "cyberware", (), 1, 0, (("speed", 2), ("reflex", 2))),
        ("Dream Router", "cyberware", (("tech", 2), ("stealth", 2)), 0, 0, (("intelligence", 2),)),
        ("Black ICE Heart", "cyberware", (("combat", 2),), 1, 1, ()),
        ("Oracle Thread", "cyberware", (("tech", 2), ("talk", 2)), 0, 0, (("intelligence", 2),)),
    ),
    "ghost": (
        ("Mothskin Wrap", "armor", (("stealth", 1),), 0, 1, ()),
        ("Silent Edge", "weapon", (), 1, 0, (("speed", 1),)),
        ("Shade Lens", "tool", (("stealth", 2),), 0, 0, ()),
        ("Slipstream Chip", "cyberware", (), 0, 0, (("reflex", 2),)),
        ("False Signal", "tool", (("stealth", 1), ("talk", 1)), 0, 0, ()),
        ("Mirage Wrap", "armor", (("stealth", 2),), 0, 1, ()),
        ("Night Needle", "weapon", (("combat", 1),), 2, 0, ()),
        ("Shadow Splicer", "tool", (("stealth", 2), ("tech", 1)), 0, 0, ()),
        ("Silhouette Frame", "armor", (("stealth", 2),), 0, 1, (("speed", 1),)),
        ("Phantom Edge", "weapon", (("combat", 2),), 1, 0, (("speed", 1),)),
        ("Vanishing Point", "cyberware", (("stealth", 3),), 0, 0, (("speed", 2),)),
        ("Mothwing Nerves", "cyberware", (), 1, 0, (("reflex", 2), ("speed", 1))),
        ("Silent Second Heart", "cyberware", (), 0, 2, (("reflex", 2),)),
        ("Nocturne Thread", "cyberware", (("stealth", 2), ("tech", 2)), 0, 0, (("intelligence", 2),)),
        ("Hush Engine", "cyberware", (("combat", 2), ("stealth", 1)), 1, 0, ()),
    ),
    "face": (
        ("Silverline Badge", "tool", (("talk", 2),), 0, 0, ()),
        ("Diplomat Shell", "armor", (("talk", 1),), 0, 1, ()),
        ("Stage Cane", "weapon", (("talk", 1),), 1, 0, ()),
        ("Empathy Lens", "cyberware", (("talk", 1),), 0, 0, (("intelligence", 1),)),
        ("Mask of Poise", "tool", (("talk", 1), ("stealth", 1)), 0, 0, ()),
        ("Velvet Resonator", "tool", (("talk", 3),), 0, 0, ()),
        ("Peacemaker Coat", "armor", (("talk", 1),), 0, 2, (("speed", -1),)),
        ("Encore Wand", "weapon", (("combat", 2),), 0, 0, ()),
        ("Public Trust Seal", "tool", (("talk", 2), ("medicine", 2)), 0, 0, ()),
        ("Curtain Call", "weapon", (("combat", 1), ("talk", 1)), 2, 0, ()),
        ("Command Chorus", "cyberware", (("talk", 3),), 0, 1, (("intelligence", 2),)),
        ("Diplomat's Halo", "cyberware", (("talk", 2), ("medicine", 2)), 0, 1, ()),
        ("Silver Tongue Matrix", "cyberware", (("talk", 3), ("stealth", 1)), 0, 0, (("speed", 2),)),
        ("Encore Heart", "cyberware", (("combat", 2),), 1, 1, ()),
        ("Echo of Velvet", "cyberware", (("talk", 2), ("tech", 2)), 0, 0, (("reflex", 2),)),
    ),
    "medic": (
        ("Triage Scanner", "tool", (("medicine", 2),), 0, 0, ()),
        ("Clinic Shell", "armor", (("medicine", 1),), 0, 1, ()),
        ("Rescue Rod", "weapon", (("medicine", 1),), 1, 0, ()),
        ("Pulse Reader", "cyberware", (("medicine", 1),), 0, 0, (("intelligence", 1),)),
        ("Calm Kit", "tool", (("medicine", 1), ("talk", 1)), 0, 0, ()),
        ("Rapid Response Vest", "armor", (), 0, 1, (("speed", 2),)),
        ("Field Surgeon Lens", "tool", (("medicine", 3),), 0, 0, ()),
        ("Stabilizer Rod", "weapon", (("combat", 2),), 0, 0, (("reflex", 1),)),
        ("Lifeline Console", "tool", (("medicine", 2), ("tech", 2)), 0, 0, ()),
        ("Guardian Scalpel", "weapon", (("medicine", 1),), 2, 0, (("speed", 1),)),
        ("Everpulse Heart", "cyberware", (("medicine", 3),), 0, 2, ()),
        ("Bloomfire Lattice", "cyberware", (("medicine", 2), ("talk", 2)), 0, 1, ()),
        ("Emergency Synapse", "cyberware", (("medicine", 2),), 0, 0, (("speed", 3), ("reflex", 1))),
        ("Guardian Bloodline", "cyberware", (("combat", 2),), 1, 1, ()),
        ("Mercy Cortex", "cyberware", (("medicine", 2), ("tech", 2)), 0, 0, (("intelligence", 2),)),
    ),
    "tech": (
        ("Relay Wrench", "tool", (("tech", 2),), 0, 0, ()),
        ("Cablebreaker Rod", "weapon", (("tech", 1),), 1, 0, ()),
        ("Workshop Shell", "armor", (("tech", 1),), 0, 1, ()),
        ("Diagnostic Eye", "cyberware", (("tech", 1),), 0, 0, (("intelligence", 1),)),
        ("Repair Probe", "tool", (("tech", 1), ("medicine", 1)), 0, 0, ()),
        ("Relay Hammer", "weapon", (), 2, 0, (("speed", 1),)),
        ("Surge Mesh", "armor", (), 0, 2, (("reflex", 1),)),
        ("Circuit Weaver", "tool", (("tech", 3),), 0, 0, ()),
        ("Workshop Matrix", "tool", (("tech", 2), ("medicine", 2)), 0, 0, ()),
        ("Overclock Rod", "weapon", (("combat", 2),), 1, 0, (("intelligence", 1),)),
        ("Foundry Cortex", "cyberware", (("tech", 3),), 0, 1, (("intelligence", 2),)),
        ("Forgeheart Spine", "cyberware", (("combat", 2),), 2, 0, ()),
        ("Solderblood Lattice", "cyberware", (("tech", 2), ("medicine", 2)), 0, 1, ()),
        ("Surgewalker Matrix", "cyberware", (), 0, 1, (("speed", 2), ("reflex", 2))),
        ("City Key", "cyberware", (("tech", 2), ("talk", 2)), 0, 0, (("intelligence", 2),)),
    ),
}

LEGENDARY_WEAPONS = {
    "solo": ("Dawncleaver", "weapon", (("combat", 2),), 3, 0, (("reflex", 1),)),
    "netrunner": ("Paradox Needle", "weapon", (("combat", 2), ("tech", 2)), 2, 0, ()),
    "ghost": ("Eclipse Edge", "weapon", (("combat", 2), ("stealth", 2)), 2, 0, (("speed", 1),)),
    "face": ("Curtain Sovereign", "weapon", (("combat", 2), ("talk", 2)), 2, 0, ()),
    "medic": ("Mercy Arc", "weapon", (("combat", 2), ("medicine", 2)), 2, 0, ()),
    "tech": ("Foundry Crown", "weapon", (("combat", 2), ("tech", 2)), 2, 0, (("intelligence", 1),)),
}

RARITIES = ("common",) * 5 + ("uncommon",) * 3 + ("rare",) * 2 + ("legendary",) * 6


def class_gear(gear_type):
    return {
        f"{role}_{name.lower().replace(' ', '_').replace(chr(39), '')}": gear_type(
            name, slot, 0, skills=skills, damage=damage, guard=guard, attributes=attrs,
            allowed_class=role, rarity=RARITIES[index], bonded=index >= 10,
        )
        for role, entries in CLASS_LOOT.items()
        for index, (name, slot, skills, damage, guard, attrs) in enumerate((*entries, LEGENDARY_WEAPONS[role]))
    }


def award_chapter_gear(state, eligible, gear_catalog, rng, milestone=None):
    """Personal nonduplicate drops and one story-bound relic before chapter five."""
    records = state.setdefault("gear_loot_awards", {})
    lines = []
    for member in eligible:
        chapter_key = str(state["chapter"]) if milestone is None else f"{state['chapter']}.{milestone}"
        key = f"{chapter_key}:{member}"
        if key in records:
            continue
        p = state["players"][member]
        candidates = {item: g for item, g in gear_catalog.items()
                      if g.allowed_class == p["class"].lower() and not g.bonded
                      and not p["inventory"].get(item, 0)
                      and not any(t.endswith(":" + member) and v == item for t, v in records.items())}
        if not candidates:
            records[key] = None
            continue
        roll = rng.randint(1, 100)
        rarity = "common" if roll <= 60 else "uncommon" if roll <= 90 else "rare"
        # Never repeat an earned item. If the tier runs out, another eligible tier can drop.
        pool = [i for i, g in candidates.items() if g.rarity == rarity] or list(candidates)
        item = pool[rng.randint(0, len(pool) - 1)]
        p["inventory"][item] = 1
        records[key] = item
        g = candidates[item]
        lines.append(f"<@{member}>: {g.label} [{g.rarity.title()}]")
    if milestone is None and state["chapter"] == 3 and not state.get("legendary_award") and eligible:
        winner = eligible[rng.randint(0, len(eligible) - 1)]
        p = state["players"][winner]
        pool = [i for i, g in gear_catalog.items() if g.bonded and g.allowed_class == p["class"].lower()]
        item = pool[rng.randint(0, len(pool) - 1)]
        p["inventory"][item] = 1
        state["legendary_award"] = {"member": winner, "item": item}
        lines.append(f"<@{winner}>: {gear_catalog[item].label} [Legendary; permanently neural-bound]. "
                     "It resonates with the City Core Guardian; equip it for a finale advantage.")
    return "\n".join(lines)
