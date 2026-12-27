import logging
import sqlite3
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
from discord.ext import commands
import pytest

from cogs.admin_cog import AdminCog
from cogs.moderation_cog import MAX_TIMEOUT_SECONDS, ModerationCog
from cogs.role_management_cog import RoleManagementCog
from src import activity_logger as audit, command_help, permissions
from src.moderation_warnings import WarningStore


class Role:
    def __init__(self, guild, id_, position):
        self.guild, self.id, self.position = guild, id_, position
        self.name = "private-role-name"
        self.permissions = discord.Permissions.none()
        self.managed = False
        self.delete = AsyncMock()

    def __ge__(self, other):
        return self.position >= other.position

    def __lt__(self, other):
        return self.position < other.position

    def is_default(self):
        return self.id == self.guild.id


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "LOG_DIR", tmp_path / "logs")
    guild = NS(id=101, owner_id=102)
    role = Role(guild, 103, 2)
    guild.me = NS(id=104, top_role=Role(guild, 106, 10))
    author = NS(id=guild.owner_id, top_role=Role(guild, 107, 11), guild_permissions=discord.Permissions(administrator=True))
    member = NS(id=108, display_name="private-member-name", guild=guild, top_role=Role(guild, 109, 1), add_roles=AsyncMock(),
                remove_roles=AsyncMock(), timeout=AsyncMock(), kick=AsyncMock(), ban=AsyncMock(), send=AsyncMock())
    guild.create_role = AsyncMock(return_value=role)
    ctx = NS(guild=guild, author=author, send=AsyncMock(), message=NS(id=111),
             channel=NS(id=112, purge=AsyncMock(return_value=[NS(id=111), NS(id=113)])))
    bot = NS()
    db = tmp_path / "warnings.sqlite3"
    yield NS(guild=guild, role=role, author=author, member=member, ctx=ctx,
             role_cog=RoleManagementCog(bot), mod=ModerationCog(bot, WarningStore(db)), db=db, bot=bot)
    file_logger = logging.getLogger(f"activity.{guild.id}")
    for handler in list(file_logger.handlers):
        file_logger.removeHandler(handler)
        handler.close()


def log(world):
    return audit.guild_log_path(world.guild.id).read_text()


def rejected():
    return discord.HTTPException(NS(status=403, reason="denied"), "secret exception text")


@pytest.mark.asyncio
async def test_role_actions_audit_only_ids_on_success(world):
    cog, ctx, role, member = world.role_cog, world.ctx, world.role, world.member
    await cog.createrole.callback(cog, ctx, "private-new-role-name")
    await cog.giverole.callback(cog, ctx, member, role)
    await cog.removerole.callback(cog, ctx, member, role)
    await cog.deleterole.callback(cog, ctx, role)
    assert world.guild.create_role.await_args.kwargs["name"] == "private-new-role-name"
    assert member.add_roles.await_args.args == (role,)
    assert member.remove_roles.await_args.args == (role,)
    role.delete.assert_awaited_once()
    content = log(world)
    assert "role_created actor=102 role=103" in content
    assert "role_granted actor=102 target=108 role=103" in content
    assert "role_removed actor=102 target=108 role=103" in content
    assert "role_deleted actor=102 role=103" in content
    assert "private-" not in content
    assert len(content.splitlines()) == 4


@pytest.mark.asyncio
async def test_invalid_hierarchy_and_api_failure_not_logged(world):
    cog, ctx, role, member = world.role_cog, world.ctx, world.role, world.member
    role.position = 11
    await cog.giverole.callback(cog, ctx, member, role)
    member.add_roles.assert_not_awaited()
    role.position = 2
    member.add_roles.side_effect = rejected()
    await cog.giverole.callback(cog, ctx, member, role)
    assert not audit.guild_log_path(world.guild.id).exists()
    assert "secret exception text" not in ctx.send.await_args.args[0]


