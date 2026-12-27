import asyncio
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
import pytest
from discord.ext import tasks

from cogs.curse_cog import CurseCog
from src.nickname_effects import DURATION, NicknameEffects, NicknameLedger
from src.persona_responses import ResponsePool


class Role:
    def __init__(self, identifier=11, name="Cursed", position=1, permissions=None):
        self.id = identifier
        self.name = name
        self.position = position
        self.permissions = permissions if permissions is not None else discord.Permissions.none()
        self.managed = False

    def is_default(self):
        return False

    def __ge__(self, other):
        return self.position >= other.position

    def __lt__(self, other):
        return self.position < other.position


def context(guild_id=1, nick=None, owner=False, cursed_role=False):
    role = Role()
    guild = NS(id=guild_id, owner_id=10 if owner else 99,
               me=NS(id=98, top_role=Role(98, "Bot", 20), guild_permissions=NS(manage_nicknames=True, manage_roles=True)),
               roles=[role], channels=[], unavailable=False)
    member = NS(id=10, bot=False, guild=guild, top_role=Role(10, "Member", 2),
                name="username", display_name=nick or "Global Display", nick=nick, status=discord.Status.online,
                roles=[role] if cursed_role else [])
    guild.members = [member]
    guild.fetch_member = AsyncMock(return_value=member)
    guild.get_member = lambda identifier: member if identifier == member.id else None
    guild.get_role = lambda identifier: role if identifier == role.id else None

    async def edit(**kwargs):
        member.nick = kwargs["nick"]
        member.display_name = member.nick or "Global Display"

    async def add_role(assigned, **kwargs):
        member.roles.append(assigned)

    async def remove_role(assigned, **kwargs):
        member.roles.remove(assigned)

    member.edit = AsyncMock(side_effect=edit)
    member.add_roles = AsyncMock(side_effect=add_role)
    member.remove_roles = AsyncMock(side_effect=remove_role)
    return NS(guild=guild, author=member, send=AsyncMock()), member, role


def service(tmp_path):
    return NicknameEffects(NicknameLedger(tmp_path / "nicknames.sqlite3"))


@pytest.mark.asyncio
async def test_actual_grimm_and_bloom_commands_share_exclusive_undo(tmp_path):
    from cogs.grimm_cog import GrimmCog
    from cogs.bloom_cog import BloomCog

    ctx, member, _ = context()
    grimm, bloom = GrimmCog.__new__(GrimmCog), BloomCog.__new__(BloomCog)
    for cog in (grimm, bloom):
        cog.responses = ResponsePool()
        cog.nicknames = service(tmp_path)
    await grimm.nickname.callback(grimm, ctx)
    first = member.nick
    assert first.endswith("Global Display") and first != "Global Display"
    labels = {grimm.nicknames.ledger.get(ctx.guild.id, member.id)["label"]}
    for _ in range(14):
        await grimm.nickname.callback(grimm, ctx)
        record = grimm.nicknames.ledger.get(ctx.guild.id, member.id)
        labels.add(record["label"])
        assert record["original_nick"] is None
        assert record["display_name"] == "Global Display"
        assert member.nick == record["applied_nick"] and len(member.nick) <= 32
    assert len(labels) == 15
    previous = member.nick
    await bloom.nickname.callback(bloom, ctx)
    assert member.nick == previous and "Grimm" in ctx.send.call_args.args[0]
    await bloom.unnickname.callback(bloom, ctx)
    assert member.nick == previous
    await grimm.unnickname.callback(grimm, ctx)
    assert member.nick is None
    await bloom.nickname.callback(bloom, ctx)
    assert member.nick.endswith("Global Display")
    assert bloom.nicknames.ledger.get(ctx.guild.id, member.id)["persona"] == "bloom"
    await bloom.unnickname.callback(bloom, ctx)
    assert member.nick is None


@pytest.mark.asyncio
async def test_authority_and_guild_isolation(tmp_path):
    effects = service(tmp_path)
    ctx, member, _ = context()
    actor = NS(id=12, top_role=Role(12, "Admin", 10), guild_permissions=NS(administrator=False))
    message = await effects.apply(ctx.guild, actor, member, "grimm", "Bonehead")
    assert "hierarchy" in message
    member.edit.assert_not_awaited()
    actor.guild_permissions.administrator = True
    actor.top_role.position = 1
    assert "hierarchy" in await effects.apply(ctx.guild, actor, member, "grimm", "Bonehead")
    actor.top_role.position = 10
    await effects.apply(ctx.guild, actor, member, "grimm", "Bonehead")
    assert member.nick.startswith("Bonehead ")
    other_ctx, other, _ = context(guild_id=2)
    await effects.apply(other_ctx.guild, other, other, "bloom", "Glitterbug")
    assert other.nick.startswith("Glitterbug ")
    assert effects.ledger.get(1, member.id)["persona"] == "grimm"
    assert effects.ledger.get(2, other.id)["persona"] == "bloom"
    assert "hierarchy" in await effects.apply(ctx.guild, actor, other, "grimm", "No")


