"""Explicit ownership of public persona commands and private supervisor controls."""
from pathlib import Path
import asyncio
import sqlite3
import ast
import hashlib
from functools import lru_cache
import logging
import os
import random

import discord

from src.custom_emoji import character_line
from src.custom_trigger import custom_trigger_exists, trigger_name

ROOT = Path(__file__).resolve().parents[1]
PREFIX_PERSONA = {'!': 'grimm', '*': 'bloom', '?': 'curse'}
COMMAND_PREFIXES = ('!', '*', '?', '~')
GOON_COGS = ('admin_cog', 'ai_usage_cog', 'audit_cog', 'health_cog', 'logging_cog',
             'moderation_cog', 'permissions_cog', 'reaction_roles_cog', 'role_management_cog', 'server_setup_cog',
             'owner_gift_cog', 'server_cleanup_cog')
PERSONA_COGS = {
    'grimm': ('grimm_cog', 'grimm_extra_cog', 'fun_cog', 'judge_cog', 'image_cog', 'trivia_cog',
              'utility_cog', 'xp_cog', 'squad_scene_cog', 'help_cog', 'gpt_cog', 'welcome_cog', 'nickname_cleanup_cog',
              'collection_cog', 'character_bond_cog', 'local_events_cog'),
    'bloom': ('bloom_cog', 'judge_cog', 'announcement_cog', 'music_cog', 'dj_cog', 'polls_cog', 'reminder_cog', 'starboard_cog',
              'api_integration_cog', 'sentiment_cog', 'gpt_cog', 'welcome_cog', 'nickname_cleanup_cog', 'collection_cog', 'character_bond_cog'),
    'curse': ('curse_cog', 'judge_cog', 'cyberpunk_campaign_cog', 'campaign_welcome_cog', 'custom_commands_cog', 'tag_cog', 'goon_cog',
              'gpt_cog', 'welcome_cog', 'nickname_cleanup_cog', 'collection_cog', 'character_bond_cog'),
}


@lru_cache(maxsize=None)
def command_names(path, decorator_owner):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    names = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
            continue
        for dec in node.decorator_list:
            if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                    and dec.func.attr in {'command', 'group'} and isinstance(dec.func.value, ast.Name)
                    and dec.func.value.id == decorator_owner):
                name = next((arg.value.value for arg in dec.keywords if arg.arg == 'name' and isinstance(arg.value, ast.Constant)), node.name)
                names.add(str(name).lower())
                for arg in dec.keywords:
                    if arg.arg == 'aliases' and isinstance(arg.value, (ast.List, ast.Tuple)):
                        names.update(str(el.value).lower() for el in arg.value.elts if isinstance(el, ast.Constant))
    return frozenset(names)


def standalone_commands(persona):
    if persona not in PREFIX_PERSONA.values():
        return frozenset()
    return command_names(ROOT / f'{persona}_bot.py', 'bot')


@lru_cache(maxsize=None)
def shared_commands(persona):
    modules = GOON_COGS if persona == 'goon' else PERSONA_COGS[persona]
    return frozenset().union(*(command_names(ROOT / 'cogs' / f'{name}.py', 'commands') for name in modules))


def owner_for(prefix, command):
    command = (command or '').lower()
    if prefix == '~':
        return 'goon'
    persona = PREFIX_PERSONA.get(prefix)
    if persona and command in standalone_commands(persona) | shared_commands(persona):
        return persona
    if command in shared_commands('goon'):
        return 'goon'
    for owner in PERSONA_COGS:
        if command in shared_commands(owner):
            return owner
    return 'goon'


async def load_persona_cogs(bot, persona):
    bot.squad_persona = persona
    logger = logging.getLogger(__name__)
    for name in PERSONA_COGS[persona]:
        removed = []
        for cmd_name in command_names(ROOT / 'cogs' / f'{name}.py', 'commands'):
            command = bot.get_command(cmd_name)
            if command and command not in removed:
                bot.remove_command(command.name)
                removed.append(command)
        try:
            await bot.load_extension(f'cogs.{name}')
        except Exception as exc:
            for command in removed:
                if bot.get_command(command.name) is None:
                    bot.add_command(command)
            logger.warning('Could not load %s for %s: %s', name, persona, type(exc).__name__)


