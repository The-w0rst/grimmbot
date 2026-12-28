"""Fictional, single-use campaign inventory items; no real-world effects."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Consumable:
    label: str
    price: int
    cap: int
    category: str
    description: str
    heal: int = 0


CONSUMABLES = {
    "repair_patch": Consumable("repair patch", 3, 5, "health", "heals 3 HP", 3),
    "medkit": Consumable("medkit", 6, 5, "health", "heals 6 HP", 6),
    "trauma_kit": Consumable("trauma kit", 10, 3, "health", "heals 10 HP", 10),
    "glitch_chip": Consumable("Glitch Chip", 7, 2, "sabotage", "one fictional accuracy penalty; private consent rules"),
    "flame_patch": Consumable("Flame Patch", 7, 2, "sabotage", "one fictional nonlethal flare; private consent rules"),
    "glitch_brick": Consumable("Glitch Brick", 10, 1, "sabotage", "one fictional group disruption; private consent rules"),
    "rubber_duck": Consumable("Rubber Duck", 1, 3, "novelty", "squeaks dramatically; no gameplay bonus"),
    "neon_confetti": Consumable("Neon Confetti", 1, 3, "novelty", "a silly holographic cloud; no gameplay bonus"),
}

HEALTH_ITEMS = tuple(key for key, item in CONSUMABLES.items() if item.category == "health")
SABOTAGE_ITEMS = tuple(key for key, item in CONSUMABLES.items() if item.category == "sabotage")


def consumable_price_lines(category=None):
    return [f"{key} — {item.label}: {item.price} credits; {item.description}; cap {item.cap}."
            for key, item in CONSUMABLES.items() if category is None or item.category == category]


def available_healing(player):
    return [key for key in HEALTH_ITEMS if player["inventory"].get(key, 0)]


def sabotage_state(state):
    return state.setdefault("private_sabotage", {"consent": {}, "used": {}, "targeted": {}, "pending": {}, "npc": {}})
