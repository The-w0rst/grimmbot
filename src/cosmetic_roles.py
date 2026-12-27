"""Reserved zero-permission role palettes for temporary persona nicknames."""

COSMETIC_ROLES = {
    "curse": (
        "Cursed", "Sushi Thief", "Chaos Magnet", "Yarn Menace",
        "Pillow Bandit", "Catnip Chaos", "Fishbait", "Pawprint Fugitive",
        "Hairball Herald", "Gremlin's Apprentice",
    ),
    "bloom": (
        "Bloom's Favorite", "Bloom's Sunshine", "Petal Pal", "Boba Buddy",
        "Flower Crown", "Encore Star", "Huggable Hero", "Garden Guardian",
        "Cheer Captain", "Bloom's Sweetheart",
    ),
    "grimm": (
        "Grimm's Mark", "Bone Buddy", "Graveyard Regular", "Scythe Sidekick",
        "Reaper's Apprentice", "Shadow Walker", "Doom Enthusiast", "Crypt Keeper",
        "Midnight Sentinel", "Gloom Club",
    ),
}

COSMETIC_ROLE_NAMES = frozenset(
    name.casefold() for palette in COSMETIC_ROLES.values() for name in palette
)

# Group the existing nickname labels by their fictional theme. Deliberately
# default to the character's generic mark for unknown/custom labels.
_LABEL_GROUPS = {
    "curse": (
        ("Fancy Fangs", "Soft Stepper", "Cloud Hopper", "Fent Sniffer"),
        ("Tuna Troublemaker", "Snack Thief", "Biscuit Bandit", "Bacon Beggar"),
        ("Glitter Magnet", "Glitter-Paws", "Dust Bunny", "Glitter Dodger", "Nickname Nuisance"),
        ("Yarn Chaser", "Sock Nibbler", "Sock Stealer", "Scarf Snuggler", "Noodle Cat"),
        ("Pillow Hog", "Nap Champ", "Spooky Snoozer", "Sleepy Sprite", "Sleepy Tail"),
        ("Fuzzy Brain", "Midnight Muncher", "Purr Monster", "Yawn Master", "Dream Chaser"),
        ("Fish-Breath", "Tuna Breath", "Sardine Breath"),
        ("Sneaky Paws", "Soggy Paws", "Shadow Sneaker", "Paw Licker", "Laser Dodger"),
        ("Captain Hairball", "Furball Frenzy", "Lint Licker", "Whisker Wiggler", "Sir Whiskers"),
        ("Meow Master", "Cranky Claws", "Couch Shredder", "Ghost Whisperer",
         "Cuddle Dodger", "Tail Biter", "Crate Hider", "Puzzle Whiskers", "Whisker Wizard"),
    ),
    "bloom": (
        ("Bloom Buddy",), ("Sunshine Sprout", "Starshine"), ("Petal Pal",),
        ("Boba Buddy",), ("Cosmic Flower", "Honey Blossom"),
        ("Glitterbug", "Sparkle Sprite"), ("Marshmallow", "Peach Puff"),
        ("Daisy Darling",), ("Confetti Cutie", "Rainbow Bean"), ("Sweet Pea",),
    ),
    "grimm": (
        ("Crooked cranium",), ("Bone-for-brains", "Lopsided bonehead"),
        ("Dusty dingbat", "Dust-covered dunce"), ("Shaky shinbone",),
        ("Creaky numbskull",), ("Moldy misfit",), ("Half-baked horror",),
        ("Walking pile of leftovers", "Wobbly wishbone"), ("Clattering fool",),
        ("Gloomy goon", "Rattle-boned scatterbrain", "Spineless clank"),
    ),
}

_LABEL_ROLES = {
    persona: {
        label.casefold(): role
        for role, labels in zip(COSMETIC_ROLES[persona], groups)
        for label in labels
    }
    for persona, groups in _LABEL_GROUPS.items()
}


def cosmetic_role(persona, label):
    """Choose a matching reserved role without granting protection or access."""
    return _LABEL_ROLES[persona].get(label.casefold(), COSMETIC_ROLES[persona][0])
