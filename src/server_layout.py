"""Create a configurable Discord server layout from an explicit preview."""
from dataclasses import dataclass
import json
from pathlib import Path
import os
import tempfile
from datetime import datetime, timezone

import discord
from src.cosmetic_roles import COSMETIC_ROLES

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
TEMPLATE_PATH = CONFIG_DIR / "server_template.json"
STATE_PATH = CONFIG_DIR / "guild_layouts.json"
ACCESS_BACKUP_PATH = CONFIG_DIR / "guild_access_backups.json"


@dataclass(frozen=True)
class Change:
    kind: str
    name: str
    category: str = ""
    private: bool = False
    previous: str = ""
    access: str = ""
    channel_id: int = 0
    snapshot: tuple = ()
    arrival: bool = False
    topic: str = ""
    nsfw: bool = False

    def display(self):
        if self.kind == "rename":
            return f"Rename server: {self.previous} → {self.name}"
        if self.kind == "access":
            return f"Set {self.name} (ID {self.channel_id}) in {self.category}: {access_label(self.access)}; replace channel overrides"
        if self.kind == "archive":
            return f"Archive unused default voice {self.name} (ID {self.channel_id}) in {self.category}; staff only, no deletion"
        if self.kind == "topic":
            return f"Fill blank topic for #{self.name}: {self.topic}"
        if self.kind == "age-restriction":
            return f"Mark #{self.name} age-restricted (18+)"
        if self.kind == "welcome":
            return f"Set server system/welcome channel to #{self.name}"
        if self.kind == "campaign-log-position":
            return "Place #neon-hall-of-heroes directly above #neon-goon-city; keep all channel access and other relative ordering."
        if self.kind == "intake-first":
            return f"Move {self.name} category to top of channel list"
        if self.kind == "staff-position":
            return "Position Staff above ordinary template roles (below Goon)"
        if self.kind == "staff-role":
            return f"Create {self.name} role (gold #F1C40F): message moderation, timeout, kick, ban and audit log (not Administrator)"
        where = f" in {self.category}" if self.category else ""
        private = " (private)" if self.private else ""
        access = f" — {access_label(self.access)}" if self.access else ""
        if self.arrival and self.access:
            access += " (Newcomer read-only; @everyone read-only)" if self.access == "welcome" else " (Newcomer and @everyone View Channel denied)"
        colour = " (gold #F1C40F)" if self.kind == "role" and self.name in DEFAULT_GOLD_ROLE_NAMES else ""
        description = f"; topic: {self.topic}" if self.topic else ""
        restriction = "; age-restricted (18+)" if self.nsfw else ""
        return f"Create {self.kind}: {self.name}{where}{private}{access}{colour}{description}{restriction}"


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


def backup_access(guild, plan, role_snapshot=None, colour_snapshot=None):
    """Save the pre-change channel permissions, category IDs, and role positions locally."""
    records = json.loads(ACCESS_BACKUP_PATH.read_text(encoding="utf-8")) if ACCESS_BACKUP_PATH.exists() else {}
    key = str(guild.id)
    existing = records.setdefault(key, [])
    existing.append({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "server_name": guild.name,
        "system_channel_id": getattr(getattr(guild, "system_channel", None), "id", None),
        "roles": {str(role.id): role.position for role in guild.roles},
        "role_snapshot": role_snapshot,
        "role_colours": colour_snapshot,
        "campaign_log_positions": [{"id": step.channel_id, "other_channel_order": step.snapshot}
                                   for step in plan if step.kind == "campaign-log-position"],
        "channel_topics": [{"id": step.channel_id, "old": step.snapshot[0]}
                           for step in plan if step.kind in {"topic", "age-restriction"}],
        "categories": {str(category.id): category.position for category in guild.categories},
        "channels": [{"id": step.channel_id, "name": step.name, "old": step.snapshot}
                     for step in plan if step.kind in {"access", "archive"}],
    })
    del existing[:-1]
    ACCESS_BACKUP_PATH.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=ACCESS_BACKUP_PATH.parent, delete=False) as fp:
        json.dump(records, fp, indent=2)
        tmp = Path(fp.name)
    os.replace(tmp, ACCESS_BACKUP_PATH)