@pytest.mark.asyncio
async def test_expiry_after_restart_and_manual_edit_preservation(tmp_path, monkeypatch):
    from src import nickname_effects

    now = [1000.0]
    monkeypatch.setattr(nickname_effects.time, "time", lambda: now[0])
    ctx, member, _ = context(nick="My Server Name")
    effects = service(tmp_path)
    await effects.apply(ctx.guild, member, member, "grimm", "Bonehead")
    assert member.nick == "Bonehead My Server Name"
    assert effects.ledger.get(1, member.id)["expires_at"] == now[0] + DURATION
    now[0] += DURATION + 1
    fresh = service(tmp_path)
    assert fresh.ledger.get(1, member.id) is None  # no expired curse banter
    await fresh.expire_due(NS(get_guild=lambda _: ctx.guild))
    assert member.nick == "My Server Name" and not fresh.ledger.expired()
    await fresh.apply(ctx.guild, member, member, "bloom", "Glitterbug")
    member.nick = "Independent human edit"
    now[0] += DURATION + 1
    await fresh.expire_due(NS(get_guild=lambda _: ctx.guild))
    assert member.nick == "Independent human edit" and not fresh.ledger.expired()


@pytest.mark.asyncio
async def test_cross_process_lease_and_failed_restore_are_recoverable(tmp_path, monkeypatch):
    from src import nickname_effects

    now = [2000.0]
    monkeypatch.setattr(nickname_effects.time, "time", lambda: now[0])
    ctx, member, _ = context()
    first, second = service(tmp_path), service(tmp_path)
    started, proceed = asyncio.Event(), asyncio.Event()

    async def edit(**kwargs):
        started.set()
        await proceed.wait()
        member.nick = kwargs["nick"]

    member.edit = AsyncMock(side_effect=edit)
    pending = asyncio.create_task(first.apply(ctx.guild, member, member, "grimm", "Bonehead"))
    await started.wait()
    assert "right now" in await second.apply(ctx.guild, member, member, "bloom", "Petal")
    proceed.set()
    await pending
    assert member.nick.startswith("Bonehead ")
    now[0] += DURATION + 1
    ctx.guild.me.guild_permissions.manage_nicknames = False
    await second.expire_due(NS(get_guild=lambda _: ctx.guild))
    assert member.nick.startswith("Bonehead ") and first.ledger.expired()
    ctx.guild.me.guild_permissions.manage_nicknames = True
    await second.expire_due(NS(get_guild=lambda _: ctx.guild))
    assert member.nick is None and not first.ledger.expired()


@pytest.mark.asyncio
@pytest.mark.parametrize("preexisting", [False, True])
async def test_pet_role_cleanup_only_owns_roles_actually_added(tmp_path, monkeypatch, preexisting):
    from cogs import curse_cog

    ctx, member, role = context(cursed_role=preexisting)
    monkeypatch.setattr(tasks.Loop, "start", lambda *a, **k: None)
    monkeypatch.setattr(curse_cog.random, "random", lambda: .99)
    cog = CurseCog(NS(user=NS(id=98)))
    cog.nicknames = service(tmp_path)
    await CurseCog.pet.callback(cog, ctx)
    record = cog.nicknames.ledger.get(ctx.guild.id, member.id)
    assert record["persona"] == "curse"
    assert member.nick == record["applied_nick"]
    assert record["role_id"] == (None if preexisting else str(role.id))
    assert role in member.roles
    fresh = service(tmp_path)
    await fresh.clear(ctx.guild, member, member, "curse")
    assert member.nick is None
    assert (role in member.roles) is preexisting
    assert member.remove_roles.await_count == (0 if preexisting else 1)


@pytest.mark.asyncio
async def test_unsafe_role_not_granted_and_protected_target_blocked(tmp_path):
    effects = service(tmp_path)
    ctx, member, role = context()
    role.permissions = discord.Permissions(manage_channels=True)
    await effects.apply(ctx.guild, member, member, "curse", "Whiskers", grant_cursed_role=True)
    member.add_roles.assert_not_awaited()
    assert effects.ledger.get(1, member.id)["role_id"] is None
    await effects.clear(ctx.guild, member, member, "curse")
    member.roles.append(Role(name="Grimm's Shield"))
    result = await effects.apply(ctx.guild, member, member, "curse", "Whiskers")
    assert "protected" in result and member.nick is None


@pytest.mark.asyncio
async def test_legacy_undo_migrates_once_and_preserves_source(tmp_path):
    legacy = tmp_path / "curse_effects.json"
    legacy.write_text(json.dumps({"1": {"10": {
        "original_nick": "Original", "applied_nick": "Cursed Original",
        "curse": "Cursed", "display_name": "Original",
    }}}))
    original = legacy.read_bytes()
    ctx, member, _ = context(nick="Cursed Original")
    ledger = NicknameLedger(tmp_path / "nicknames.sqlite3", legacy_path=legacy)
    assert ledger.get(1, 10)["label"] == "Cursed"
    await NicknameEffects(ledger).clear(ctx.guild, member, member, "curse")
    assert member.nick == "Original"
    assert NicknameLedger(tmp_path / "nicknames.sqlite3", legacy_path=legacy).get(1, 10) is None
    assert legacy.read_bytes() == original


@pytest.mark.asyncio
async def test_pet_fake_shadowban_is_explicitly_cosmetic(tmp_path, monkeypatch):
    from cogs import curse_cog

    ctx, member, _ = context()
    monkeypatch.setattr(tasks.Loop, "start", lambda *a, **k: None)
    monkeypatch.setattr(curse_cog.random, "random", lambda: 0.0)
    monkeypatch.setattr(curse_cog.random, "choice", lambda values: next(line for line in values if "shadow-banned" in line))
    cog = CurseCog(NS(user=NS(id=98)))
    cog.nicknames = service(tmp_path)
    await CurseCog.pet.callback(cog, ctx)
    text = " ".join(call.args[0] for call in ctx.send.await_args_list)
    assert "Roleplay only" in text and "cosmetic only" in text
    member.edit.assert_not_awaited()
    member.add_roles.assert_not_awaited()
    assert cog.nicknames.ledger.get(ctx.guild.id, member.id) is None