def private_logs(guild):
    """Require a verified staff/squad-only text channel, not just @everyone deny.

    Discord combines role grants, so a private-looking channel can still be
    visible to ordinary members or a directly granted member. Administrators
    and the owner bypass channel restrictions by design. Unresolvable explicit
    grants fail closed rather than trusting incomplete member caches.
    """
    from src.server_layout import configured_text_channel
    try:
        channel = configured_text_channel(guild, 'bot-logs', 'bot-logs')
        if (channel is None or channel.type != discord.ChannelType.text
                or channel.guild.id != guild.id or channel.permissions_for(guild.default_role).view_channel):
            return None
        if guild.me is None:
            return None
        roles = {role.id: role for role in guild.roles}
        staff = [role.id for role in guild.roles if role.name.casefold() == 'staff']
        staff_id = staff[0] if len(staff) == 1 else None
        bot_ids = {guild.me.id}
        # These IDs are local installer-verified Discord applications. Permit
        # their explicit grants even if a bot member is not currently cached.
        for persona in ('GRIMM', 'BLOOM', 'CURSE', 'GOON'):
            value = os.getenv(f'{persona}_APPLICATION_ID', '')
            if value.isdigit():
                bot_ids.add(int(value))

        def trusted_role(role):
            managed_bot = (getattr(role, 'managed', False)
                           and getattr(getattr(role, 'tags', None), 'bot_id', None) in bot_ids)
            return role.id == staff_id or role.permissions.administrator or managed_bot

        # Inspect all actual roles, not only template names. Fixes leaks via
        # Goons/Member/cosmetic roles or a previously private custom role.
        for role in roles.values():
            if not trusted_role(role) and channel.permissions_for(role).view_channel:
                return None

        for target, overwrite in channel.overwrites.items():
            if overwrite.view_channel is not True:
                continue
            if target.id in roles:
                if not trusted_role(roles[target.id]):
                    return None
                continue
            member = guild.get_member(target.id)
            if member is None and isinstance(target, discord.Member):
                member = target
            if target.id == guild.owner_id:
                continue
            if target.id in bot_ids and (member is None or member.bot):
                continue
            if member is not None and not member.bot and (
                    member.guild_permissions.administrator
                    or staff_id in {role.id for role in member.roles}):
                continue
            return None
        return channel
    except (AttributeError, KeyError, OSError, TypeError, ValueError):
        # Broken mappings or unavailable permission data never authorize
        # management commands; only setup can repair a missing safe channel.
        return None


def admin_context(ctx):
    guild = getattr(ctx, 'guild', None)
    author = getattr(ctx, 'author', None)
    if guild is None or author is None or getattr(author, 'bot', False):
        return False
    if not getattr(getattr(author, 'guild_permissions', None), 'administrator', False):
        return False
    channel = private_logs(guild)
    if channel is not None:
        return ctx.channel.id == channel.id
    # A fresh server has no private management channel yet. Only setup can bootstrap it.
    command = getattr(ctx, 'command', None)
    return getattr(getattr(command, 'root_parent', None) or command, 'name', '') == 'setupserver'


def public_chatter_allowed(message, *, allow_custom=False):
    guild = getattr(message, 'guild', None)
    channel = getattr(message, 'channel', None)
    if not guild or not channel or getattr(message.author, 'bot', False):
        return False
    from src.member_channels import pending_arrival
    if pending_arrival(guild, message.author):
        return False
    if getattr(channel, 'name', '').casefold() in {'bot-logs', 'neon-goon-city', 'neon-hall-of-heroes'}:
        return False
    if any(matches_channel(channel, key, name) for key, name in (
            ("campaign", "neon-goon-city"), ("campaign-log", "neon-hall-of-heroes"),
            ("welcome", "new-here"), ("starboard", "starboard"), ("bot-logs", "bot-logs"))):
        return False
    text = message.content.strip()
    if text.startswith(COMMAND_PREFIXES):
        return bool(allow_custom and text.startswith("?") and trigger_name(text))
    # All independent persona processes consult the same ignored local map.
    # An exact bare custom trigger belongs to Curse, not random/keyword chatter.
    return allow_custom or not custom_trigger_exists(guild.id, text)


def random_chatter_owner(message_id):
    """One stable 15% roll shared by the three independent persona processes."""
    digest = hashlib.sha256(str(message_id).encode("ascii")).digest()
    if int.from_bytes(digest[:4], "big") % 10000 >= 1500:
        return None
    return ("grimm", "bloom", "curse")[int.from_bytes(digest[4:8], "big") % 3]


WORK_SAFE_LINES = {
    "grimm": ("The crypt is surprisingly peaceful today.", "Even the reaper needs a coffee break.", "Carry on, mortals."),
    "bloom": ("Sending good vibes your way!", "Who's having a good day? I hope you are!", "Remember to stretch and drink water!"),
    "curse": ("The sushi tax is due.", "I could be napping instead.", "Someone bring tuna. This is official cat business."),
}


def matches_channel(channel, key, name):
    from src.server_layout import configured_text_channel
    if getattr(channel, "name", "").casefold() == name:
        return True
    guild = getattr(channel, "guild", None)
    if guild is None:
        return False
    target = configured_text_channel(guild, key, name)
    return target is not None and target.id == channel.id


async def claim_passive(message):
    """Durably reserve one unsolicited reply across the squad, never a command."""
    from src.squad_events import claim_ambient
    guild_id = getattr(getattr(message, "guild", None), "id", None)
    if guild_id is None:
        return False
    try:
        return await asyncio.to_thread(claim_ambient, guild_id)
    except (OSError, sqlite3.Error):
        logging.getLogger(__name__).warning("Passive chatter pacing unavailable; suppressing automatic reply.")
        return False


async def handle_work_safe_chatter(message, persona):
    """Keep member chat clean; reserve welcome and life-updates for their purpose."""
    channel = message.channel
    if (matches_channel(channel, "welcome", "new-here") or matches_channel(channel, "starboard", "starboard")
            or matches_channel(channel, "campaign-log", "neon-hall-of-heroes")):
        return True
    if not matches_channel(channel, "non-gooning", "non-gooning"):
        return False
    if random_chatter_owner(message.id) == persona and await claim_passive(message):
        line = random.choice(WORK_SAFE_LINES[persona])
        await message.channel.send(character_line(getattr(message, "guild", None), persona, line))
    return True
