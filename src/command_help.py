"""Build complete Discord command menus from the commands actually loaded."""
from __future__ import annotations

import json
import logging
from pathlib import Path
import re

from src.command_routing import owner_for, admin_context


ROOT = Path(__file__).resolve().parents[1]
PREFIXES = {"grimm": "!", "bloom": "*", "curse": "?", "goon": "~"}
PUBLIC_PERSONAS = ("grimm", "bloom", "curse")
GOON_INFO = {"health", "allhealth", "ping", "permissions", "help", "menu", "helpall"}
PAGE_SIZE = 1800
logger = logging.getLogger(__name__)

# First-line usage summaries for commands that predate command docstrings.
DESCRIPTIONS = {
    "aipause": "Pause AI requests.", "airesume": "Resume AI requests.",
    "aiusage": "Report AI quota and usage.",
    "hug": "Send a hug.", "sing": "Sing a line.", "grimm": "Talk about Grimm.",
    "cheer": "Offer encouragement.", "sparkle": "Throw glitter and confetti.",
    "bloom": "Talk about Bloom.", "mood": "Show Bloom's current mood.",
    "improv": "Start a playful improv.", "squad": "Introduce the squad.",
    "boba": "Take a bubble tea break.", "compliment": "Give a compliment.",
    "curse": "Cast a curse or talk about Curse, depending on the character.",
    "whois_cursed": "Report the current cursed user.", "sushi": "Ask Curse for sushi.",
    "flick": "Flick Curse's tail.", "insult": "Receive a playful insult.",
    "hiss": "Hear Curse hiss.", "scratch": "Scratch a member playfully.",
    "curse_me": "Accept a random curse.", "uncurse_me": "Clear your curse.",
    "admin_curse": "Curse a member with a random harmless cosmetic effect.",
    "uncurse": "Clear a member's curse.",
    "roast": "Roast a member.", "goon": "Summon the Goon Squad.",
    "ominous": "Hear a gloomy warning.", "grimm_bloom": "Talk about Bloom.",
    "grimm_curse": "Talk about Curse.", "scythe": "Swing Grimm's scythe.",
    "shadow": "Summon a spooky shadow.", "flip": "Goon-flip a member.",
    "brood": "Watch Grimm brood.", "bone": "Ask for a bone.", "shield": "Stand guard for a member.",
    "gloom": "Share a gloomy line.", "lament": "Hear Grimm lament.",
    "bonk": "Playfully bonk a member.", "inventory": "Show inventory.",
    "cyberhelp": "Show the campaign's command guide.", "cybercreate": "Create and join with a character.",
    "cyberleave": "Leave the party.", "cyberfight": "Start a fight.", "cyberexplore": "Explore an encounter.",
    "cyberact": "Take a campaign action.", "cyberheal": "Use a medkit.", "cyberrest": "Rest the party.",
    "cyberchat": "Talk to the dungeon master.", "cybertalk": "Talk to a campaign character.",
    "cyberstatus": "Show the current campaign.", "cyberparty": "Show the party.",
    "cyberinventory": "Show inventory.", "cyberquest": "Show quest progress.", "cyberjournal": "Show the campaign journal.",
    "dj": "Show DJ controls.", "dj start": "Start the local DJ session.", "dj stop": "Stop the DJ session.",
    "dj like": "Like the current track.", "dj dislike": "Dislike the current track.",
    "dj skip": "Skip the current track.", "dj history": "Show recent DJ tracks.",
    "caption": "Caption an image.", "invert": "Invert an image.", "reactrole": "Set up a safe self-assignable reaction role.",
    "vibecheck": "Check the mood.", "rank": "Show XP rank.", "leaderboard": "Show the XP leaderboard.",
    "setupserver": "Show setup modes.", "setupserver preview": "Preview server changes.",
    "setupserver apply": "Apply a confirmed preview using its token.",
}


def _restriction(check):
    """Label user-authority checks without calling any command or cog checks."""
    name = getattr(check, "__qualname__", "").split(".<locals>")[0]
    if name in {"guild_only", "dm_only", "bot_has_permissions", "bot_has_guild_permissions", "bot_has_role", "bot_has_any_role"}:
        return None
    if name == "server_owner_only":
        return "server owner only"
    if name == "is_owner":
        return "bot owner only"
    if name in {"has_permissions", "has_guild_permissions"}:
        cells = dict(zip(check.__code__.co_freevars, (c.cell_contents for c in check.__closure__ or ())))
        perms = cells.get("perms", {})
        return ", ".join(key.replace("_", " ") for key, value in perms.items() if value) or "restricted"
    if name == "permission_check":
        # A role-gated member command is not an administrator-only command.
        if getattr(check, "configured_roles", ()):
            return None
        return "configured user access" if getattr(check, "configured_user_allowlist", False) else None
    return "restricted"


def _restrictions(command, persona):
    labels = set()
    current = command
    while current is not None:
        if getattr(current, "extras", {}).get("server_owner_only"):
            labels.add("server owner only")
        labels.update(label for check in current.checks if (label := _restriction(check)))
        current = current.parent
    if persona == "goon" and command.qualified_name not in GOON_INFO:
        labels.add("server administrator")
    return sorted(labels)


def _configured_access(command):
    notes = []
    current = command
    while current is not None:
        for check in current.checks:
            roles = getattr(check, "configured_roles", ())
            if roles:
                role_names = " or ".join(roles)
                notes.append(f"Requires {role_names} role or server admin/owner.")
                if getattr(check, "configured_user_allowlist", False):
                    notes.append("Configured users are also allowed.")
        current = current.parent
    if command.cooldown:
        rate = command.cooldown.rate
        notes.append(f"Cooldown: {rate} {'use' if rate == 1 else 'uses'} per {command.cooldown.per:g}s.")
    return " ".join(notes)