def unique_named(items, name):
    matches = [item for item in items if item.name.casefold() == name.casefold()]
    if len(matches) > 1:
        raise ValueError(f"Multiple objects named {name!r}; resolve the ambiguity before setup.")
    return matches[0] if matches else None


def layout_role(guild, name):
    # Discord creates a managed premium-subscriber role when a server is boosted.
    # Prefer that canonical role over the old manually created template role.
    if name.casefold() == "server booster":
        booster = getattr(guild, "premium_subscriber_role", None)
        if booster is not None:
            return booster
    return unique_named(guild.roles, name)


def channel_items(guild, kind):
    if kind == "text":
        return guild.text_channels
    if kind == "voice":
        return guild.voice_channels
    raise ValueError(f"Unsupported channel type: {kind}")


MANAGED_MODES = {"managed", "managed-clean"}
STAFF_PERMS = ("manage_messages", "moderate_members", "kick_members", "ban_members", "view_audit_log")
DEFAULT_GOLD_ROLE_NAMES = {"Staff", "Royalty", "Server booster"}
COSMETIC_ROLE_COLOURS = {
    "Neon Champion": discord.Colour.gold(),
    "Cursed": discord.Colour.purple(),
    "Grimm's Shield": discord.Colour.dark_gray(),
    "Bloom's Blessing": discord.Colour.magenta(),
}
COSMETIC_ROLE_COLOURS.update({
    name: {"curse": discord.Colour.purple(),
           "bloom": discord.Colour.orange(),
           "grimm": discord.Colour.from_rgb(10, 186, 181)}[persona]
    for persona, names in COSMETIC_ROLES.items() for name in names
})
ACCESS_LABELS = {
    "welcome": "everyone can read; staff and squad can post",
    "members": "Goons / Goonets / legacy Member / Staff / squad access",
    "campaign-log": "Goons / Goonets / legacy Member / Staff read-only; squad bots and owner post (administrator bypass)",
    "royalty": "Royalty / Staff / squad access",
    "staff": "Staff / squad access (administrators bypass Discord restrictions)",
}


def access_label(access):
    return ACCESS_LABELS[access]


def scoped_channel(guild, kind, name, category):
    items = channel_items(guild, kind)
    scoped = [item for item in items if getattr(getattr(item, "category", None), "name", None) == category]
    return unique_named(scoped, name) or unique_named(items, name)


def snapshot_channel(channel):
    return (getattr(channel, "category_id", None), tuple(sorted(
        (target.id, type(target).__name__, *[part.value for part in overwrite.pair()])
        for target, overwrite in channel.overwrites.items()
    )))


def trusted_bots(guild):
    members = {guild.me.id: guild.me}
    for name in ("GRIMM", "BLOOM", "CURSE", "GOON"):
        value = os.getenv(f"{name}_APPLICATION_ID", "")
        member = guild.get_member(int(value)) if value.isdigit() else None
        if member is not None and member.bot:
            members[member.id] = member
    return list(members.values())


