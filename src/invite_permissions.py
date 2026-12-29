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
# Keep the numeric request masks dependency-free so install.py --preview works
# before discord.py is installed. Tests cross-check them against discord.py.
_BASIC = 379968
_VOICE = 36700160
_MANAGEMENT = 1099780071606 | (1 << 27)
PRESETS = {
    "basic": ("Basic chat", _BASIC),
    "voice": ("Chat + voice / DJ", _BASIC | _VOICE),
    "managed": ("Full server management + voice", _BASIC | _VOICE | _MANAGEMENT),
    "administrator": ("Administrator (unrestricted Discord permissions)", 8),
    "managed_text": ("Full server management, text only", _BASIC | _MANAGEMENT),
}
MANAGED_PRESETS = frozenset({"managed", "managed_text", "administrator"})
MATRIX = [
    ("Chat, embeds, games and basic commands", "All presets, in allowed channels"),
    ("Join voice, local DJ & music commands", "Voice, Managed, Administrator; FFmpeg + local audio"),
    ("Create channels / categories and rename server", "Managed Text, Managed, Administrator"),
    ("Create / assign roles and moderate members", "Managed Text, Managed, Administrator"),
    ("Optional gated Newcomer onboarding / Goons-Goonets access picker",
     "Managed Text, Managed, Administrator + Server Members Intent for Goon and Bloom"),
    ("30 zero-permission cosmetic roles", "Managed Text, Managed, Administrator; safe role hierarchy"),
    ("Optional bundled stickers and emojis", "Goon with Create Expressions; boost slots and explicit preview"),
    ("Optional server icon, splash and banner", "Goon with Manage Server; boost features and explicit preview"),
    ("Owner-confirmed message cleanup", "Managed Text, Managed, Administrator; separate exact preview"),
    ("Bypass channel permission overwrites", "Administrator only"),
]
PRESET_NOTES = {
    "basic": "No voice, automated role assignment, server layout management or cleanup.",
    "voice": "Voice/DJ available with FFmpeg and local audio; no automated role assignment, server layout management or cleanup.",
    "managed": "Role and layout management plus voice/DJ; only explicitly previewed setup or cleanup changes Discord.",
    "administrator": "Unrestricted access bypasses channel overwrites. Not required for normal setup, onboarding or cleanup.",
    "managed_text": "Role and layout management without voice/DJ permissions; appropriate for a text-only full squad.",
}


def invite_url(application_id, preset, include_expressions=False):
    if not application_id.isdigit():
        raise ValueError("Discord application ID must be numeric")
    permissions = PRESETS[preset][1]
    if include_expressions and preset in {"managed", "managed_text"}:
        permissions |= 1 << 43  # Create Expressions, optional Goon visual invite only.
    return "https://discord.com/oauth2/authorize?" + urlencode({
        "client_id": application_id, "scope": "bot", "permissions": permissions,
    })


def missing(perms, flags):
    return [flag for flag in flags if not getattr(perms, flag, False)]
