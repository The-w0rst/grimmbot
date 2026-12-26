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
import runpy
import socket
import socketio
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch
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
            if sys.argv[1] == "bloom_bot.py":
                assert self.get_cog("BloomCog") is not None
                assert self.get_command("play") is not None
                assert self.get_command("curse") is not None
                assert self.get_command("hug") is not None
    asyncio.run(exercise())

def blocked(*args, **kwargs):
    raise RuntimeError("network disabled in startup test")

with patch.object(commands.Bot, "run", fake_run), patch.object(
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
                                          "guild_layouts.json*", "dj_preferences.json", "account_monitor_state.json"),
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
