"""Use server-specific artwork without hard-coded emoji IDs."""


def themed_emoji(guild, names, fallback):
    for name in names:
        for emoji in getattr(guild, 'emojis', []):
            if emoji.name == name and emoji.available and emoji.is_usable():
                return str(emoji)
    return fallback


def gift_emoji(guild, persona):
    return themed_emoji(guild, (f'{persona}_gift', 'gift', 'squad_gift'), '🎁')
