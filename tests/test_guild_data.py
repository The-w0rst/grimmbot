import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from discord.ext import commands
from discord.utils import maybe_coroutine

from cogs import custom_commands_cog
from cogs.tag_cog import TagCog
from cogs.xp_cog import XPCog
from src.guild_data import GuildData, archive_legacy_tags


def guild(gid, *members):
    by_id = {member.id: member for member in members}
    return NS(id=gid, get_member=by_id.get)


def member(uid, name, bot=False):
    return NS(id=uid, display_name=name, bot=bot)


def context(server, author):
    return NS(guild=server, author=author, send=AsyncMock())


@pytest.mark.asyncio
async def test_xp_callbacks_isolate_guilds_and_survive_restart(tmp_path, monkeypatch):
    path = tmp_path / "guild_data.sqlite3"
    common = member(101, "Common")
    a_only = member(102, "A only")
    b_only = member(103, "Secret B")
    robot = member(104, "Bot", bot=True)
    a, b = guild(10, common, a_only, robot), guild(20, common, b_only)
    monkeypatch.setattr("cogs.xp_cog.public_chatter_allowed", lambda _: True)
    monkeypatch.setattr("cogs.xp_cog.member_readable", lambda *_: True)
    now = [100.0]
    cog = XPCog(None, GuildData(path), clock=lambda: now[0], cooldown=30)
    chan = NS()
    for _ in range(16):
        await cog.on_message(NS(guild=a, author=common, content="hello", channel=chan))
        now[0] += 30
    await cog.on_message(NS(guild=a, author=a_only, content="hello", channel=chan))
    await cog.on_message(NS(guild=b, author=common, content="hello", channel=chan))
    await cog.on_message(NS(guild=b, author=b_only, content="hello", channel=chan))
    await cog.on_message(NS(guild=a, author=robot, content="hello", channel=chan))
    await cog.on_message(NS(guild=None, author=common, content="hello", channel=chan))

    restarted = XPCog(None, GuildData(path))
    ctx = context(a, common)
    await restarted.rank.callback(restarted, ctx)
    assert ctx.send.call_args.args[0] == "Common is level 4 with 16 XP."
    await restarted.leaderboard.callback(restarted, ctx)
    output = ctx.send.call_args.args[0]
    assert "Common - 16 XP" in output
    assert "A only - 1 XP" in output
    assert "Secret B" not in output
    assert "Bot" not in output

    ctx_b = context(b, common)
    await restarted.rank.callback(restarted, ctx_b)
    assert ctx_b.send.call_args.args[0] == "Common is level 1 with 1 XP."
    await restarted.leaderboard.callback(restarted, ctx_b)
    assert "Secret B" in ctx_b.send.call_args.args[0]
    assert "A only" not in ctx_b.send.call_args.args[0]
    assert restarted.data.get_xp(a.id, b_only.id) == 0


@pytest.mark.asyncio
async def test_tags_callbacks_isolate_names_and_deletes_across_restart(tmp_path):
    path = tmp_path / "guild_data.sqlite3"
    legacy = tmp_path / "tags.json"
    legacy.write_text('{"global": "private old note"}')
    a = context(guild(10), member(101, "Alice"))
    b = context(guild(20), member(101, "Alice"))
    cog = TagCog(None, GuildData(path), legacy)
    await cog.tag.callback(cog, a, "global")
    assert a.send.call_args.args[0] == "Tag not found."
    await cog.tag_save.callback(cog, a, "Welcome", content="A-private")
    await cog.tag_save.callback(cog, b, "welcome", content="B-private")
    await cog.tag_save.callback(cog, b, "B-Only", content="Second private note")

    restarted = TagCog(None, GuildData(path), legacy)
    await restarted.tag.callback(restarted, a, "WELCOME")
    assert a.send.call_args.args[0] == "A-private"
    assert not a.send.call_args.kwargs["allowed_mentions"].everyone
    await restarted.tag.callback(restarted, b, "welcome")
    assert b.send.call_args.args[0] == "B-private"
    await restarted.tag_list.callback(restarted, a)
    assert a.send.call_args.args[0] == "welcome"
    await restarted.tag_list.callback(restarted, b)
    assert b.send.call_args.args[0] == "b-only, welcome"
    await restarted.tag_delete.callback(restarted, a, "Welcome")
    assert a.send.call_args.args[0] == "Deleted tag `Welcome`."
    await restarted.tag.callback(restarted, a, "WELCOME")
    assert a.send.call_args.args[0] == "Tag not found."
    await restarted.tag.callback(restarted, b, "welcome")
    assert b.send.call_args.args[0] == "B-private"
    await restarted.tag_save.callback(restarted, a, "toolong", content="x" * 1901)
    assert restarted.data.get_tag(10, "toolong") is None


