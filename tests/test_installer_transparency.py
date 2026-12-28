"""The offline setup wizard must describe, never perform, optional access changes."""
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import discord
import pytest

import install
from cogs.permissions_cog import PermissionsCog
from src import invite_permissions as invites


def test_managed_text_permission_bits_and_compatible_menu_choices(monkeypatch, capsys):
    expected = discord.Permissions(**dict.fromkeys(invites.BASIC_FLAGS + invites.MANAGEMENT_FLAGS, True))
    value = invites.PRESETS["managed_text"][1]
    assert value == expected.value
    actual = discord.Permissions(value)
    assert actual.manage_roles and actual.manage_channels and actual.manage_guild
    assert not actual.administrator
    assert not any(getattr(actual, flag) for flag in invites.VOICE_FLAGS)
    expected_choices = {"1": "basic", "2": "voice", "3": "managed", "5": "managed_text", "": "managed"}
    for response, preset in expected_choices.items():
        monkeypatch.setattr("builtins.input", lambda _prompt, answer=response: answer)
        assert install.permission_menu() == preset
    answers = iter(["4", "no"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    assert install.permission_menu() == "managed"
    answers = iter(["4", "yes"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    assert install.permission_menu() == "administrator"
    out = capsys.readouterr().out
    assert "Normal managed setup and member onboarding do not require Administrator" in out
    assert "30 zero-permission cosmetic roles" in out
    assert "Server Members Intent" in out


def test_preview_entrypoint_prints_onboarding_cleanup_update_without_changes(tmp_path):
    result = subprocess.run(
        [sys.executable, "-S", str(Path(install.__file__).resolve()), "--preview", "--no-color"],
        cwd=tmp_path, text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    for expected in (
        "5  Server management, text only", "Newcomer can only read New Here",
        "Goons or Goonets in New Here", "ordinary access roles, not cosmetic titles", "Thirty personality cosmetic roles",
        "New arrivals receive no Member role", "preserves established users' existing access",
        "Neither leaves an arrival-only newcomer", "Bot Playground", "complete roster",
        "no existing readable member loses access", "~setupserver preview existing",
        "moves only manageable Goons/Goonets", "Create Expressions, Mention Everyone and Create Events",
        "relative order of unrelated roles are preserved", "backed up before apply", "unsafe elevated or unmanageable roles block setup",
        "Legacy Member holders retain access until they choose Goons/Goonets", "never widens private Staff/Royalty access",
        "~setupserver apply <code>", "~cleanupserver preview campaign",
        "Messages are deleted permanently", "~cleanupserver apply <code>",
        "No automatic role reset, message deletion or campaign reset", "Preview only — no files changed",
    ):
        assert expected in result.stdout, expected
    assert not list(tmp_path.iterdir())


def test_final_guidance_distinguishes_low_permissions_single_persona_and_intent(capsys):
    install.onboarding_guidance({"GRIMM_DISCORD_TOKEN"}, "basic", {})
    text = capsys.readouterr().out
    assert "Single-persona install" in text and "unavailable" in text
    assert "~setupserver preview fresh" not in text

    install.onboarding_guidance(install.REQUIRED_VARS, "voice", {})
    text = capsys.readouterr().out
    assert "Selected preset lacks role/channel management" in text
    assert "~setupserver preview fresh" not in text

    install.onboarding_guidance(install.REQUIRED_VARS, "managed_text", {"GOON_MEMBERS_INTENT": "true"})
    text = capsys.readouterr().out
    assert "Server Members Intent is OFF locally for: BLOOM, CURSE, GRIMM" in text
    assert "~setupserver preview fresh Goon Squad" in text
    assert "Unsafe changes are blocked" in text


def test_update_entrypoint_only_fast_forwards_and_repairs(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["install.py", "--update", "--no-color"])
    monkeypatch.setattr(install.os, "chdir", Mock())
    status = Mock(return_value="")
    pull = Mock()
    repair = Mock(return_value=0)
    monkeypatch.setattr(install.subprocess, "check_output", status)
    monkeypatch.setattr(install.subprocess, "check_call", pull)
    monkeypatch.setattr(install.subprocess, "call", repair)
    monkeypatch.setattr(install, "install_requirements", Mock(side_effect=AssertionError("must run fresh installer")))
    monkeypatch.setattr(install, "configure_env", Mock(side_effect=AssertionError("reconfiguration was not requested")))
    monkeypatch.setattr(install, "choose_bot", Mock(side_effect=AssertionError("bot launch was not requested")))
    assert install.main() == 0
    status.assert_called_once_with(["git", "status", "--porcelain"], text=True)
    pull.assert_called_once_with(["git", "pull", "--ff-only"])
    repair.assert_called_once()
    assert repair.call_args.args[0][1:] == [str(install.ROOT / "install.py"), "--repair", "--no-color"]
    assert repair.call_args.kwargs["cwd"] == install.ROOT
    text = capsys.readouterr().out
    assert "No automatic role reset, message deletion or campaign reset" in text
    assert "Goons/Goonets replace Member for new arrivals" in text
    assert "no private widening" in text
    assert "safe role normalization changes require preview/confirmation" in text
    assert "only after approval" in text
    assert "No Discord setup, cleanup, or bot restart was performed" in text


@pytest.mark.asyncio
async def test_permissions_report_shows_managed_text_capability_and_members_intent():
    bot = NS(intents=NS(message_content=True, members=False))
    perms = discord.Permissions(invites.PRESETS["managed_text"][1])
    ctx = NS(guild=NS(me=NS(guild_permissions=perms)), channel=NS(permissions_for=lambda _: perms), send=AsyncMock())
    cog = PermissionsCog(bot)
    await cog.permissions.callback(cog, ctx)
    text = ctx.send.call_args.args[0]
    assert "Server setup: READY" in text
    assert "Voice and DJ (server default): LIMITED" in text
    assert "Newcomer onboarding and role picker (prerequisites): LIMITED: server_members_intent" in text
    assert "Administrator: OFF" in text
    assert "Goons/Goonets grant regular access directly" in text
    assert "Member + chosen title" not in text
    assert "Setup previews safe positions/baseline fixes" in text
    assert "Cleanup is never automatic" in text
    assert len(text) < 2000
    bot.intents.members = True
    await cog.permissions.callback(cog, ctx)
    assert "Newcomer onboarding and role picker (prerequisites): READY" in ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_minimal_permissions_report_fits_discord_messages():
    bot = NS(intents=NS(message_content=False, members=False))
    perms = discord.Permissions.none()
    ctx = NS(guild=NS(me=NS(guild_permissions=perms)), channel=NS(permissions_for=lambda _: perms), send=AsyncMock())
    cog = PermissionsCog(bot)
    await cog.permissions.callback(cog, ctx)
    pages = [call.args[0] for call in ctx.send.call_args_list]
    assert all(len(page) <= 1900 for page in pages)
    assert "Spotify links work without keys" in "\n".join(pages)
    assert "Cleanup is never automatic" in "\n".join(pages)


def test_update_refuses_dirty_checkout_and_nonfastforward(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["install.py", "--update", "--no-color"])
    monkeypatch.setattr(install.os, "chdir", Mock())
    status = Mock(return_value=" M README.md\n")
    pull = Mock(side_effect=subprocess.CalledProcessError(1, ["git", "pull", "--ff-only"]))
    repair = Mock(side_effect=AssertionError("failed update must not repair"))
    monkeypatch.setattr(install.subprocess, "check_output", status)
    monkeypatch.setattr(install.subprocess, "check_call", pull)
    monkeypatch.setattr(install, "install_requirements", repair)
    assert install.main() == 1
    pull.assert_not_called()
    assert "Update refused: uncommitted files exist" in capsys.readouterr().out

    status.return_value = ""
    assert install.main() == 1
    pull.assert_called_once_with(["git", "pull", "--ff-only"])
    repair.assert_not_called()
    assert "Git could not fast-forward" in capsys.readouterr().out


def test_local_first_preview_matches_latest_setup_and_cleanup(tmp_path):
    result = subprocess.run(
        [sys.executable, "-S", str(Path(install.__file__).resolve()), "--preview", "--no-color"],
        cwd=tmp_path, text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    for expected in (
        "No AI is the fresh-install default", "AI key mode: off", "PLAY WITHOUT AN AI KEY",
        "!bond for Grimm", "*bond for Bloom", "?bond for Curse", "?cyberhelp", "?cybercheat",
        "CHEAT MODE remains private", "opt-in", "Neon Hall of Heroes above the campaign",
        "preserve existing custom colors", "~setupserver grimmstaff preview", "text channel topics",
        "existing custom topics are preserved", "Discord has no permanent voice topics",
        "age-restricted (18+)", "Bot Logs receives no default topic", "One live progress message",
        "deleted, skipped, failed and remaining counts", "fresh pages of up to 100",
        "Incomplete or stale cleanup leaves campaign saves unchanged",
    ):
        assert expected in result.stdout, expected
    assert not list(tmp_path.iterdir())
