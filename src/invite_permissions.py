"""Discord OAuth invitation presets and capability explanations.

These are permission requests for an invite link, not permissions changed by
the installer. Actual access depends on channel overrides and role hierarchy.
"""
from urllib.parse import urlencode

# Values correspond to the flags listed here; tested against discord.py.
BASIC_FLAGS = (
    "view_channel", "send_messages", "read_message_history", "embed_links",
    "attach_files", "add_reactions", "use_external_emojis",
)
VOICE_FLAGS = ("connect", "speak", "use_voice_activation")
MANAGEMENT_FLAGS = (
    "manage_messages", "moderate_members", "kick_members", "ban_members",
    "manage_roles", "manage_channels", "manage_guild", "view_audit_log", "manage_nicknames",
)
PRESETS = {
    "basic": ("Basic chat", 379968),
    "voice": ("Chat + voice / DJ", 379968 | 36700160),
    "managed": ("Full server management + voice", 379968 | 36700160 | (1099780071606 | (1 << 27))),
    "administrator": ("Administrator (unrestricted Discord permissions)", 8),
}
MATRIX = [
    ("Chat, embeds, games and basic commands", "Basic and higher"),
    ("Join voice, local DJ & music commands", "Voice, Managed, Administrator"),
    ("Create channels / categories and rename server", "Managed, Administrator"),
    ("Create / assign roles and moderate members", "Managed, Administrator"),
    ("Bypass channel permission overwrites", "Administrator only"),
]


def invite_url(application_id, preset):
    if not application_id.isdigit():
        raise ValueError("Discord application ID must be numeric")
    return "https://discord.com/oauth2/authorize?" + urlencode({
        "client_id": application_id, "scope": "bot", "permissions": PRESETS[preset][1],
    })


def missing(perms, flags):
    return [flag for flag in flags if not getattr(perms, flag, False)]
