"""Privileged intent requirements for the selected bot and feature.

This module intentionally has no discord.py or network dependency. A requested
local flag, a Developer Portal grant, and a connected Gateway session are three
different observations. Channel permissions and role hierarchy are separate.
"""
from dataclasses import dataclass


PERSONAS = ("GRIMM", "BLOOM", "CURSE", "GOON")
TOKEN_FIELDS = {base: f"{base}_DISCORD_TOKEN" if base != "GOON" else "DISCORD_TOKEN" for base in PERSONAS}
LABELS = {"message_content": "Message Content", "members": "Server Members", "presences": "Presence"}


@dataclass(frozen=True)
class Feature:
    label: str
    intents: tuple[str, ...]
    cogs: str
    fallback: str = ""


# Groups are small enough for terminal output; these are actual loaded cog
# capabilities rather than whole-bot labels or a claim about Discord roles.
COMMON = (
    Feature("Prefix commands, help and basic games", ("message_content",), "all prefix-command cogs"),
)
PERSONA_COMMON = (
    Feature("Opt-in relationships and collectibles", ("message_content",), "character_bond_cog / collection_cog"),
    Feature("Welcome/farewell and departure cleanup", ("members",), "welcome_cog / character_bond_cog",
            "startup greetings and explicit leave still work"),
    Feature("Roster-based gifts and member-name lookup", ("members",), "persona gift cogs / member converters",
            "cache-based results may be partial; direct member actions still depend on safe lookup"),
)
SPECIFIC = {
    "GRIMM": (
        Feature("Trivia, XP, local events and squad scenes", ("message_content",),
                "trivia_cog / xp_cog / local_events_cog / squad_scene_cog"),
    ),
    "BLOOM": (
        Feature("Local audio, DJ and queue commands", ("message_content",), "music_cog / dj_cog",
                "voice permissions and audio dependencies also required"),
        Feature("Reminders, polls and Starboard text", ("message_content",),
                "reminder_cog / polls_cog / starboard_cog"),
    ),
    "CURSE": (
        Feature("Campaign, story controls, shop and tags", ("message_content",),
                "cyberpunk_campaign_cog / campaign_welcome_cog / tag_cog"),
        Feature("Campaign whisper departure cleanup", ("members",), "cyberpunk_campaign_cog",
                "explicit opt-out and scoped campaign checks still work"),
        Feature("Optional online-member roleplay scenes", ("members", "presences"), "curse_cog",
                "ordinary roleplay and campaign run without presence data"),
    ),
    "GOON": (
        Feature("Layout preview, cleanup and moderation commands", ("message_content",),
                "server_setup_cog / server_cleanup_cog / moderation_cog",
                "gated setup also needs a verifiable roster"),
        Feature("Verified roster for gated setup, member join/leave logging", ("members",),
                "server_setup_cog / logging_cog", "basic previews need no full member roster"),
    ),
}


def selected_bases(required):
    return tuple(base for base in PERSONAS if TOKEN_FIELDS[base] in required)


def requested_flags(base, values):
    """Effective requests made at startup, not inferred permissions or grants."""
    base = base.upper()
    if base not in PERSONAS:
        raise ValueError("Unknown persona")
    members = str(values.get(f"{base}_MEMBERS_INTENT", "false")).lower() == "true"
    # Only Curse has any presence-dependent scene. Never request presence
    # implicitly, even on older installations lacking the new option.
    presence = (base == "CURSE" and members
                and str(values.get("CURSE_PRESENCES_INTENT", "false")).lower() == "true")
    return {"message_content": True, "members": members, "presences": presence}


def active_flags(intents):
    """Read a bot's actual local Gateway configuration (not Portal approval)."""
    return {key: bool(getattr(intents, key, False)) for key in LABELS}


def presence_scene_available(bot):
    flags = active_flags(getattr(bot, "intents", None))
    return flags["members"] and flags["presences"]


def features(base):
    base = base.upper()
    return COMMON + (PERSONA_COMMON if base != "GOON" else ()) + SPECIFIC[base]


def flag_row(base, requested, portal=None, *, connected=False):
    """A compact summary with the source of each observation stated."""
    parts = []
    for flag, label in LABELS.items():
        state = "ON" if requested.get(flag) else "OFF"
        if portal is not None:
            allowed = portal.get(flag)
            grant = "granted" if allowed is True else "not granted" if allowed is False else "unknown"
            state += f" / Portal {grant}"
        parts.append(f"{label} {state}")
    scope = "connected Gateway configuration" if connected else "local configuration"
    if portal is None and not connected:
        scope += "; Portal not checked"
    return f"{base.title()} ({scope}): " + "; ".join(parts)


def feature_rows(base, requested, portal=None, *, connected=False):
    """Explain limitations without representing prerequisites as full readiness."""
    rows = []
    for feature in features(base):
        disabled = [LABELS[key] for key in feature.intents if not requested.get(key)]
        blocked = [LABELS[key] for key in feature.intents
                   if portal is not None and portal.get(key) is False]
        if disabled:
            status = "LIMITED (local " + ", ".join(disabled) + " OFF)"
        elif blocked:
            status = "BLOCKED (Portal " + ", ".join(blocked) + " not granted)"
        elif connected or (portal is not None and all(portal.get(key) is True for key in feature.intents)):
            status = "INTENT PREREQUISITES MET"
        else:
            status = "UNVERIFIED (Portal not confirmed)"
        if feature.fallback and not status.startswith("INTENT PREREQUISITES"):
            status += "; " + feature.fallback
        rows.append(f"{feature.label} [{feature.cogs}]: {status}")
    return rows


def profile_rows(required, values):
    lines = []
    for base in selected_bases(required):
        requested = requested_flags(base, values)
        lines += [flag_row(base, requested), *feature_rows(base, requested)]
    if "DISCORD_TOKEN" in required:
        lines.append("Full-squad gated arrival: Goon needs Members for roster verification; "
                     "Bloom is the default bot assigning arrivals and needs Members plus role access.")
    return lines