@pytest.mark.asyncio
async def test_audit_failure_reports_success_without_retrying_action(world, monkeypatch):
    def disk_error(*args):
        raise OSError("private path")

    monkeypatch.setattr(audit, "log_action", disk_error)
    cog = world.role_cog
    await cog.giverole.callback(cog, world.ctx, world.member, world.role)
    world.member.add_roles.assert_awaited_once()
    feedback = world.ctx.send.await_args.args[0]
    assert "Gave" in feedback and "audit log could not be written" in feedback
    assert "private path" not in feedback


@pytest.mark.asyncio
async def test_warnings_persist_across_restart_are_guild_scoped_and_clear_retains_history(world):
    mod, ctx, member = world.mod, world.ctx, world.member
    await mod.warn.callback(mod, ctx, member, reason="private warning reason @everyone")
    assert "Active warnings: 1" in ctx.send.await_args.args[0]
    member.send.assert_not_awaited()
    restarted = ModerationCog(world.bot, WarningStore(world.db))
    count, rows = restarted.warning_store.active(world.guild.id, member.id)
    assert count == 1 and rows[0][1:3] == (world.author.id, "private warning reason @everyone")
    assert restarted.warning_store.active(999, member.id) == (0, [])
    restarted.warning_store.add(999, member.id, 1000, "other guild")
    await restarted.list_warnings.callback(restarted, ctx, member)
    assert "private warning reason" in ctx.send.await_args.args[0]
    assert "other guild" not in ctx.send.await_args.args[0]
    mentions = ctx.send.await_args.kwargs["allowed_mentions"]
    assert not mentions.everyone and not mentions.users and not mentions.roles
    await restarted.clear_warnings.callback(restarted, ctx, member, reason="private clear reason")
    assert restarted.warning_store.active(world.guild.id, member.id) == (0, [])
    assert restarted.warning_store.active(999, member.id)[0] == 1
    with sqlite3.connect(world.db) as db:
        row = db.execute("SELECT reason, cleared_by, clear_reason FROM warnings WHERE guild_id = ?", (world.guild.id,)).fetchone()
    assert row == ("private warning reason @everyone", world.author.id, "private clear reason")
    content = log(world)
    assert "member_warned actor=102 target=108 warning=1 count=1" in content
    assert "warnings_cleared actor=102 target=108 count=1" in content
    assert "private" not in content and "other guild" not in content


@pytest.mark.asyncio
@pytest.mark.parametrize("reason", [None, "", "  ", "x" * 501, "a\x00b"])
async def test_warning_requires_valid_reason(world, reason):
    mod = world.mod
    await mod.warn.callback(mod, world.ctx, world.member, reason=reason)
    assert not world.db.exists()
    assert "reason" in world.ctx.send.await_args.args[0]
    assert not audit.guild_log_path(world.guild.id).exists()


@pytest.mark.asyncio
async def test_warning_hierarchy_and_dm_context_no_records(world):
    mod, ctx, member = world.mod, world.ctx, world.member
    member.top_role.position = 11
    await mod.warn.callback(mod, ctx, member, reason="test")
    assert not world.db.exists()
    ctx.guild = None
    await mod.list_warnings.callback(mod, ctx, member)
    assert not world.db.exists() and "Choose a member" in ctx.send.await_args.args[0]


@pytest.mark.asyncio
async def test_moderation_audit_has_actor_target_and_validates_timeout(world):
    mod, ctx, member = world.mod, world.ctx, world.member
    for seconds in (0, -1, MAX_TIMEOUT_SECONDS + 1):
        await mod.mute.callback(mod, ctx, member, seconds, reason="test")
    member.timeout.assert_not_awaited()
    await mod.mute.callback(mod, ctx, member, 5, reason="private timeout reason")
    await mod.kick.callback(mod, ctx, member, reason="private kick reason")
    await mod.ban.callback(mod, ctx, member, reason="private ban reason")
    perms = discord.Permissions(view_channel=True, manage_messages=True, read_message_history=True)
    target = NS(id=114, guild=ctx.guild, name="bot-playground", mention="#bot-playground",
                permissions_for=lambda _: perms, purge=AsyncMock(return_value=[NS(id=117)]))
    await mod.clear.callback(mod, ctx, amount=1)
    ctx.channel.purge.assert_not_awaited()
    await mod.clear.callback(mod, ctx, amount=1, channel=target)
    target.purge.assert_awaited_once_with(limit=1)
    member.timeout.assert_awaited_once()
    member.kick.assert_awaited_once()
    member.ban.assert_awaited_once()
    content = log(world)
    assert "member_muted actor=102 target=108 seconds=5" in content
    assert "member_kicked actor=102 target=108" in content
    assert "member_banned actor=102 target=108" in content
    assert "messages_cleared actor=102 channel=114 count=1" in content
    assert "private" not in content
    assert len(content.splitlines()) == 4


