"""Create an additive, configurable Discord server layout from a preview."""
from dataclasses import dataclass
import json
from pathlib import Path
import os
import tempfile

import discord

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
TEMPLATE_PATH = CONFIG_DIR / "server_template.json"
STATE_PATH = CONFIG_DIR / "guild_layouts.json"


@dataclass(frozen=True)
class Change:
    kind: str
    name: str
    category: str = ""
    private: bool = False
    previous: str = ""

    def display(self):
        if self.kind == "rename":
            return f"Rename server: {self.previous} → {self.name}"
        where = f" in {self.category}" if self.category else ""
        private = " (private)" if self.private else ""
        return f"Create {self.kind}: {self.name}{where}{private}"


def read_template():
    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))


def read_state():
    if not STATE_PATH.exists():
        return {}
    return json.loads(STATE_PATH.read_text(encoding="utf-8"))


def save_state(guild_id, state):
    all_state = read_state()
    all_state[str(guild_id)] = state
    STATE_PATH.parent.mkdir(exist_ok=True, parents=True)
    # Preserve the previous mapping before atomically replacing it.
    if STATE_PATH.exists():
        STATE_PATH.with_suffix(".json.bak").write_bytes(STATE_PATH.read_bytes())
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=STATE_PATH.parent, delete=False
    ) as backup:
        json.dump(all_state, backup, indent=2)
        tmp = Path(backup.name)
    os.replace(tmp, STATE_PATH)


def unique_named(items, name):
    matches = [item for item in items if item.name.casefold() == name.casefold()]
    if len(matches) > 1:
        raise ValueError(f"Multiple objects named {name!r}; resolve the ambiguity before setup.")
    return matches[0] if matches else None


def channel_items(guild, kind):
    if kind == "text":
        return guild.text_channels
    if kind == "voice":
        return guild.voice_channels
    raise ValueError(f"Unsupported channel type: {kind}")


def plan_layout(guild, template, mode="existing", name=None):
    """Preview creates and optional rename; never delete, move or modify existing channels."""
    if mode not in {"existing", "fresh"}:
        raise ValueError("Choose existing or fresh mode.")
    if mode == "existing" and name:
        raise ValueError("Existing mode never renames a server. Use fresh mode explicitly.")
    changes = []
    for role in template["roles"]:
        if unique_named(guild.roles, role) is None:
            changes.append(Change("role", role))
    for category, channels in template["categories"].items():
        if unique_named(guild.categories, category) is None:
            changes.append(Change("category", category))
        for spec in channels:
            kind, channel_name = spec["type"], spec["name"]
            if unique_named(channel_items(guild, kind), channel_name) is None:
                changes.append(Change(kind, channel_name, category, spec.get("private", False)))
    if mode == "fresh":
        new_name = (name or template["server_name"]).strip()
        if not 2 <= len(new_name) <= 100:
            raise ValueError("Server name must be between 2 and 100 characters.")
        if guild.name != new_name:
            changes.append(Change("rename", new_name, previous=guild.name))
    return changes


def missing_permissions(guild, plan):
    required = set()
    for step in plan:
        if step.kind == "role":
            required.add("manage_roles")
        elif step.kind in {"category", "text", "voice"}:
            required.add("manage_channels")
            if step.private:
                required.add("manage_roles")
        elif step.kind == "rename":
            required.add("manage_guild")
    perms = guild.me.guild_permissions
    return sorted(name for name in required if not getattr(perms, name, False))


async def apply_layout(guild, plan, reason, completed):
    """Apply already confirmed changes. A partial failure is safe to preview again."""
    created = {}
    created_categories = {}
    for step in plan:
        if step.kind == "role":
            created[(step.kind, step.name)] = await guild.create_role(
                name=step.name, permissions=discord.Permissions.none(), reason=reason
            )
        elif step.kind == "category":
            created_categories[step.name] = await guild.create_category(step.name, reason=reason)
        elif step.kind in {"text", "voice"}:
            category = created_categories.get(step.category) or unique_named(guild.categories, step.category)
            kwargs = {"category": category, "reason": reason}
            if step.private:
                kwargs["overwrites"] = {
                    guild.default_role: discord.PermissionOverwrite(view_channel=False),
                    guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True),
                }
            create = guild.create_text_channel if step.kind == "text" else guild.create_voice_channel
            created[(step.kind, step.name)] = await create(step.name, **kwargs)
        elif step.kind == "rename":
            await guild.edit(name=step.name, reason=reason)
        completed.append(step.display())
    return created


def capture_layout(guild, template, created=None):
    created = created or {}
    roles, channels = {}, {}
    for name in template["roles"]:
        item = created.get(("role", name)) or unique_named(guild.roles, name)
        if item is not None:
            roles[name] = item.id
    for specs in template["categories"].values():
        for spec in specs:
            item = created.get((spec["type"], spec["name"])) or unique_named(
                channel_items(guild, spec["type"]), spec["name"]
            )
            if item is not None:
                channels[spec["key"]] = item.id
    return {"roles": roles, "channels": channels}


def configured_text_channel(guild, key, fallback):
    try:
        channel_id = read_state().get(str(guild.id), {}).get("channels", {}).get(key)
        channel = guild.get_channel(channel_id) if channel_id else None
        if channel and channel in guild.text_channels:
            return channel
    except (OSError, ValueError):
        pass
    return discord.utils.get(guild.text_channels, name=fallback)
