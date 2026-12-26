from urllib.parse import parse_qs, urlparse
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
import pytest

import install
from src import invite_permissions as invites, role_safety
from cogs.permissions_cog import PermissionsCog


def test_presets_match_discord_permissions_and_admin_is_explicit():
    for preset, flags in [
        ("basic", invites.BASIC_FLAGS),
        ("voice", invites.BASIC_FLAGS + invites.VOICE_FLAGS),
        ("managed", invites.BASIC_FLAGS + invites.VOICE_FLAGS + invites.MANAGEMENT_FLAGS),
        ("administrator", ("administrator",)),
    ]:
        expected = discord.Permissions(**dict.fromkeys(flags, True)).value
        query = parse_qs(urlparse(invites.invite_url("123456789012345678", preset)).query)
        assert int(query["permissions"][0]) == expected
        if preset != "administrator":
            assert not discord.Permissions(expected).administrator


def test_admin_option_downgrades_when_not_explicitly_confirmed(monkeypatch):
    answers = iter(["4", "no"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    assert install.permission_menu() == "managed"


def test_admin_option_can_be_explicitly_selected(monkeypatch):
    answers = iter(["4", "yes"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    assert install.permission_menu() == "administrator"


class Role:
    def __init__(self, position, admin=False, managed=False):
        self.position = position
        self.permissions = discord.Permissions(administrator=admin)
        self.managed = managed

    def __ge__(self, other):
        return self.position >= other.position

    def __lt__(self, other):
        return self.position < other.position

    def is_default(self):
        return self.position == 0


def test_role_and_member_hierarchy():
    bot = NS(id=99, top_role=Role(10))
    owner = NS(id=1, top_role=Role(12))
    moderator = NS(id=2, top_role=Role(5))
    guild = NS(me=bot, owner_id=owner.id)
    assert role_safety.role_allowed(guild, moderator, Role(2))
    assert not role_safety.role_allowed(guild, moderator, Role(6))
    assert not role_safety.role_allowed(guild, moderator, Role(2, admin=True))
    assert not role_safety.role_allowed(guild, owner, Role(11))
    assert role_safety.privileged(Role(2, admin=True))
    assert not role_safety.target_allowed(guild, moderator, owner)
    assert not role_safety.target_allowed(guild, moderator, NS(id=3, top_role=Role(8)))
    assert role_safety.target_allowed(guild, moderator, NS(id=3, top_role=Role(2)))


@pytest.mark.asyncio
async def test_permission_report_shows_restricted_features():
    bot = NS(intents=NS(message_content=True, members=False))
    basic = discord.Permissions(invites.PRESETS["basic"][1])
    member = NS(guild_permissions=basic)
    ctx = NS(guild=NS(me=member), channel=NS(permissions_for=lambda x: basic), send=AsyncMock())
    cog = PermissionsCog(bot)
    await cog.permissions.callback(cog, ctx)
    text = ctx.send.call_args.args[0]
    assert "Chat and commands (this channel): READY" in text
    assert "Server setup: LIMITED" in text
    assert "Server Members Intent: OFF" in text
    assert "Administrator: OFF" in text