def access_overwrites(guild, access, kind, created=None, arrival=False):
    created = created or {}

    def role(name):
        result = created.get(("role", name)) or unique_named(guild.roles, name)
        if result is None:
            raise ValueError(f"Missing role {name}; preview again.")
        return result

    if access not in ACCESS_LABELS:
        raise ValueError(f"Unknown access policy {access!r}.")
    everyone = discord.PermissionOverwrite(view_channel=access == "welcome")
    if access == "welcome":
        everyone.update(send_messages=False, send_messages_in_threads=False, create_public_threads=False,
                        create_private_threads=False, read_message_history=True)
    if kind == "voice":
        allowed = discord.PermissionOverwrite(view_channel=True, connect=True, speak=True)
    else:
        allowed = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
    if access == "campaign-log":
        read_only = discord.PermissionOverwrite(view_channel=True, read_message_history=True,
                                                send_messages=False, send_messages_in_threads=False,
                                                create_public_threads=False, create_private_threads=False,
                                                add_reactions=False, use_application_commands=False)
        everyone.update(send_messages=False, send_messages_in_threads=False, create_public_threads=False,
                        create_private_threads=False, add_reactions=False, use_application_commands=False)
        overwrites = {guild.default_role: everyone, role("Staff"): read_only, role("Member"): read_only}
    else:
        read_only = None
        overwrites = {guild.default_role: everyone, role("Staff"): allowed}
        if access in {"members", "royalty"}:
            overwrites[role("Member" if access == "members" else "Royalty")] = allowed
    for bot in trusted_bots(guild):
        overwrites[bot] = allowed
    if arrival:
        from src.arrival_gate import arrival_overwrite
        overwrites[role("Newcomer")] = arrival_overwrite(access == "welcome")
        if access in {"members", "campaign-log"}:
            for name in ("Goons", "Goonets"):
                overwrites[role(name)] = read_only or allowed
    return overwrites


def matching_access(guild, channel, access, kind, arrival=False):
    try:
        current = dict(channel.overwrites)
        if arrival:
            # The separately previewed arrival gate owns only this override.
            newcomer = unique_named(guild.roles, "Newcomer")
            if newcomer is not None:
                current.pop(newcomer, None)
            for name in ("Goons", "Goonets"):
                label = unique_named(guild.roles, name)
                if label:
                    current.pop(label, None)
        return current == access_overwrites(guild, access, kind)
    except ValueError:
        return False


def default_voice(guild):
    matches = [channel for channel in guild.voice_channels if channel.name.casefold() == "general"
               and getattr(getattr(channel, "category", None), "name", "Voice Channels") == "Voice Channels"
               and not channel.members]
    return matches[0] if len(matches) == 1 else None


CAMPAIGN_LOG = "neon-hall-of-heroes"
CAMPAIGN_CHANNEL = "neon-goon-city"
CAMPAIGN_CATEGORY = "Side Quests"


def _in_campaign_category(channel):
    return getattr(getattr(channel, "category", None), "name", None) == CAMPAIGN_CATEGORY


def _safe_campaign_source(guild, channel):
    if not _in_campaign_category(channel):
        raise ValueError("Campaign channel is outside Side Quests; review its access before adding the Hall of Heroes.")
    # The mirror is only for the ordinary campaign audience. Any custom
    # individual/role visibility restriction could exclude a current Member;
    # never create a broader audience by guessing its intended semantics.
    ordinary_names = {"Member", "Staff", "Goons", "Goonets", "Newcomer"}
    ordinary = {role.id: role.name for role in guild.roles if role.name in ordinary_names}
    bot_ids = {member.id for member in trusted_bots(guild)}
    for target, overwrite in channel.overwrites.items():
        if target.id in bot_ids or target.id == guild.default_role.id:
            continue
        name = ordinary.get(target.id)
        if name == "Newcomer":
            if overwrite.view_channel is True or overwrite.read_message_history is True:
                raise ValueError("Campaign arrival access is not restricted; review permissions.")
        elif name in {"Member", "Staff", "Goons", "Goonets"}:
            if overwrite.view_channel is False or overwrite.read_message_history is False:
                raise ValueError("Campaign has custom access restrictions; Hall of Heroes setup would expose a broader audience.")
        elif overwrite.view_channel is not None or overwrite.read_message_history is not None:
            raise ValueError("Campaign has custom role/member visibility; review before creating the Hall of Heroes.")
    for name in ("Member", "Staff"):
        role = unique_named(guild.roles, name)
        if role is None or channel.overwrites_for(role).view_channel is not True or channel.overwrites_for(role).read_message_history is not True:
            raise ValueError(f"Campaign does not explicitly grant {name} view/history; Hall of Heroes access cannot be verified.")
    if bool(getattr(channel, "is_nsfw", lambda: False)()):
        raise ValueError("Campaign is age-restricted; a non-age-restricted Hall of Heroes would expose a broader audience.")


