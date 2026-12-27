"""Use server-specific artwork without hard-coded emoji IDs."""

import re


# Only curated, local squad expressions. An unavailable or role-restricted emoji
# never leaves a broken <:name:id> token in a message.
SIGNATURES = {
    "grimm": (("grimm_sunglasses", "grimm_skull"), "💀"),
    "bloom": (("bloom_flower", "bloom_love", "bloom_party"), "🌸"),
    "curse": (("curse_sushi",), "🍣"),
}

EXPRESSIONS = {
    # Bloom's welcome is floral even if that server has no floral custom asset.
    ("bloom", "flower"): (("bloom_flower", "bloom_blossom"), "🌸"),
    ("bloom", "care"): (("bloom_love", "squad_heart"), "💗"),
    ("bloom", "cheer"): (("bloom_cheers", "bloom_party", "bloom_laugh"), "🌸"),
    ("bloom", "sleep"): (("bloom_yawn", "bloom_tired"), "💤"),
    ("grimm", "care"): (("grimm_heart", "grimm_love"), "💀"),
    ("grimm", "gloom"): (("grimm_sad", "grimm_plead"), "💀"),
    ("grimm", "cheer"): (("grimm_party", "grimm_sunglasses"), "💀"),
    ("grimm", "angry"): (("grimm_angry", "grimm_flame"), "💀"),
}

# Preserve existing expressive lines instead of stacking extra emoji on top.
HAS_EMOJI = re.compile(
    r"<a?:[a-zA-Z0-9_]+:[0-9]+>|[\U0001F1E6-\U0001FAFF\u2600-\u27BF]"
)


def themed_emoji(guild, names, fallback):
    for name in names:
        for emoji in getattr(guild, "emojis", ()) or ():
            if emoji.name == name and emoji.available and emoji.is_usable():
                return str(emoji)
    return fallback


def gift_emoji(guild, persona):
    return themed_emoji(guild, (f"{persona}_gift", "gift", "squad_gift"), "🎁")


def character_emoji(guild, persona, expression="signature"):
    """Choose one usable emoji from this guild, or a characterful Unicode icon."""
    signature = SIGNATURES.get(persona)
    if signature is None:
        return ""
    names, fallback = EXPRESSIONS.get((persona, expression), signature)
    return themed_emoji(guild, names, fallback)


def character_line(guild, persona, line, expression="signature"):
    """Decorate a short personality message once, without changing its contents."""
    if not line or HAS_EMOJI.search(line) or len(line) > 1900:
        return line
    emoji = character_emoji(guild, persona, expression)
    return f"{line} {emoji}" if emoji else line


async def send_character(target, persona, line, expression="signature"):
    """Send through the existing context/channel with the same routing and permissions."""
    await target.send(character_line(getattr(target, "guild", None), persona, line, expression))
