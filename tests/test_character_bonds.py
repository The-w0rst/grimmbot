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


def test_existing_database_schema_migrates_without_reset(tmp_path):
    import sqlite3
    from contextlib import closing

    path = tmp_path / "legacy.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE character_bonds (
            guild_id TEXT NOT NULL, member_id TEXT NOT NULL,
            persona TEXT NOT NULL,
            affinity INTEGER NOT NULL DEFAULT 0, banter INTEGER NOT NULL DEFAULT 0,
            care INTEGER NOT NULL DEFAULT 0, play INTEGER NOT NULL DEFAULT 0,
            conversation INTEGER NOT NULL DEFAULT 0, day TEXT NOT NULL DEFAULT '',
            day_count INTEGER NOT NULL DEFAULT 0, last_credit REAL, last_talk REAL,
            PRIMARY KEY(guild_id, member_id, persona)
        )""")
        db.execute("""INSERT INTO character_bonds(guild_id,member_id,persona,affinity,banter)
                      VALUES('1','10','grimm',15,15)""")
    store = bonds.CharacterBonds(path)
    existing = store.get(1, 10, "grimm")
    assert existing.affinity == 15 and existing.counters["banter"] == 15
    assert existing.branch is None and not existing.completed_scenes
    assert existing.character_title == "Trusted Goon"
    assert store.choose_branch(1, 10, "grimm", "rival") == "ok"
    assert bonds.CharacterBonds(path).get(1, 10, "grimm").branch == "rival"


def test_scene_data_has_distinct_complete_branches_and_choices():
    from src.character_social import BRANCHES, SCENES

    for persona in bonds.PERSONAS:
        branches = BRANCHES[persona]
        scenes = SCENES[persona]
        assert len(branches) == 3 and len(scenes) == 9
        assert len({scene.slug for scene in scenes}) == len(scenes)
        assert len({scene.keepsake for scene in scenes}) == len(scenes)
        for branch in branches:
            branch_scenes = [scene for scene in scenes if scene.branch == branch.slug]
            assert {scene.minimum for scene in branch_scenes} == {0, 15, 35}
        for scene in scenes:
            assert scene.choices[0] != scene.choices[1]
            assert scene.outcomes[0] != scene.outcomes[1]
            assert all(category in bonds.CATEGORIES for category in scene.categories)


def test_scene_shares_limits_and_isolation_and_keepsake_is_unique(tmp_path):
    from src.character_social import get_scene

    path = tmp_path / "bonds.sqlite3"
    store = bonds.CharacterBonds(path)
    assert store.scene(1, 10, "curse", "sushi-tax", "a", now=START).status == "not_joined"
    store.join(1, 10, "curse")
    assert store.scene(1, 10, "curse", "missing-sushi", "a", now=START).status == "locked"
    assert store.scene(1, 10, "curse", "sushi-tax", "raw args not saved", now=START).status == "invalid"
    first = store.scene(1, 10, "curse", "sushi-tax", "a", now=START)
    assert first.status == "ok" and first.credited and first.new_keepsake
    assert first.profile.completed_scenes == ("sushi-tax",)
    assert first.profile.keepsakes == (get_scene("curse", "sushi-tax").keepsake,)
    assert first.profile.counters["care"] == 1
    fresh = bonds.CharacterBonds(path)
    assert fresh.talk(1, 10, "curse", now=START + 30).status == "cooldown"
    assert fresh.scene(1, 10, "curse", "sushi-tax", "b", now=START + 30).status == "cooldown"
    repeated = fresh.scene(1, 10, "curse", "sushi-tax", "b", now=START + 60)
    assert repeated.status == "ok" and not repeated.credited and not repeated.new_keepsake
    assert repeated.profile.keepsakes == first.profile.keepsakes
    assert fresh.scene(1, 10, "curse", "sushi-tax", "b", now=START + 300).credited
    assert fresh.get(1, 10, "curse").counters["banter"] == 1
    assert fresh.get(1, 10, "bloom") is None and fresh.get(2, 10, "curse") is None
    assert fresh.get(1, 11, "curse") is None
    assert fresh.leave(1, 10, "curse") and fresh.join(1, 10, "curse")
    assert not fresh.get(1, 10, "curse").keepsakes
    assert b"raw args not saved" not in path.read_bytes()


def test_concurrent_same_scene_cannot_duplicate_completion_or_affinity(tmp_path):
    path = tmp_path / "bonds.sqlite3"
    first, second = bonds.CharacterBonds(path), bonds.CharacterBonds(path)
    first.join(1, 10, "bloom")
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(
            lambda store: store.scene(1, 10, "bloom", "lost-companion", "a", now=START), (first, second)
        ))
    assert {result.status for result in results} == {"ok", "cooldown"}
    assert sum(result.new_keepsake for result in results) == 1
    assert sum(result.credited for result in results) == 1
    assert first.get(1, 10, "bloom").affinity == 1


def test_preferred_branch_switch_does_not_grant_badges_or_reset_progress(tmp_path):
    store = bonds.CharacterBonds(tmp_path / "bonds.sqlite3")
    store.join(1, 10, "grimm")
    assert store.choose_branch(1, 10, "grimm", "rival") == "locked"
    assert store.choose_branch(1, 10, "grimm", "merchant") == "invalid"
    assert store.choose_branch(1, 11, "grimm", "rival") == "not_joined"
    for day in range(3):
        for index in range(6):
            assert store.credit(1, 10, "grimm", "play", now=START + day * 86400 + index * 300)
    assert store.choose_branch(1, 10, "grimm", "rival") == "ok"
    assert not store.get(1, 10, "grimm").branch_badges["rival"]
    result = store.scene(1, 10, "grimm", "reaper-trial", "a", now=START + 3 * 86400)
    assert result.profile.branch_badges["rival"] == ("Scythe Sidekick",)
    assert "Scythe Sidekick" in result.profile.achievements
    assert store.choose_branch(1, 10, "grimm", "confidant") == "ok"
    switched = store.get(1, 10, "grimm")
    assert switched.branch == "confidant" and switched.affinity == result.profile.affinity
    assert switched.keepsakes == result.profile.keepsakes
    assert switched.branch_badges == result.profile.branch_badges
    assert store.choose_branch(1, 10, "grimm", None) == "ok"
    assert store.get(1, 10, "grimm").branch is None


def test_scene_keepsakes_are_still_attainable_after_affinity_cap(tmp_path):
    store = bonds.CharacterBonds(tmp_path / "bonds.sqlite3")
    store.join(1, 10, "bloom")
    for day in range(20):
        for index in range(6):
            store.credit(1, 10, "bloom", "play", now=START + day * 86400 + index * 300)
    assert store.get(1, 10, "bloom").affinity == 100
    for index, slug in enumerate(("lost-companion", "emergency-picnic", "garden-rescue")):
        result = store.scene(1, 10, "bloom", slug, "a", now=START + 20 * 86400 + index * 60)
        assert result.status == "ok" and result.new_keepsake and not result.credited
    profile = result.profile
    assert profile.branch_badges["caretaker"] == ("Huggable Hero", "Garden Guardian", "Bloom's Blessing")
    assert profile.character_title == "Bloom's Favorite"
    assert profile.affinity == 100 and len(profile.keepsakes) == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("persona,prefix,slug", [
    ("grimm", "!", "reaper-trial"), ("bloom", "*", "lost-companion"), ("curse", "?", "sushi-tax")
])
async def test_social_registered_commands_tree_scene_and_squad(tmp_path, monkeypatch, persona, prefix, slug):
    monkeypatch.setattr(bonds.time, "time", lambda: START)
    store = bonds.CharacterBonds(tmp_path / "bonds.sqlite3")
    bot = commands.Bot(command_prefix=prefix, intents=discord.Intents.none(), help_command=None)
    bot.squad_persona = persona
    async with bot:
        cog = CharacterBondCog(bot, store)
        await bot.add_cog(cog)
        ctx = NS(guild=NS(id=1, emojis=[]), author=NS(id=10, bot=False), send=AsyncMock())
        for name in ("tree", "branch", "scene", "activity", "keepsakes", "squad"):
            assert bot.get_command("bond " + name) is not None
        assert bot.get_command("bond activity") is bot.get_command("bond scene")
        await bot.get_command("bond tree").callback(cog, ctx)
        assert "Not opted in" in ctx.send.call_args.args[0]
        store.join(1, 10, persona)
        await bot.get_command("bond tree").callback(cog, ctx)
        assert "relationship tree" in ctx.send.call_args.args[0]
        assert len(ctx.send.call_args.args[0]) < 2000
        await bot.get_command("bond scene").callback(cog, ctx)
        assert f"{prefix}bond scene {slug}" in ctx.send.call_args.args[0]
        assert len(ctx.send.call_args.args[0]) < 2000
        await bot.get_command("bond scene").callback(cog, ctx, slug)
        assert f"{prefix}bond scene {slug} a" in ctx.send.call_args.args[0]
        assert f"{prefix}bond scene {slug} b" in ctx.send.call_args.args[0]
        assert not store.get(1, 10, persona).keepsakes
        await bot.get_command("bond scene").callback(cog, ctx, slug, "a")
        assert "New cosmetic keepsake" in ctx.send.call_args.args[0]
        await bot.get_command("bond keepsakes").callback(cog, ctx)
        assert store.get(1, 10, persona).keepsakes[0] in ctx.send.call_args.args[0]
        await bot.get_command("bond squad").callback(cog, ctx)
        assert "Squad Family" in ctx.send.call_args.args[0] and "not opted in" in ctx.send.call_args.args[0]
        assert store.squad_scores(1, 10) == {persona: 1}
        assert store.squad_scores(1, 11) == {} and store.squad_scores(2, 10) == {}


@pytest.mark.asyncio
async def test_squad_family_title_requires_all_three_high_bonds(tmp_path):
    store = bonds.CharacterBonds(tmp_path / "bonds.sqlite3")
    for persona in bonds.PERSONAS:
        store.join(1, 10, persona)
        for day in range(12):
            for index in range(6):
                store.credit(1, 10, persona, "play", now=START + day * 86400 + index * 300)
    cog = CharacterBondCog(NS(squad_persona="curse"), store)
    ctx = NS(guild=NS(id=1, emojis=[]), author=NS(id=10, bot=False), send=AsyncMock())
    await cog.squad.callback(cog, ctx)
    assert "**Squad Family**" in ctx.send.call_args.args[0]
    store.leave(1, 10, "grimm")
    await cog.squad.callback(cog, ctx)
    assert "**Squad Family**" not in ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_bond_sqlite_contention_does_not_block_discord_event_loop(tmp_path):
    import asyncio
    import sqlite3
    from contextlib import closing

    path = tmp_path / "bonds.sqlite3"
    store = bonds.CharacterBonds(path)
    store.join(1, 10, "grimm")
    cog = CharacterBondCog(NS(squad_persona="grimm"), store)
    ctx = NS(guild=NS(id=1, emojis=[]), author=NS(id=10, bot=False), send=AsyncMock())
    with closing(sqlite3.connect(path)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        command = asyncio.create_task(cog.status.callback(cog, ctx))
        try:
            # The default SQLite timeout is five seconds. The Discord loop
            # must continue running while the worker waits for the lock.
            await asyncio.sleep(0.05)
            assert not command.done()
            ctx.send.assert_not_awaited()
        finally:
            lock.rollback()
        await asyncio.wait_for(command, timeout=2)
    assert "0/100 affinity" in ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_concurrent_lazy_database_initialization_runs_once_off_loop(tmp_path, monkeypatch):
    import asyncio
    import threading
    import cogs.character_bond_cog as cog_module

    event_loop = threading.get_ident()
    constructors = []

    def create():
        constructors.append(threading.get_ident())
        return bonds.CharacterBonds(tmp_path / "bonds.sqlite3")

    monkeypatch.setattr(cog_module, "CharacterBonds", create)
    cog = CharacterBondCog(NS(squad_persona="grimm"))
    contexts = [
        NS(guild=NS(id=1, emojis=[]), author=NS(id=number, bot=False), send=AsyncMock())
        for number in (10, 11, 12)
    ]
    await asyncio.gather(*(cog.join.callback(cog, ctx) for ctx in contexts))
    assert len(constructors) == 1 and constructors[0] != event_loop
    assert all("opted in" in ctx.send.call_args.args[0] for ctx in contexts)
    assert all(cog.store.get(1, member, "grimm") is not None for member in (10, 11, 12))
