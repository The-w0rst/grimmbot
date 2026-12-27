from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs.curse_cog import CurseCog
from src.curse_effects import CURSE_KEYWORDS, CURSE_RESPONSES
from src.nickname_effects import NicknameEffects, NicknameLedger
from src.persona_responses import ResponsePool


def make_cog(tmp_path):
    cog = CurseCog.__new__(CurseCog)
    cog.responses = ResponsePool()
    cog.curse_responses = list(CURSE_RESPONSES)
    cog.curse_keywords = dict(CURSE_KEYWORDS)
    cog.nicknames = NicknameEffects(NicknameLedger(tmp_path / "nicknames.sqlite3"))
    cog.admin_curses = ["Fish-Breath", "Captain Hairball", "Glitter-Paws"]
    cog.cursed_user_name = cog.cursed_user_id = None
    cog.daily_curses = {}
    return cog


def context(owner=False, protected=False):
    guild = NS(id=101, owner_id=1 if owner else 999, roles=[], channels=[],
               me=NS(guild_permissions=NS(manage_nicknames=True), top_role=10, id=998))
    member = NS(id=1, bot=False, name="Tester", display_name="Original",
                nick="Original", top_role=1,
                roles=[NS(name="Grimm's Shield")] if protected else [])

    async def edit(**kwargs):
        member.nick = kwargs["nick"]
        member.display_name = member.nick or member.name
    member.edit = AsyncMock(side_effect=edit)
    return NS(guild=guild, author=member, send=AsyncMock()), member


def test_original_pools_restored_and_shuffled():
    assert len(CURSE_RESPONSES) == 78
    assert all(len(lines) >= 2 for lines in CURSE_KEYWORDS.values())
    bag = ResponsePool()
    selections = [bag.choose("test", ["a", "b", "c"]) for _ in range(12)]
    assert all(a != b for a, b in zip(selections, selections[1:]))
    assert all(len(set(selections[i:i+3])) == 3 for i in range(0, 12, 3))


@pytest.mark.asyncio
async def test_self_curse_reroll_applies_distinct_effect_and_undo_survives_restart(tmp_path):
    cog = make_cog(tmp_path)
    ctx, member = context()
    await CurseCog.curse_me.callback(cog, ctx)
    first = cog.nicknames.ledger.get(ctx.guild.id, member.id)
    assert member.nick == first["applied_nick"]
    await CurseCog.curse_me.callback(cog, ctx)
    second = cog.nicknames.ledger.get(ctx.guild.id, member.id)
    assert second["label"] != first["label"]
    assert second["original_nick"] == "Original"
    assert member.nick == second["applied_nick"]
    fresh = make_cog(tmp_path)
    await CurseCog.uncurse_me.callback(fresh, ctx)
    assert member.nick == "Original"
    assert fresh.nicknames.ledger.get(ctx.guild.id, member.id) is None


@pytest.mark.asyncio
async def test_owner_and_protection_are_truthful(tmp_path):
    cog = make_cog(tmp_path)
    ctx, member = context(owner=True)
    await CurseCog.curse_me.callback(cog, ctx)
    member.edit.assert_not_awaited()
    assert cog.nicknames.ledger.get(ctx.guild.id, member.id)["label"] in cog.admin_curses
    assert "unchanged" in ctx.send.call_args.args[0]
    ctx, member = context(protected=True)
    await CurseCog.curse_me.callback(cog, ctx)
    member.edit.assert_not_awaited()
    assert "protected" in ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_undo_preserves_independent_nickname(tmp_path):
    cog = make_cog(tmp_path)
    ctx, member = context()
    await CurseCog.curse_me.callback(cog, ctx)
    member.nick = "Changed Independently"
    await CurseCog.uncurse_me.callback(cog, ctx)
    assert member.nick == "Changed Independently"
    assert member.edit.await_count == 1


@pytest.mark.asyncio
async def test_admin_curse_alias_checks_target_hierarchy(tmp_path):
    cog = make_cog(tmp_path)
    ctx, member = context()
    ctx.author = NS(id=888, top_role=5, guild_permissions=NS(administrator=True))
    member.top_role = 6
    await CurseCog.curse.callback(cog, ctx, member)
    assert "hierarchy" in ctx.send.call_args.args[0]
    member.edit.assert_not_awaited()
    member.top_role = 3
    await CurseCog.curse.callback(cog, ctx, member)
    member.edit.assert_awaited_once()
    assert "admin_curse" in CurseCog.curse.aliases


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["insult", "sushi", "flick", "hiss", "scratch", "pounce", "hairball", "nap"])
async def test_character_commands_do_not_repeat(tmp_path, name):
    cog = make_cog(tmp_path)
    ctx, _ = context()
    command = getattr(CurseCog, name)
    for _ in range(5):
        await command.callback(cog, ctx)
    lines = [call.args[0] for call in ctx.send.await_args_list]
    assert all(a != b for a, b in zip(lines, lines[1:]))