def _text_siblings(channels, category_id):
    return sorted((channel for channel in channels if getattr(channel, "category_id", None) == category_id
                   and getattr(channel, "type", None) in (discord.ChannelType.text, discord.ChannelType.news)),
                  key=lambda channel: (channel.position, channel.id))


def plan_campaign_log(guild, template, arrival):
    specs = {item["key"]: (category, item) for category, items in template["categories"].items() for item in items}
    if not arrival:
        raise ValueError("Hall of Heroes requires the arrival-gated server template.")
    if ("campaign" not in specs or specs["campaign"][0] != CAMPAIGN_CATEGORY
            or specs["campaign"][1]["name"] != CAMPAIGN_CHANNEL
            or specs["campaign-log"][0] != CAMPAIGN_CATEGORY
            or specs["campaign-log"][1]["name"] != CAMPAIGN_LOG):
        raise ValueError("Hall of Heroes and campaign must be in the designated Side Quests channels.")
    campaign = unique_named(guild.text_channels, CAMPAIGN_CHANNEL)
    log = unique_named(guild.text_channels, CAMPAIGN_LOG)
    if campaign is not None:
        _safe_campaign_source(guild, campaign)
    if log is not None:
        if (not _in_campaign_category(log) or bool(getattr(log, "is_nsfw", lambda: False)())
                or dict(log.overwrites) != access_overwrites(guild, "campaign-log", "text", arrival=True)):
            raise ValueError("Existing Hall of Heroes has unverified access; leave it unchanged and review manually.")
    if campaign is not None and log is not None:
        siblings = _text_siblings(guild.text_channels, campaign.category_id)
        ids = [item.id for item in siblings]
        if ids.index(log.id) + 1 == ids.index(campaign.id):
            return []
    snapshot = tuple(item.id for item in _text_siblings(guild.text_channels, campaign.category_id)
                     if log is None or item.id != log.id) if campaign is not None else ()
    return [Change("campaign-log-position", CAMPAIGN_LOG, CAMPAIGN_CATEGORY,
                   channel_id=log.id if log else 0, snapshot=snapshot)]


async def place_campaign_log(guild, step, created, reason):
    channels = await guild.fetch_channels()
    log = unique_named(channels, CAMPAIGN_LOG)
    campaign = unique_named(channels, CAMPAIGN_CHANNEL)
    category = unique_named([channel for channel in channels if channel.type == discord.ChannelType.category], CAMPAIGN_CATEGORY)
    if log is None or campaign is None or category is None or log.category_id != category.id or campaign.category_id != category.id:
        raise ValueError("Hall of Heroes or campaign channel missing; preview again.")
    expected_log = created.get(("text", CAMPAIGN_LOG))
    if (step.channel_id and log.id != step.channel_id) or (expected_log and log.id != expected_log.id):
        raise ValueError("Hall of Heroes changed during setup; preview again.")
    siblings = _text_siblings(channels, campaign.category_id)
    ids = [item.id for item in siblings]
    if ids.index(log.id) + 1 != ids.index(campaign.id):
        previous = [item for item in ids if item in step.snapshot]
        if previous != list(step.snapshot):
            raise ValueError("Side Quests channel order changed after preview; preview again.")
        await log.move(before=campaign, reason=reason)
        final = _text_siblings(await guild.fetch_channels(), campaign.category_id)
        final_ids = [item.id for item in final]
        if final_ids.index(log.id) + 1 != final_ids.index(campaign.id) or [item for item in final_ids if item != log.id] != [
                item for item in ids if item != log.id]:
            raise ValueError("Hall of Heroes position could not be verified; preview again.")


