from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from src.scene_audience import cosmetic_scene, eligible_scene_members, GENERIC_SCENE, MAX_SCENE_MEMBERS


def member(name, *, bot=False, status=discord.Status.online, view=True):
    return NS(display_name=name, bot=bot, status=status, view=view)


def scene(members):
    bot = NS(intents=NS(members=True, presences=True))
    guild = NS(id=7, members=members)
    channel = NS(guild=guild, permissions_for=lambda member: NS(view_channel=member.view))
    return bot, guild, channel


@pytest.mark.asyncio
async def test_scene_avoids_bots_invisible_members_pings_and_markdown():
    eligible = member("@everyone **actor**")
    bot, guild, channel = scene([eligible, member("hidden", view=False),
                                 member("robot", bot=True), member("offline", status=discord.Status.offline),
                                 member("unknown", status=None)])
    send = AsyncMock()
    await cosmetic_scene(send, bot, guild, channel, ["waves (cosmetic only)."])
    send.assert_awaited_once()
    message = send.call_args.args[0]
    assert "actor" in message and "\\*" in message and "@everyone" not in message
    assert all(name not in message for name in ("hidden", "robot", "offline", "unknown"))
    assert send.call_args.kwargs["allowed_mentions"].to_dict() == discord.AllowedMentions.none().to_dict()


@pytest.mark.asyncio
async def test_scene_is_bounded_and_generic_without_intent_or_audience():
    bot, guild, channel = scene([member(f"actor-{index}") for index in range(20)])
    send = AsyncMock()
    await cosmetic_scene(send, bot, guild, channel, ["waves."])
    assert len(send.call_args.args[0].splitlines()) == MAX_SCENE_MEMBERS
    send.assert_awaited_once()
    bot.intents.presences = False
    await cosmetic_scene(send, bot, guild, channel, ["waves."])
    assert send.call_args.args[0] == GENERIC_SCENE
    bot.intents.presences = True
    channel.permissions_for = Mock(side_effect=ValueError("permission unavailable"))
    await cosmetic_scene(send, bot, guild, channel, ["waves."])
    assert send.call_args.args[0] == GENERIC_SCENE


def test_other_guild_and_private_thread_cannot_supply_audience():
    bot, guild, channel = scene([member("actor")])
    channel.guild = NS(id=8)
    assert not eligible_scene_members(bot, guild, channel)
    thread = Mock(spec=discord.Thread)
    thread.guild = guild
    assert not eligible_scene_members(bot, guild, thread)
