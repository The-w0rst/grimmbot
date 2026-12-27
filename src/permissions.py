import json
from pathlib import Path
from typing import Callable
from discord.ext import commands
import logging

CONFIG_PATH = Path("config/command_config.json")
logger = logging.getLogger(__name__)


def _load() -> dict:
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text())
        except Exception as exc:  # pragma: no cover - invalid json
            logger.warning("Failed to read %s: %s", CONFIG_PATH, exc)
    return {}


_CONFIG = _load()


def command_settings(name: str) -> dict:
    return _CONFIG.get(name, {})


def permission_check(name: str) -> Callable:
    settings = command_settings(name)
    role_names = tuple(sorted({r for r in settings.get("roles", []) if isinstance(r, str) and r}, key=str.casefold))
    allowed_roles = {r.casefold() for r in role_names}
    allowed_users = {int(u) for u in settings.get("users", []) if str(u).isdigit()}

    async def predicate(ctx: commands.Context) -> bool:
        author = ctx.author
        guild = getattr(ctx, "guild", None)
        if guild is not None and (
                getattr(guild, "owner_id", None) == author.id
                or getattr(getattr(author, "guild_permissions", None), "administrator", False)):
            return True
        if allowed_users and author.id in allowed_users:
            return True
        if allowed_roles and any(r.name.casefold() in allowed_roles for r in getattr(author, "roles", ())):
            return True
        if not allowed_roles and not allowed_users:
            return True
        raise commands.MissingPermissions(["role"])

    # Help can disclose required role names, not the configured user IDs.
    predicate.configured_roles = role_names
    predicate.configured_user_allowlist = bool(allowed_users)
    return commands.check(predicate)


def apply_cooldown(name: str) -> Callable:
    seconds = command_settings(name).get("cooldown")
    if seconds:
        return commands.cooldown(1, int(seconds), commands.BucketType.user)

    def wrapper(func: Callable) -> Callable:
        return func

    return wrapper
