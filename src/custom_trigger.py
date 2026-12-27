"""Read private, guild-scoped exact custom-trigger names for independent listeners."""
import json
from pathlib import Path
import re

COMMANDS_PATH = Path(__file__).resolve().parents[1] / "config" / "custom_commands.local.json"


def trigger_name(content):
    """Bare text and ?name are accepted; no arguments, fragments or other prefixes."""
    name = content.strip().lower()
    if name.startswith("?"):
        name = name[1:]
    return name if re.fullmatch(r"[a-z0-9_-]{1,32}", name) else None


def custom_trigger_exists(guild_id, content, path=None):
    """Only check the current guild's key, not another guild's trigger or reply."""
    name = trigger_name(content)
    if name is None:
        return False
    path = Path(path) if path is not None else COMMANDS_PATH
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return False
    if not isinstance(data, dict):
        return False
    per_guild = data.get(str(guild_id), {})
    return isinstance(per_guild, dict) and isinstance(per_guild.get(name), str)
