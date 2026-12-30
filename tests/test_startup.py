"""Exercise real entrypoints without logging into Discord or any API."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = """
import asyncio
from contextlib import contextmanager
import runpy
import socket
import socketio
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock, patch
from discord.ext import commands
import yt_dlp
import lavalink

root = Path.cwd()
sys.path.insert(0, str(root))
real_popen = subprocess.Popen
children = []

def safe_popen(args, *a, **kw):
    if isinstance(args, (tuple, list)) and any(
        str(x).endswith(("grimm_bot.py", "bloom_bot.py", "curse_bot.py"))
        for x in args
    ):
        children.append(args)
        return MagicMock(pid=999)
    return real_popen(args, *a, **kw)

def fake_run(self, *args, **kwargs):
    async def exercise():
        async with self:
            await self.setup_hook()
            print(f"STARTED {len(self.commands)} commands / {len(self.cogs)} cogs")
            if sys.argv[1] == "goon_bot.py":
                from src.command_routing import GOON_COGS
                assert set(self.extensions) == {f"cogs.{name}" for name in GOON_COGS}, sorted(self.extensions)
                assert len(children) == 3
                assert self.get_cog("BloomCog") is None and self.get_cog("CurseCog") is None
            else:
                from src.command_routing import PERSONA_COGS
                persona = sys.argv[1].split("_")[0]
                assert set(self.extensions) == {f"cogs.{name}" for name in PERSONA_COGS[persona]}, sorted(self.extensions)
                assert self.get_cog("WelcomeCog") is not None
            from src.command_help import catalog, PREFIXES
            persona = sys.argv[1].split("_")[0]
            prefix = PREFIXES[persona]
            assert self.get_command("help") is not None
            assert self.get_command("help-admin") is not None
            assert self.get_command("menu") is not None
            basic = catalog(self, persona)
            admin = catalog(self, persona, True)
            assert basic and admin
            assert not {item["usage"] for item in basic} & {item["usage"] for item in admin}
            assert any(item["usage"].startswith(prefix + "help-admin") for item in admin)
            if persona == "curse":
                assert any("admin_curse <member>" in alias for item in admin for alias in [item["usage"], *item["aliases"]])
                assert any(item["usage"] == "?curse_me" for item in basic)
                assert any(item["usage"].startswith("?cybercreate") for item in basic)
                assert not any(item["usage"].startswith("?admin_curse") for item in basic)
            if persona == "bloom":
                assert any(item["usage"].startswith("*dj start") for item in admin)
                assert any(item["usage"].startswith("*dj like") for item in basic)
            if persona == "goon":
                assert any(item["usage"].startswith("~setupserver preview") for item in admin)
                assert any(item["usage"].startswith("~permissions") for item in basic)
            member = NS(bot=False, guild_permissions=NS(administrator=False))
            context = NS(bot=self, author=member, guild=NS(), channel=NS(id=1), send=AsyncMock())
            # Test the registered, user-facing handlers instead of just the formatter.
            if persona != "goon":
                # No gateway or provider is connected in this isolated startup.
                await self.get_command("health").callback(context)
                context.send.assert_awaited_once()
                response = context.send.await_args
                description = response.args[0] if response.args else response.kwargs["embed"].description
                assert "Ping: unavailable" in description and "OpenAI: disabled" in description
                assert "Uptime:" in description and "Cogs:" in description
                context.send.reset_mock()
            with patch("src.command_help.admin_context", return_value=(persona == "goon")):
                await self.get_command("help").callback(context)
                delivered = [call.args[0] for call in context.send.await_args_list]
                assert delivered and all(len(page) < 2000 for page in delivered)
                assert all(item["usage"] in chr(10).join(delivered) for item in basic), delivered
                context.send.reset_mock()
                await self.get_command("help-admin").callback(context)
                context.send.assert_not_awaited()
                member.guild_permissions.administrator = True
                await self.get_command("help-admin").callback(context)
                delivered = [call.args[0] for call in context.send.await_args_list]
                assert delivered and all(len(page) < 2000 for page in delivered)
                assert all(item["usage"] in chr(10).join(delivered) for item in admin), delivered
            if persona == "goon":
                context.send.reset_mock()
                with patch("src.command_help.admin_context", return_value=False):
                    await self.get_command("help").callback(context)
                    await self.get_command("help-admin").callback(context)
                context.send.assert_not_awaited()
            if sys.argv[1] == "bloom_bot.py":
                assert self.get_cog("BloomCog") is not None
                assert self.get_command("play") is not None
                assert self.get_command("curse") is not None
                assert self.get_command("hug") is not None
    runner.run(exercise())

