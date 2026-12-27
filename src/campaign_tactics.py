"""Original fictional D20 tactics; standard combat retains its original rules."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Style:
    accuracy: int = 0
    damage: int = 0
    protection: int = 0


STYLES = {
    "standard": Style(),
    "aimed": Style(accuracy=2, damage=-1),
    "guarded": Style(accuracy=-1, damage=-1, protection=2),
    "burst": Style(accuracy=-2, damage=2, protection=-1),
}


@dataclass(frozen=True)
class Pattern:
    label: str
    counter: str
    explanation: str


PATTERNS = {
    "opening": Pattern("Exposed hologram", "aimed", "Aimed recovers its 1-point damage penalty."),
    "surge": Pattern("Charged pulse", "guarded", "Guarded gains 1 extra damage reduction."),
    "fracture": Pattern("Fractured ward", "burst", "Burst recovers 1 point of its accuracy penalty."),
}
# All three patterns cycle. The chapter and boss phase determine the opening;
# a read-only preview shows exactly which applies to the next exchange.
CYCLES = (
    ("opening", "surge", "fracture"),
    ("surge", "fracture", "opening"),
    ("fracture", "opening", "surge"),
    ("surge", "opening", "fracture"),
    ("fracture", "surge", "opening"),
)


def pattern_for(chapter, boss=False, exchange=0):
    return PATTERNS[CYCLES[chapter][(int(boss) + exchange) % 3]]


def style_for(name, pattern):
    base = STYLES[name]
    if pattern.counter != name:
        return base
    if name == "aimed":
        return Style(base.accuracy, base.damage + 1, base.protection)
    if name == "guarded":
        return Style(base.accuracy, base.damage, base.protection + 1)
    if name == "burst":
        return Style(base.accuracy + 1, base.damage, base.protection)
    return base


def hit_chance(dc, bonus):
    """Exact percentage including natural-1 miss and natural-20 hit."""
    return 5 * sum(roll == 20 or (roll != 1 and roll + bonus >= dc) for roll in range(1, 21))


def tactics_lines(chapter, boss, exchange, dc, bonus, damage, guard, retaliation=0, reflex_guard=0):
    pattern = pattern_for(chapter, boss, exchange)
    lines = [f"Next telegraph: **{pattern.label}**. {pattern.explanation}",
             f"D20 vs DC {dc}; natural 1 misses, natural 20 hits and adds 2 damage."]
    for name in STYLES:
        style = style_for(name, pattern)
        accuracy = bonus + style.accuracy
        low, high = max(1, 2 + damage + style.damage), max(1, 6 + damage + style.damage)
        reaction = reflex_guard if name == "guarded" else 0
        incoming_low = max(1, 1 + chapter // 2 - guard - style.protection + retaliation - reaction)
        incoming_high = max(1, 3 + chapter // 2 - guard - style.protection + retaliation - reaction)
        lines.append(f"{name}: {hit_chance(dc, accuracy)}% hit (d20{accuracy:+d}); "
                     f"{low}–{high} damage (+2 on natural 20); "
                     f"{incoming_low}–{incoming_high} incoming if foe survives.")
    lines.append("Use ?cyberfight <standard|aimed|guarded|burst>. Grimm's active ward can further reduce one hit.")
    return "\n".join(lines)
