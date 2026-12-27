from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
import pytest
from discord.ext import commands

from cogs.character_bond_cog import CharacterBondCog
from src import character_bonds as bonds

START = datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp()


def test_opt_in_is_per_server_member_and_character_and_survives_restart(tmp_path):
    path = tmp_path / "bonds.sqlite3"
    store = bonds.CharacterBonds(path)
    assert store.get(1, 10, "grimm") is None
    assert not store.credit(1, 10, "grimm", "play", now=START)
    assert store.talk(1, 10, "grimm", now=START).status == "not_joined"
    assert store.join(1, 10, "grimm")
    assert store.credit(1, 10, "grimm", "play", now=START)
    assert not store.join(1, 10, "grimm")
    fresh = bonds.CharacterBonds(path)
    assert fresh.get(1, 10, "grimm").affinity == 1
    assert fresh.get(1, 10, "grimm").counters["play"] == 1
    assert fresh.get(1, 10, "bloom") is None
    assert fresh.get(2, 10, "grimm") is None
    assert fresh.get(1, 11, "grimm") is None
    assert fresh.join(2, 10, "grimm")
    assert fresh.join(1, 10, "bloom")
    assert fresh.join(1, 11, "grimm")
    assert fresh.leave(1, 10, "grimm")
    assert fresh.get(1, 10, "grimm") is None and not fresh.leave(1, 10, "grimm")
    assert fresh.get(2, 10, "grimm") is not None
    assert fresh.get(1, 10, "bloom") is not None
    assert fresh.get(1, 11, "grimm") is not None


def test_credit_cooldown_and_daily_cap_are_shared_and_durable(tmp_path):
    path = tmp_path / "bonds.sqlite3"
    store = bonds.CharacterBonds(path)
    store.join(1, 10, "curse")
    for index in range(bonds.DAILY_LIMIT):
        now = START + index * bonds.CREDIT_COOLDOWN
        assert store.credit(1, 10, "curse", "banter", now=now)
        assert not store.credit(1, 10, "curse", "play", now=now + 1)
    fresh = bonds.CharacterBonds(path)
    assert not fresh.credit(1, 10, "curse", "play", now=START + 10 * bonds.CREDIT_COOLDOWN)
    assert fresh.get(1, 10, "curse").affinity == bonds.DAILY_LIMIT
    assert fresh.credit(1, 10, "curse", "play", now=START + 86400)
    assert fresh.get(1, 10, "curse").day_count == 1
    # A clock adjustment backwards cannot earn another point or reset today's cap.
    assert not fresh.credit(1, 10, "curse", "play", now=START + 80000)


def test_affinity_has_lifetime_cap_and_achievements(tmp_path):
    store = bonds.CharacterBonds(tmp_path / "bonds.sqlite3")
    store.join(1, 10, "bloom")
    for day in range(20):
        for index in range(bonds.DAILY_LIMIT):
            now = START + day * 86400 + index * bonds.CREDIT_COOLDOWN
            store.credit(1, 10, "bloom", ("banter", "care", "play")[index % 3], now=now)
    profile = store.get(1, 10, "bloom")
    assert profile.affinity == bonds.MAX_AFFINITY == sum(profile.counters.values())
    assert "Squad legend" in profile.achievements and "Well-rounded" in profile.achievements
    assert profile.tier == "Squad legend"


def test_talk_shares_rewards_and_persists_its_own_cooldown(tmp_path):
    path = tmp_path / "bonds.sqlite3"
    store = bonds.CharacterBonds(path)
    store.join(1, 10, "grimm")
    assert store.credit(1, 10, "grimm", "care", now=START)
    talk = store.talk(1, 10, "grimm", now=START + 1)
    assert talk.status == "ok" and not talk.credited and talk.profile.affinity == 1
    fresh = bonds.CharacterBonds(path)
    talk = fresh.talk(1, 10, "grimm", now=START + 30)
    assert talk.status == "cooldown" and talk.wait_seconds == 31
    talk = fresh.talk(1, 10, "grimm", now=START + bonds.CREDIT_COOLDOWN)
    assert talk.status == "ok" and talk.credited and talk.profile.affinity == 2
    assert talk.profile.counters["conversation"] == 1
    assert not store.credit(1, 10, "grimm", "play", now=START + bonds.CREDIT_COOLDOWN + 1)


def test_two_store_instances_cannot_double_credit(tmp_path):
    path = tmp_path / "bonds.sqlite3"
    one, two = bonds.CharacterBonds(path), bonds.CharacterBonds(path)
    one.join(1, 10, "curse")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda store: store.credit(1, 10, "curse", "play", now=START), (one, two)))
    assert sorted(results) == [False, True]
    assert one.get(1, 10, "curse").affinity == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("persona,prefix", [("grimm", "!"), ("bloom", "*"), ("curse", "?")])