def plan_layout(guild, template, mode="existing", name=None):
    """Default modes remain additive; managed modes explicitly preview access changes."""
    if mode not in {"existing", "fresh", *MANAGED_MODES}:
        raise ValueError("Choose existing, fresh, managed or managed-clean mode.")
    managed = mode in MANAGED_MODES
    gate = "Newcomer" in template["roles"]
    if managed or gate:
        required_roles = {"Staff", "Goons", "Goonets"} if gate else {"Staff"}
        for specs in template["categories"].values():
            for spec in specs:
                access = spec.get("access")
                if (gate and not access) or (access and access not in ACCESS_LABELS):
                    raise ValueError(f"Unknown or missing access policy: {access}")
                if access in {"members", "royalty", "campaign-log"}:
                    required_roles.add("Royalty" if access == "royalty" else "Member")
        if not required_roles.issubset(template["roles"]):
            raise ValueError("Managed template is missing Staff, Member or Royalty roles required by its access policies.")
        for role_name in required_roles:
            role = unique_named(guild.roles, role_name)
            if role is not None and (role.managed or role.is_default()):
                raise ValueError(f"Managed access needs an ordinary role named {role_name}.")
    if mode == "existing" and name:
        raise ValueError("Existing mode never renames a server. Use fresh mode explicitly.")
    changes = []
    # New Discord roles are placed at the bottom. Create new self-selectable
    # labels after Member and other template roles; never reposition existing labels.
    label_names = {"goons", "goonets", "newcomer"}
    ordered_roles = ([role for role in template["roles"] if role.casefold() not in label_names]
                     + [role for role in template["roles"] if role.casefold() in label_names])
    if gate and "Staff" in ordered_roles:
        # Discord inserts new roles at the bottom: create Staff before Member,
        # then Member before the cosmetic labels and arrival role.
        ordered_roles.remove("Staff")
        ordered_roles.insert(0, "Staff")
    for role in ordered_roles:
        if role == "Staff" and not (managed or gate):
            continue
        if layout_role(guild, role) is None:
            changes.append(Change("staff-role" if managed and role == "Staff" else "role", role))
    if managed:
        staff = unique_named(guild.roles, "Staff")
        ordinary_names = [role for role in template["roles"] if role.casefold() not in {"staff", "server booster"}]
        ordinary = [unique_named(guild.roles, role) for role in ordinary_names]
        existing_ordinary = [role for role in ordinary if role is not None]
        if staff is None or any(role is None for role in ordinary) or any(role >= staff for role in existing_ordinary):
            if any(role >= guild.me.top_role for role in existing_ordinary) or (staff and staff >= guild.me.top_role):
                raise ValueError("Move Goon's role above the template roles before managed setup.")
            changes.append(Change("staff-position", "Staff", snapshot=tuple(ordinary_names)))
    for category, channels in template["categories"].items():
        if unique_named(guild.categories, category) is None:
            changes.append(Change("category", category))
        for spec in channels:
            kind, channel_name = spec["type"], spec["name"]
            existing = scoped_channel(guild, kind, channel_name, category) if managed else unique_named(channel_items(guild, kind), channel_name)
            access = spec.get("access", "") if managed or (gate and existing is None) else ""
            topic = spec.get("topic", "")
            nsfw = spec.get("nsfw", False)
            if topic and (kind != "text" or not isinstance(topic, str) or len(topic) > 1024):
                raise ValueError(f"Invalid topic for {channel_name}; text channels only, maximum 1024 characters.")
            if nsfw and kind != "text":
                raise ValueError(f"Invalid age restriction for {channel_name}; text channels only.")
            if existing is None:
                changes.append(Change(kind, channel_name, category, spec.get("private", False), access=access,
                                      arrival=gate, topic=topic, nsfw=nsfw))
            elif access and (getattr(getattr(existing, "category", None), "name", None) != category
                             or not matching_access(guild, existing, access, kind, arrival=gate)):
                changes.append(Change("access", channel_name, category, access=access, channel_id=existing.id,
                                      snapshot=snapshot_channel(existing), previous=kind, arrival=gate))
            if existing is not None and topic and not (getattr(existing, "topic", None) or "").strip():
                changes.append(Change("topic", channel_name, category, channel_id=existing.id,
                                      snapshot=(getattr(existing, "topic", None),), topic=topic))
            if existing is not None and nsfw and not getattr(existing, "nsfw", False):
                changes.append(Change("age-restriction", channel_name, category, channel_id=existing.id,
                                      snapshot=(False,), nsfw=True))
            if (managed or gate) and spec.get("key") == "welcome" and getattr(guild, "system_channel", None) != existing:
                changes.append(Change("welcome", channel_name, category, channel_id=existing.id if existing else 0))
            elif (managed or gate) and spec.get("key") == "welcome" and existing is None:
                changes.append(Change("welcome", channel_name, category))
    log_specs = [spec for specs in template["categories"].values() for spec in specs if spec.get("key") == "campaign-log"]
    if log_specs:
        changes.extend(plan_campaign_log(guild, template, gate))
    if managed and "Intake" in template["categories"]:
        intake = unique_named(guild.categories, "Intake")
        if not intake or intake.position != 0:
            changes.append(Change("intake-first", "Intake"))
    targets_general_voice = any(spec["type"] == "voice" and spec["name"].casefold() == "general"
                                for specs in template["categories"].values() for spec in specs)
    if (mode == "managed-clean" and not targets_general_voice
            and "Bot management" in template["categories"] and (legacy := default_voice(guild))):
        changes.append(Change("archive", legacy.name, "Bot management", access="staff", channel_id=legacy.id,
                              snapshot=snapshot_channel(legacy), previous="voice"))
    if mode == "fresh" or managed:
        new_name = (name or template["server_name"]).strip()
        if not 2 <= len(new_name) <= 100:
            raise ValueError("Server name must be between 2 and 100 characters.")
        if guild.name != new_name:
            changes.append(Change("rename", new_name, previous=guild.name))
    return changes


