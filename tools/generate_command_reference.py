"""Generate command.txt from the actual bot entrypoints without credentials or network.

Run with the repository's installed Python dependencies from any working directory.
The isolated checkout copies only Python source and public configuration templates.
"""
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PERSONAS = ("grimm", "bloom", "curse", "goon")
PUBLIC_CONFIG = ("command_config.json", "env_template.env", "personality_defaults.json",
                 "server_template.json", "settings.py")
HEADER = """# GrimmBot command reference

Generated from the actual four offline bot startup command catalogs. The live bot help menus are
authoritative when installed cogs or configuration differ.

Prefixes: Grimm `!`, Bloom `*`, Curse `?`, Goon `~`. Goon commands belong in private Bot Logs; gameplay
commands belong in #neon-goon-city except explicitly DM-only controls. Angle brackets mark required
arguments and square brackets optional arguments. Help lists restrictions; Discord hierarchy, channel
access, bot permissions and applicable integrations still apply.

Detailed setup: INSTALL.md and docs/onboarding_picker.md. Social relationships: docs/character_bonds.md.
Gameplay: docs/gameplay-README.md and docs/cyberpunk_adventure.md. Moderation and irreversible cleanup:
docs/admin_commands.md.
"""
FOOTER = """
## Owner campaign cheat commands

DM Curse `?cybercheat` for private owner-only help. Select a campaign from the numbered list if more than
one is active. Use `?cybercheat enable CONFIRM`, `?cybercheat restore`, `?cybercheat next
<easy|medium|hard|normal>`, `?cybercheat gear <item_key>`, `?cybercheat credits <1–1000>`, `?cybercheat
xp <1–300>`, or the menu's boss-finish option. The legacy ID-targeted `?cybertest` remains supported.
Public invocations do not execute or announce anything. The cheat marker and audit are private; actual
gameplay stats and rewards remain visible.

## Private story whispers

`?cyberwhispers on`, `off`, `status` or `request` in the campaign channel. Only opted-in active players
may receive one private clue attempt per chapter; closed DMs never expose a clue publicly. See
docs/campaign_whispers.md.

## Completed campaigns and private interactions

Use `?cybernew medium medium CONFIRM` after completion (server manager), or owner-only `~cleanupserver
preview campaign-only` in Bot Logs for a reviewed clean slate. Neon Hall of Heroes preserves records. DM
Curse `?cybersecret` for optional private gameplay interactions; opt-in and item limits apply.
"""

RUNNER = """
import asyncio
import json
import runpy
import socket
import socketio
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch
from discord.ext import commands

persona = sys.argv[1]
root = Path.cwd()
sys.path.insert(0, str(root))

def safe_popen(args, *a, **kw):
    # The supervisor may construct children; never start any subprocess.
    return MagicMock(pid=999)

def fake_run(self, *args, **kwargs):
    async def exercise():
        async with self:
            await self.setup_hook()
            from src.command_help import catalog
            from src.command_routing import PERSONA_COGS, GOON_COGS
            expected = GOON_COGS if persona == "goon" else PERSONA_COGS[persona]
            assert set(self.extensions) == {f"cogs.{name}" for name in expected}
            result = [catalog(self, persona), catalog(self, persona, True)]
            print("COMMAND_REFERENCE=" + json.dumps(result, ensure_ascii=True))
    loop.run_until_complete(exercise())

def blocked(*args, **kwargs):
    raise RuntimeError("Network disabled in command reference generation")

loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)
try:
    with patch.object(commands.Bot, "run", fake_run), patch.object(
        socketio.Client, "connect", blocked
    ), patch.object(subprocess, "Popen", safe_popen), patch.object(
        socket.socket, "connect", blocked
    ):
        runpy.run_path(str(root / (persona + "_bot.py")), run_name="__main__")
finally:
    pending = asyncio.all_tasks(loop)
    for task in pending:
        task.cancel()
    if pending:
        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
    loop.run_until_complete(loop.shutdown_asyncgens())
    loop.close()
    asyncio.set_event_loop(None)
"""


def safe_copy(destination):
    for dirname in ("src", "cogs"):
        for source in (ROOT / dirname).rglob("*.py"):
            target = destination / source.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    for path in ROOT.glob("*.py"):
        shutil.copy2(path, destination / path.name)
    config = destination / "config"
    config.mkdir()
    for name in PUBLIC_CONFIG:
        shutil.copy2(ROOT / "config" / name, config / name)
    (config / "setup.env").write_text(
        "\n".join([f"{name}=fake-token" for name in (
            "GRIMM_DISCORD_TOKEN", "BLOOM_DISCORD_TOKEN", "CURSE_DISCORD_TOKEN", "DISCORD_TOKEN"
        )] + ["ADMIN_USER_ID=", "GRIMM_GPT_ENABLED=false", "BLOOM_GPT_ENABLED=false", "CURSE_GPT_ENABLED=false"]) + "\n",
        encoding="utf-8",
    )


def capture_catalogs():
    # Exclude user config, including inherited provider/API credentials.
    env = {key: value for key, value in os.environ.items()
           if not any(part in key.upper() for part in ("TOKEN", "KEY", "SECRET", "ADMIN_USER_ID", "PASSWORD"))}
    with tempfile.TemporaryDirectory(prefix="grimmbot-help-") as temp:
        path = Path(temp)
        safe_copy(path)
        result = {}
        for persona in PERSONAS:
            proc = subprocess.run([sys.executable, "-c", RUNNER, persona], cwd=path,
                                  env=env, capture_output=True, text=True, timeout=45, check=False)
            lines = [line for line in proc.stdout.splitlines() if line.startswith("COMMAND_REFERENCE=")]
            if proc.returncode or len(lines) != 1:
                raise RuntimeError(f"Offline catalog failed for {persona}: {proc.stderr[-2000:]}")
            result[persona] = json.loads(lines[0].split("=", 1)[1])
    return result


def render(catalogs):
    lines = [HEADER.rstrip()]
    for persona in PERSONAS:
        lines.extend(["", f"## {persona.title()}"])
        for section, items in zip(("Member/status commands", "Administrator / restricted commands"), catalogs[persona]):
            lines.extend(["", f"### {section}"])
            category = None
            for item in items:
                if category != item["category"]:
                    category = item["category"]
                    lines.extend(["", f"#### {category}", ""])
                line = f"- `{item['usage']}` - {item['description']}"
                if item["aliases"]:
                    line += "; aliases: " + ", ".join(f"`{alias}`" for alias in item["aliases"])
                if item["restrictions"]:
                    line += "; requires: " + ", ".join(item["restrictions"])
                lines.append(line)
    lines.append(FOOTER.rstrip())
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if the committed command reference is stale.")
    args = parser.parse_args()
    output = render(capture_catalogs())
    target = ROOT / "command.txt"
    if args.check:
        if target.read_text(encoding="utf-8") != output:
            raise SystemExit("command.txt is stale. Run tools/generate_command_reference.py")
        print("Offline command reference is current.")
    else:
        target.write_text(output, encoding="utf-8")
        print("Updated command.txt from all four offline startup catalogs.")


if __name__ == "__main__":
    main()
