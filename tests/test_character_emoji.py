from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
import socketio
from discord.ext import tasks

from cogs import welcome_cog
from src.command_routing import handle_work_safe_chatter
from src.custom_emoji import character_emoji, character_line
from src.persona_responses import ResponsePool


class Emoji:
    def __init__(self, name, available=True, usable=True):
        self.name = name
        self.available = available
        self.usable = usable

    def is_usable(self):
        return self.usable

    def __str__(self):
        return f"<:{self.name}:123>"


def test_local_usable_emoji_and_unicode_fallback():
    guild = NS(emojis=[
        Emoji("grimm_sunglasses"), Emoji("bloom_love"), Emoji("curse_sushi", available=False),
    ])
    assert character_emoji(guild, "grimm") == "<:grimm_sunglasses:123>"
    assert character_emoji(guild, "bloom", "care") == "<:bloom_love:123>"
    assert character_emoji(guild, "bloom", "flower") == "🌸"
    assert character_emoji(guild, "curse") == "🍣"
    guild.emojis = [Emoji("curse_sushi", usable=False)]
    assert character_emoji(guild, "curse") == "🍣"
    assert character_emoji(None, "grimm") == "💀"
    assert character_emoji(None, "bloom") == "🌸"
    assert character_emoji(guild, "goon") == ""


def test_decorate_without_duplicate_emoji_or_long_messages():
    guild = NS(emojis=[Emoji("curse_sushi")])
    assert character_line(guild, "curse", "The sushi tax is due.") == "The sushi tax is due. <:curse_sushi:123>"
    assert character_line(guild, "curse", "I want sushi. 🍣") == "I want sushi. 🍣"
    assert character_line(guild, "curse", "Mine. <:curse_sushi:123>") == "Mine. <:curse_sushi:123>"
    assert character_line(None, "grimm", "Already decorated. 🖤") == "Already decorated. 🖤"
    line = "x" * 2000
    assert character_line(guild, "curse", line) == line


@pytest.mark.asyncio
async def test_three_character_startup_and_join_icons(monkeypatch):
    guild = NS(id=123, me=NS(), roles=[], emojis=[
        Emoji("grimm_sunglasses"), Emoji("curse_sushi"), Emoji("bloom_love"),
    ])
    channel = NS(send=AsyncMock(), permissions_for=lambda _: NS(send_messages=True))
    playground = NS(send=AsyncMock(), permissions_for=lambda _: NS(send_messages=True))
    monkeypatch.setattr(welcome_cog, "configured_text_channel", lambda g, key, fallback: playground if key == "bot-playground" else channel)
    monkeypatch.setattr(welcome_cog, "assign_newcomer", AsyncMock())
    member = NS(bot=False, display_name="Tester", guild=guild)
    expected = {
        "grimm": "<:grimm_sunglasses:123>", "bloom": "🌸", "curse": "<:curse_sushi:123>",
    }
    for persona, icon in expected.items():
        channel.send.reset_mock()
        playground.send.reset_mock()
        cog = welcome_cog.WelcomeCog(NS(squad_persona=persona, guilds=[guild]))
        await cog.on_ready()
        await cog.on_ready()
        await cog.on_member_join(member)
        await cog.on_member_remove(member)
        lines = [call.args[0] for call in channel.send.await_args_list]
        startup_lines = [call.args[0] for call in playground.send.await_args_list]
        assert len(lines) == 2 and len(startup_lines) == 1
        assert all(line.endswith(icon) for line in lines + startup_lines)
    guild.emojis.append(Emoji("bloom_flower"))
    channel.send.reset_mock()
    playground.send.reset_mock()
    bloom = welcome_cog.WelcomeCog(NS(squad_persona="bloom", guilds=[guild]))
    await bloom.on_ready()
    assert playground.send.call_args.args[0].endswith("<:bloom_flower:123>")
    channel.send.assert_not_awaited()
    playground.send.reset_mock()
    goon = welcome_cog.WelcomeCog(NS(squad_persona="goon", guilds=[guild]))
    await goon.on_ready()
    await goon.on_member_join(member)
    channel.send.assert_not_awaited()
    playground.send.assert_not_awaited()
    channel.permissions_for = lambda _: NS(send_messages=False)
    playground.permissions_for = lambda _: NS(send_messages=False)
    blocked = welcome_cog.WelcomeCog(NS(squad_persona="curse", guilds=[guild]))
    await blocked.on_ready()
    await blocked.on_member_join(member)
    channel.send.assert_not_awaited()
    playground.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_personality_commands_use_curated_art_when_available(monkeypatch):
    monkeypatch.setattr(socketio.Client, "connect", lambda *a, **k: None)
    monkeypatch.setattr(tasks.Loop, "start", lambda *a, **k: None)
    from cogs.grimm_cog import GrimmCog
    from cogs.bloom_cog import BloomCog
    from cogs.curse_cog import CurseCog

    guild = NS(emojis=[Emoji("grimm_sunglasses"), Emoji("bloom_love"), Emoji("curse_sushi")])
    ctx = NS(send=AsyncMock(), guild=guild)
    grimm = GrimmCog.__new__(GrimmCog)
    bloom = BloomCog.__new__(BloomCog)
    curse = CurseCog.__new__(CurseCog)
    for cog in (grimm, bloom, curse):
        cog.responses = ResponsePool()
    curse.curse_keywords = {"sushi": ["Sushi is mine."]}
    await grimm.shadow.callback(grimm, ctx)
    await bloom.hug.callback(bloom, ctx)
    await curse.sushi.callback(curse, ctx)
    lines = [call.args[0] for call in ctx.send.await_args_list]
    assert lines[0].endswith("<:grimm_sunglasses:123>")
    assert lines[1].endswith("<:bloom_love:123>")
    assert lines[2].endswith("<:curse_sushi:123>")


@pytest.mark.asyncio
async def test_work_safe_chatter_keeps_single_reply_and_uses_emoji(monkeypatch):
    from src import command_routing as routing

    chan = NS(name="non-gooning", send=AsyncMock())
    msg = NS(channel=chan, id=1, guild=NS(emojis=[Emoji("curse_sushi")]))
    monkeypatch.setattr(routing, "random_chatter_owner", lambda _: "curse")
    monkeypatch.setattr(routing, "claim_passive", AsyncMock(return_value=True))
    assert await handle_work_safe_chatter(msg, "bloom")
    assert await handle_work_safe_chatter(msg, "grimm")
    assert await handle_work_safe_chatter(msg, "curse")
    chan.send.assert_awaited_once()
    assert chan.send.call_args.args[0] in {
        f"{line} <:curse_sushi:123>" for line in routing.WORK_SAFE_LINES["curse"]
    }