def _category(command):
    if command.cog is None:
        return "Character & utilities"
    name = command.cog.qualified_name.removesuffix("Cog")
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name) or "Commands"


def catalog(bot, persona, admin=False):
    """Return every enabled, routed command with current signatures and aliases."""
    items = []
    prefix = PREFIXES[persona]
    for command in bot.walk_commands():
        if not command.enabled or command.hidden or any(parent.hidden or not parent.enabled for parent in command.parents):
            continue
        root = command.root_parent or command
        if owner_for(prefix, root.name) != persona:
            continue
        restrictions = _restrictions(command, persona)
        if bool(restrictions) != admin:
            continue
        signature = command.signature.strip()
        usage = prefix + command.qualified_name + (" " + signature if signature else "")
        description = command.short_doc or DESCRIPTIONS.get(command.qualified_name) or f"Run {command.qualified_name.replace('_', ' ')}."
        access = _configured_access(command)
        if access:
            description += " " + access
        if command.cog and command.cog.qualified_name == "CyberpunkCampaignCog":
            description += (" DM Curse; explicit server and campaign channel IDs." if command.name == "cybertest"
                            else " DM Curse; select your owned campaign without numeric IDs." if command.name == "cybercheat"
                            else " Private DM to Curse only." if command.name == "cybersecret"
                            else " In #neon-goon-city.")
        aliases = [
            prefix + (command.full_parent_name + " " if command.parent else "") + alias + (" " + signature if signature else "")
            for alias in command.aliases
        ]
        items.append({"usage": usage, "description": description[:220], "category": _category(command),
                      "aliases": aliases, "restrictions": restrictions})
    return sorted(items, key=lambda item: (item["category"].lower(), item["usage"].lower()))


def _snapshot_path(persona):
    return ROOT / "config" / f"command-help-{persona}.local.json"


def publish_basic_catalog(bot, persona):
    """Make the last actually loaded public command list available to peer bots."""
    if persona not in PUBLIC_PERSONAS:
        return
    path = _snapshot_path(persona)
    tmp = path.with_suffix(".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(catalog(bot, persona), ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        logger.warning("Could not refresh %s command help snapshot", persona)


def _peer_catalog(persona):
    try:
        data = json.loads(_snapshot_path(persona).read_text(encoding="utf-8"))
        if not isinstance(data, list):
            return None
        # Snapshots are local metadata, not executable. Never show restricted entries here.
        return [item for item in data if isinstance(item, dict) and not item.get("restrictions")
                and all(isinstance(item.get(key), str) for key in ("usage", "description", "category"))
                and isinstance(item.get("aliases"), list)
                and item.get("restrictions") == []]
    except (OSError, ValueError):
        return None


def pages(persona, items, admin=False, snapshot=False):
    title = f"{persona.title()} | {'Administrator' if admin else 'Member'} help"
    if persona == "goon":
        title = f"Goon | {'Administrator' if admin else 'Status'} help (private Bot Logs)"
    lines = ["Arguments in <angle brackets> are required; [brackets] are optional. Member arguments accept @mentions."]
    if snapshot:
        lines.append("Last loaded command list; use the character's help command for the current list.")
    if admin:
        lines.append("Listed commands still enforce the indicated permission or ownership checks.")
    category = None
    for item in items:
        if category != item["category"]:
            category = item["category"]
            lines.append(f"\n**{category}**")
        line = f"`{item['usage']}` - {item['description']}"
        if item["aliases"]:
            line += " (aliases: " + ", ".join(f"`{alias}`" for alias in item["aliases"]) + ")"
        if item["restrictions"]:
            line += " [" + "; ".join(item["restrictions"]) + "]"
        lines.append(line[:1400])
    if not items:
        lines.append("No commands in this section are currently loaded.")
    chunks, chunk = [], ""
    for line in lines:
        if chunk and len(chunk) + len(line) + 1 > PAGE_SIZE:
            chunks.append(chunk)
            chunk = ""
        chunk += ("\n" if chunk else "") + line
    if chunk:
        chunks.append(chunk)
    return [f"**{title} ({index}/{len(chunks)})**\n{chunk}" for index, chunk in enumerate(chunks, 1)]


async def send_catalog(ctx, persona, admin=False):
    # These are also called from help aliases, so enforce the admin visibility gate here.
    if admin:
        if not getattr(getattr(ctx.author, "guild_permissions", None), "administrator", False) or not ctx.guild:
            return
    if persona == "goon" and not admin_context(ctx):
        return
    own = getattr(ctx.bot, "squad_persona", None) or ("goon" if getattr(ctx.bot, "is_squad_supervisor", False) else None)
    snapshot = own != persona
    if snapshot:
        if admin:
            return
        items = _peer_catalog(persona)
        if items is None:
            await ctx.send(f"{persona.title()}'s current command list is available via `{PREFIXES[persona]}help`.")
            return
    else:
        items = catalog(ctx.bot, persona, admin)
        if not admin:
            publish_basic_catalog(ctx.bot, persona)
    for page in pages(persona, items, admin, snapshot):
        await ctx.send(page)


async def send_all(ctx):
    """Show all three public character menus. Goon itself is always private."""
    for persona in PUBLIC_PERSONAS:
        await send_catalog(ctx, persona)
    if getattr(ctx.bot, "is_squad_supervisor", False) and admin_context(ctx):
        await send_catalog(ctx, "goon")