def blocked(*args, **kwargs):
    raise RuntimeError("network disabled in startup test")

# Python 3.10 lacks asyncio.Runner; build and clean up a loop explicitly.
# Windows creates a local wakeup socket at construction, before network blocking.
@contextmanager
def prepared_runner():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        yield NS(run=loop.run_until_complete)
    finally:
        pending = asyncio.all_tasks(loop)
        for task in pending:
            task.cancel()
        if pending:
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        loop.run_until_complete(loop.shutdown_asyncgens())
        loop.close()
        asyncio.set_event_loop(None)

with prepared_runner() as runner, patch.object(commands.Bot, "run", fake_run), patch.object(
    socketio.Client, "connect", blocked
), patch.object(subprocess, "Popen", safe_popen), patch.object(
    socket.socket, "connect", blocked
):
    runpy.run_path(str(root / sys.argv[1]), run_name="__main__")
"""


@pytest.fixture(scope="module")
def isolated_repo(tmp_path_factory):
    checkout = tmp_path_factory.mktemp("bots")
    for dirname in ("cogs", "src", "config"):
        shutil.copytree(
            ROOT / dirname, checkout / dirname,
            ignore=shutil.ignore_patterns("__pycache__", "setup.env", "*.sqlite3*", "*local.json",
                                          "guild_layouts.json*", "dj_preferences.json", "account_monitor_state.json",
                                          "curse_effects.json", "curse_effects.tmp", "tags.json",
                                          "custom_commands.json", "custom_commands.local.tmp"),
        )
    for path in ROOT.glob("*.py"):
        shutil.copy2(path, checkout / path.name)
    (checkout / "config" / "setup.env").write_text(
        "\n".join(
            [f"{name}=fake-token" for name in (
                "GRIMM_DISCORD_TOKEN", "BLOOM_DISCORD_TOKEN",
                "CURSE_DISCORD_TOKEN", "DISCORD_TOKEN"
            )] + [
                "ADMIN_USER_ID=", "GRIMM_GPT_ENABLED=false",
                "BLOOM_GPT_ENABLED=false", "CURSE_GPT_ENABLED=false"
            ]
        ) + "\n"
    )
    return checkout


@pytest.mark.parametrize("entry", [
    "grimm_bot.py", "bloom_bot.py", "curse_bot.py", "goon_bot.py",
])
def test_startup_without_api_keys(isolated_repo, entry):
    env = {
        key: value for key, value in os.environ.items()
        if not any(part in key for part in ("TOKEN", "KEY", "SECRET", "ADMIN_USER_ID"))
    }
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT, entry],
        cwd=isolated_repo, env=env, capture_output=True,
        text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "STARTED" in result.stdout
    assert "Failed to load cogs." not in result.stderr


@pytest.mark.parametrize("entry", ["grimm_bot.py", "bloom_bot.py", "curse_bot.py", "goon_bot.py"])
@pytest.mark.parametrize("pending_restore", [True, False])
def test_entrypoint_declines_recovery_or_maintenance_before_writes(isolated_repo, entry, pending_restore):
    from src.runtime_lock import ALREADY_RUNNING, RESTORE_PENDING, RuntimeLock

    config = isolated_repo / "config"
    persona = entry.split("_")[0]
    txn = config / ".recovery-txn"
    lock = RuntimeLock(persona, config, maintenance=True)
    if pending_restore:
        txn.mkdir()
        expected_exit = RESTORE_PENDING
    else:
        assert lock.acquire()
        expected_exit = ALREADY_RUNNING
    try:
        # Compare real files including runtime logs. A refused entrypoint must
        # not create, update or rotate any installed state.
        def snapshot():
            return {
                str(path.relative_to(isolated_repo)): (path.stat().st_mtime_ns, path.stat().st_size)
                for directory in (config, isolated_repo / "logs")
                for path in directory.rglob("*") if path.is_file()
                and "__pycache__" not in path.parts
            }
        before = snapshot()
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run([sys.executable, str(isolated_repo / entry)], cwd=isolated_repo,
                              env=env, capture_output=True, text=True, timeout=15)
        assert proc.returncode == expected_exit, proc.stdout + proc.stderr
        assert snapshot() == before
    finally:
        lock.close()
        if pending_restore:
            txn.rmdir()