async def test_real_registered_command_callbacks_and_scripted_personalization(tmp_path, monkeypatch, persona, prefix):
    now = [START]
    monkeypatch.setattr(bonds.time, "time", lambda: now[0])
    store = bonds.CharacterBonds(tmp_path / "bonds.sqlite3")
    bot = commands.Bot(command_prefix=prefix, intents=discord.Intents.none(), help_command=None)
    bot.squad_persona = persona
    async with bot:
        cog = CharacterBondCog(bot, store)
        await bot.add_cog(cog)
        ctx = NS(guild=NS(id=1, emojis=[]), author=NS(id=10, bot=False), send=AsyncMock(),
                 message=NS(content="private message that must never persist"))
        for command in ("bond", "bond join", "bond leave", "bond talk", "bond status", "bond achievements", "bond privacy"):
            assert bot.get_command(command) is not None
        assert bot.get_command("bond badges") is bot.get_command("bond achievements")
        await bot.get_command("bond").callback(cog, ctx)
        assert f"{prefix}bond join" in ctx.send.call_args.args[0]
        await bot.get_command("bond status").callback(cog, ctx)
        assert "Not opted in" in ctx.send.call_args.args[0]
        await bot.get_command("bond join").callback(cog, ctx)
        assert "No raw messages" in ctx.send.call_args.args[0]
        assert store.get(1, 10, persona).affinity == 0
        for index in range(5):
            assert store.credit(1, 10, persona, "care", now=now[0])
            now[0] += bonds.CREDIT_COOLDOWN
        await bot.get_command("bond talk").callback(cog, ctx)
        assert store.get(1, 10, persona).affinity == 6
        text = ctx.send.call_args.args[0]
        assert "+1 affinity: 6/100" in text and text.endswith({"grimm": "💀", "bloom": "🌸", "curse": "🍣"}[persona])
        if persona == "bloom":
            assert "garden" in text.lower() or "warm-and-fuzzy" in text.lower()
        await bot.get_command("bond talk").callback(cog, ctx)
        assert "60 second(s)" in ctx.send.call_args.args[0]
        await bot.get_command("bond achievements").callback(cog, ctx)
        assert "Familiar face" in ctx.send.call_args.args[0]
        await bot.get_command("bond leave").callback(cog, ctx)
        assert store.get(1, 10, persona) is None


@pytest.mark.asyncio
async def test_completion_only_allowed_opted_in_commands_no_message_content(tmp_path):
    path = tmp_path / "bonds.sqlite3"
    store = bonds.CharacterBonds(path)
    cog = CharacterBondCog(NS(squad_persona="bloom"), store)
    ctx = NS(guild=NS(id=1), author=NS(id=10, bot=False), command=NS(qualified_name="hug"),
             message=NS(content="SECRET_MESSAGE_NOT_FOR_STORAGE"), kwargs={"private": "SECRET_ARGUMENT_NOT_FOR_STORAGE"})
    await cog.on_command_completion(ctx)
    assert store.get(1, 10, "bloom") is None
    store.join(1, 10, "bloom")
    for name in ("kick", "giftpreview", "bond talk", "nickname", "ask", "poll", "cybercreate", "help"):
        ctx.command.qualified_name = name
        await cog.on_command_completion(ctx)
    assert store.get(1, 10, "bloom").affinity == 0
    ctx.command.qualified_name = "hug"
    ctx.author.bot = True
    await cog.on_command_completion(ctx)
    ctx.author.bot = False
    ctx.guild = None
    await cog.on_command_completion(ctx)
    assert store.get(1, 10, "bloom").affinity == 0
    ctx.guild = NS(id=1)
    await cog.on_command_completion(ctx)
    assert store.get(1, 10, "bloom").affinity == 1
    assert store.get(1, 10, "bloom").counters["care"] == 1
    assert not hasattr(cog, "on_message")
    assert b"SECRET_MESSAGE_NOT_FOR_STORAGE" not in path.read_bytes()
    assert b"SECRET_ARGUMENT_NOT_FOR_STORAGE" not in path.read_bytes()


@pytest.mark.asyncio
async def test_departure_cleanup_only_own_scope(tmp_path):
    store = bonds.CharacterBonds(tmp_path / "bonds.sqlite3")
    for guild, member, persona in ((1, 10, "bloom"), (1, 11, "bloom"), (2, 10, "bloom"), (1, 10, "curse")):
        store.join(guild, member, persona)
    cog = CharacterBondCog(NS(squad_persona="bloom"), store)
    await cog.on_member_remove(NS(id=10, bot=False, guild=NS(id=1)))
    assert store.get(1, 10, "bloom") is None
    assert store.get(1, 10, "curse") is not None
    await cog.on_guild_remove(NS(id=1))
    assert store.get(1, 11, "bloom") is None
    assert store.get(2, 10, "bloom") is not None
    assert store.get(1, 10, "curse") is not None


def test_shared_persona_routing_with_registration(monkeypatch):
    from src import command_routing as routing

    # The parent integrates this isolated cog into all three PERSONA_COGS
    # entries; test that identical root commands route by persona prefix.
    with monkeypatch.context() as m:
        for persona in bonds.PERSONAS:
            current = routing.PERSONA_COGS[persona]
            m.setitem(routing.PERSONA_COGS, persona,
                      current if "character_bond_cog" in current else current + ("character_bond_cog",))
        routing.shared_commands.cache_clear()
        assert routing.owner_for("!", "bond") == "grimm"
        assert routing.owner_for("*", "bond") == "bloom"
        assert routing.owner_for("?", "bond") == "curse"
    routing.shared_commands.cache_clear()
