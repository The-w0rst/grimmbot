"""Bounded, non-pinging audience selection for optional cosmetic scenes."""
import random

import discord

from src.intent_diagnostics import presence_scene_available


MAX_SCENE_MEMBERS = 3
GENERIC_SCENE = "The cartoon chaos fades; the scene stays generic and cosmetic only."


def safe_scene_name(member):
    return discord.utils.escape_mentions(discord.utils.escape_markdown(
        " ".join(str(member.display_name).split())[:80]
    ))


def eligible_scene_members(bot, guild, channel):
    """Select only known online people who can read the exact output channel.

    Private thread membership adds another access check beyond permissions_for;
    avoid all threaded scenes rather than guessing their actual audience.
    """
    if (not presence_scene_available(bot) or not getattr(guild, "id", None) or channel is None
            or isinstance(channel, discord.Thread)
            or getattr(getattr(channel, "guild", None), "id", None) != getattr(guild, "id", None)):
        return []
    eligible = []
    for member in getattr(guild, "members", ()):
        if (getattr(member, "bot", True) or getattr(member, "status", None)
                not in (discord.Status.online, discord.Status.idle, discord.Status.dnd)):
            continue
        try:
            if not channel.permissions_for(member).view_channel:
                continue
        except (AttributeError, TypeError, ValueError):
            continue
        eligible.append(member)
    return random.sample(eligible, min(MAX_SCENE_MEMBERS, len(eligible)))


async def cosmetic_scene(send, bot, guild, channel, responses):
    """Send one bounded, cosmetic-only scene message; no pings or mutations."""
    members = eligible_scene_members(bot, guild, channel)
    lines = [
        f"{safe_scene_name(member)} {random.choice(responses).format(minutes=random.randint(1, 3))}"
        for member in members
    ]
    await send("\n".join(lines) if lines else GENERIC_SCENE,
               allowed_mentions=discord.AllowedMentions.none())