@pytest.mark.asyncio
async def test_guild_only_and_admin_permission_checks():
    dm = NS(guild=None)
    for command in (XPCog.rank, XPCog.leaderboard, TagCog.tag, TagCog.tag_save, TagCog.tag_delete, TagCog.tag_list):
        # Check the actual Discord.py decorators, not only callback code.
        assert any("guild_only" in check.__qualname__ for check in command.checks)
        check = next(check for check in command.checks if "guild_only" in check.__qualname__)
        with pytest.raises(commands.NoPrivateMessage):
            await maybe_coroutine(check, dm)
    for command in (TagCog.tag_save, TagCog.tag_delete):
        assert any("has_permissions" in check.__qualname__ for check in command.checks)
        check = next(check for check in command.checks if "has_permissions" in check.__qualname__)
        ctx = NS(permissions=NS(manage_guild=False))
        with pytest.raises(commands.MissingPermissions):
            await maybe_coroutine(check, ctx)


def test_legacy_tag_archive_keeps_exact_bytes_and_never_imports(tmp_path):
    legacy = tmp_path / "tags.json"
    raw = '{"old": "private text", "unicode": "☃"}\n'.encode()
    legacy.write_bytes(raw)
    archived = archive_legacy_tags(legacy)
    assert archived.name.startswith("tags.legacy-")
    assert archived.read_bytes() == raw
    assert legacy.read_bytes() == raw
    assert archive_legacy_tags(legacy) == archived
    legacy.write_bytes(b"{invalid json")
    second = archive_legacy_tags(legacy)
    assert second != archived
    assert second.read_bytes() == b"{invalid json"
    assert archived.read_bytes() == raw


@pytest.mark.asyncio
async def test_legacy_custom_commands_copy_to_private_file_without_cross_guild_leak(tmp_path, monkeypatch):
    legacy = tmp_path / "custom_commands.json"
    local = tmp_path / "custom_commands.local.json"
    original = {"10": {"old": "A secret"}, "20": {"old": "B secret"}, "unscoped": "legacy note"}
    legacy.write_text(json.dumps(original))
    monkeypatch.setattr(custom_commands_cog, "COMMANDS_PATH", local)
    monkeypatch.setattr(custom_commands_cog, "LEGACY_COMMANDS_PATH", legacy)
    monkeypatch.setattr(custom_commands_cog, "public_chatter_allowed", lambda _, **kw: True)
    cog = custom_commands_cog.CustomCommandsCog(None)
    assert json.loads(local.read_text()) == original
    assert json.loads(legacy.read_text()) == original
    ctx_a = context(guild(10), member(101, "Alice"))
    await cog.addcmd.callback(cog, ctx_a, "new", response="New secret")
    assert "new" not in json.loads(legacy.read_text())["10"]
    restarted = custom_commands_cog.CustomCommandsCog(None)
    msg = NS(guild=guild(20), author=member(101, "Alice"), content="old", channel=NS(send=AsyncMock()))
    await restarted.on_message(msg)
    assert msg.channel.send.call_args.args[0] == "B secret"
    msg.content = "new"
    msg.channel.send.reset_mock()
    await restarted.on_message(msg)
    msg.channel.send.assert_not_awaited()
    msg.content = "unscoped"
    await restarted.on_message(msg)
    msg.channel.send.assert_not_awaited()
    assert restarted.commands_map["10"]["new"] == "New secret"