def missing_permissions(guild, plan):
    required = set()
    for step in plan:
        if step.kind in {"role", "staff-role", "staff-position"}:
            required.add("manage_roles")
            if step.kind == "staff-role":
                required.update(STAFF_PERMS)
        elif step.kind in {"category", "text", "voice"}:
            required.add("manage_channels")
            if step.private or step.access:
                required.add("manage_roles")
        elif step.kind in {"access", "archive"}:
            required.update({"manage_channels", "manage_roles"})
        elif step.kind in {"intake-first", "campaign-log-position", "topic", "age-restriction"}:
            required.add("manage_channels")
        elif step.kind in {"rename", "welcome"}:
            required.add("manage_guild")
    perms = guild.me.guild_permissions
    return sorted(name for name in required if not getattr(perms, name, False))


async def apply_layout(guild, plan, reason, completed):
    """Apply already confirmed changes. A partial failure is safe to preview again."""
    created = {}
    created_categories = {}
    for step in plan:
        if step.kind in {"role", "staff-role"}:
            perms = discord.Permissions.none()
            if step.kind == "staff-role":
                perms.update(**dict.fromkeys(STAFF_PERMS, True))
            options = {}
            if step.name in COSMETIC_ROLE_COLOURS:
                options["colour"] = COSMETIC_ROLE_COLOURS[step.name]
            if step.name in DEFAULT_GOLD_ROLE_NAMES:
                options["colour"] = discord.Colour(0xF1C40F)
            if step.name in COSMETIC_ROLE_COLOURS or step.name in {"Goons", "Goonets", "Newcomer", "Member"}:
                options["mentionable"] = False
            created[("role", step.name)] = await guild.create_role(
                name=step.name, permissions=perms, reason=reason, **options
            )
        elif step.kind == "staff-position":
            # Refresh roles after creation; gateway role positions can be stale.
            refreshed = await guild.fetch_roles()
            staff = unique_named(refreshed, "Staff")
            ordinary = [unique_named(refreshed, name) for name in step.snapshot]
            top = discord.utils.get(refreshed, id=guild.me.top_role.id)
            if staff is None or top is None or any(role is None for role in ordinary):
                raise ValueError("Template roles unavailable; preview again.")
            if any(role >= top for role in [staff, *ordinary]):
                raise ValueError("Move Goon's role above the template roles before managed setup.")
            if ordinary and any(role >= staff for role in ordinary):
                await guild.edit_role_positions(positions={staff: max(role.position for role in ordinary)}, reason=reason)
        elif step.kind == "category":
            created_categories[step.name] = await guild.create_category(step.name, reason=reason)
        elif step.kind in {"text", "voice"}:
            category = created_categories.get(step.category) or unique_named(guild.categories, step.category)
            kwargs = {"category": category, "reason": reason}
            if step.access:
                kwargs["overwrites"] = access_overwrites(guild, step.access, step.kind, created, arrival=step.arrival)
            elif step.private:
                kwargs["overwrites"] = {
                    guild.default_role: discord.PermissionOverwrite(view_channel=False),
                    guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True),
                }
            if step.kind == "text":
                if step.topic:
                    kwargs["topic"] = step.topic
                if step.nsfw:
                    kwargs["nsfw"] = True
            create = guild.create_text_channel if step.kind == "text" else guild.create_voice_channel
            created[(step.kind, step.name)] = await create(step.name, **kwargs)
        elif step.kind in {"access", "archive"}:
            channel = guild.get_channel(step.channel_id)
            if channel is None or snapshot_channel(channel) != step.snapshot:
                raise ValueError(f"Channel {step.name} changed after preview; preview again.")
            if step.kind == "archive" and channel.members:
                raise ValueError("Default voice is now occupied; preview again.")
            category = created_categories.get(step.category) or unique_named(guild.categories, step.category)
            kwargs = {"category": category, "overwrites": access_overwrites(guild, step.access, step.previous, created, arrival=step.arrival),
                      "reason": reason}
            if step.kind == "archive":
                kwargs["name"] = "legacy-general"
            updated = await channel.edit(**kwargs)
            if step.kind == "access":
                created[(step.previous, step.name)] = updated or channel
        elif step.kind in {"topic", "age-restriction"}:
            # REST refresh prevents overwriting descriptions changed after preview.
            channel = await guild.fetch_channel(step.channel_id)
            if channel.id != step.channel_id or channel.name != step.name or channel.type != discord.ChannelType.text:
                raise ValueError(f"Channel {step.name} changed after preview; preview again.")
            if step.kind == "topic":
                if (channel.topic,) != step.snapshot or (channel.topic or "").strip():
                    raise ValueError(f"Topic for {step.name} changed after preview; preview again.")
                updated = await channel.edit(topic=step.topic, reason=reason)
                if updated.topic != step.topic:
                    raise ValueError(f"Topic for {step.name} could not be verified; preview again.")
            else:
                if (channel.nsfw,) != step.snapshot:
                    raise ValueError(f"Age restriction for {step.name} changed after preview; preview again.")
                updated = await channel.edit(nsfw=True, reason=reason)
                if not updated.nsfw:
                    raise ValueError(f"Age restriction for {step.name} could not be verified; preview again.")
        elif step.kind == "welcome":
            channel = created.get(("text", step.name)) or guild.get_channel(step.channel_id)
            if channel is None:
                raise ValueError("Welcome channel unavailable; preview again.")
            await guild.edit(system_channel=channel, reason=reason)
        elif step.kind == "campaign-log-position":
            await place_campaign_log(guild, step, created, reason)
        elif step.kind == "intake-first":
            category = created_categories.get(step.name) or unique_named(guild.categories, step.name)
            await category.edit(position=0, reason=reason)
        elif step.kind == "rename":
            await guild.edit(name=step.name, reason=reason)
        completed.append(step.display())
    return created


def capture_layout(guild, template, created=None):
    created = created or {}
    roles, channels = {}, {}
    for name in template["roles"]:
        item = created.get(("role", name)) or layout_role(guild, name)
        if item is not None:
            roles[name] = item.id
    for category, specs in template["categories"].items():
        for spec in specs:
            item = created.get((spec["type"], spec["name"])) or scoped_channel(
                guild, spec["type"], spec["name"], category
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


def public_announcement_channel(guild):
    """Unfiltered scheduled gifts belong only in Gooning (or legacy General)."""
    for key in ("gooning", "general"):
        channel = configured_text_channel(guild, key, key)
        if channel is not None and channel.permissions_for(guild.me).send_messages:
            return channel
    return None