@pytest.mark.asyncio
async def test_listcogs_full_names_work_and_non_goon_modules_are_denied():
    bot = NS(is_squad_supervisor=True, load_extension=AsyncMock(), unload_extension=AsyncMock(),
             reload_extension=AsyncMock(), extensions={"cogs.admin_cog": object()})
    cog, ctx = AdminCog(bot), NS(send=AsyncMock())
    await cog.list_cogs.callback(cog, ctx)
    assert "cogs.admin_cog" in ctx.send.await_args.args[0]
    await cog.load.callback(cog, ctx, "moderation_cog")
    await cog.reload.callback(cog, ctx, "cogs.admin_cog")
    await cog.unload.callback(cog, ctx, "cogs.role_management_cog")
    bot.load_extension.assert_awaited_once_with("cogs.moderation_cog")
    bot.reload_extension.assert_awaited_once_with("cogs.admin_cog")
    bot.unload_extension.assert_awaited_once_with("cogs.role_management_cog")
    for name in ("cogs.grimm_cog", "cogs.cogs.admin_cog", "../admin_cog", "foo.bar", "_private"):
        await cog.load.callback(cog, ctx, name)
    bot.load_extension.assert_awaited_once()


@pytest.mark.asyncio
async def test_roasters_gate_allows_admin_owner_and_role_not_regular_members_and_help_discloses_gate():
    @commands.command(name="roast")
    @permissions.permission_check("roast")
    @permissions.apply_cooldown("roast")
    async def roast(ctx):
        pass

    check = roast.checks[0]
    author = NS(id=10, roles=[], guild_permissions=discord.Permissions.none())
    guild = NS(owner_id=11)
    ctx = NS(author=author, guild=guild)
    with pytest.raises(commands.MissingPermissions):
        await check(ctx)
    author.guild_permissions.administrator = True
    assert await check(ctx)
    author.guild_permissions.administrator = False
    guild.owner_id = author.id
    assert await check(ctx)
    guild.owner_id = 11
    author.roles = [NS(name="roaSTERS")]
    assert await check(ctx)
    assert await check(NS(author=author))
    author.roles = []
    with pytest.raises(commands.MissingPermissions):
        await check(NS(author=author))
    assert roast.cooldown.per == 10 and roast.cooldown.rate == 1
    bot = NS(walk_commands=lambda: [roast])
    expected = command_help.catalog(bot, "grimm")
    assert len(expected) == 1 and "Roasters role" in expected[0]["description"] and "10s" in expected[0]["description"]
    assert not command_help.catalog(bot, "grimm", admin=True)


@pytest.mark.asyncio
async def test_clear_rejects_private_logs_cross_guild_and_missing_permissions(world):
    mod, ctx = world.mod, world.ctx
    perms = discord.Permissions(view_channel=True, manage_messages=True, read_message_history=True)

    def target(guild, id_, name, allowed=perms):
        return NS(id=id_, guild=guild, name=name, mention="#" + name,
                  permissions_for=lambda _: allowed, purge=AsyncMock())
    targets = [
        target(ctx.guild, ctx.channel.id, "bot-logs"),
        target(ctx.guild, 123, "bot-logs"),
        target(NS(id=999), 124, "general"),
        target(ctx.guild, 125, "general", discord.Permissions.none()),
    ]
    for channel in targets:
        await mod.clear.callback(mod, ctx, amount=5, channel=channel)
        channel.purge.assert_not_awaited()
    assert not audit.guild_log_path(world.guild.id).exists()
