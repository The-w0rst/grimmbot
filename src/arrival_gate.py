"""Previewed arrival-only permissions and recovery-safe Newcomer assignment."""
from dataclasses import dataclass
import logging

import discord

from src import server_layout
from src.activity_logger import audit_action
from src.role_safety import SENSITIVE_ROLE_FLAGS

NAME = "Newcomer"
VERSION = 2
ACCESS_NAMES = ("Goons", "Goonets")
logger = logging.getLogger(__name__)
WELCOME_WRITES = ("send_messages", "send_messages_in_threads", "create_public_threads", "create_private_threads")
REPAIRABLE_BASELINE = ("create_expressions", "mention_everyone", "create_events")
BASELINE_RISK = set(SENSITIVE_ROLE_FLAGS) | {
    "manage_nicknames", "mute_members", "deafen_members", "move_members", "create_events", "create_expressions", "manage_expressions",
}


class GateError(RuntimeError):
    """Safe explanation of an onboarding gate blocker."""


def enabled(template):
    return NAME in template["roles"]


def arrival_overwrite(welcome):
    if welcome:
        return discord.PermissionOverwrite(view_channel=True, read_message_history=True,
                                           **dict.fromkeys(WELCOME_WRITES, False), add_reactions=False)
    return discord.PermissionOverwrite(view_channel=False)


def _pair(overwrite):
    return tuple(part.value for part in overwrite.pair())


def _from_pair(pair):
    return discord.PermissionOverwrite.from_pair(discord.Permissions(pair[0]), discord.Permissions(pair[1]))


def _new_default(channel, default, welcome):
    overwrite = channel.overwrites_for(default)
    if welcome:
        overwrite.update(view_channel=True, read_message_history=True, **dict.fromkeys(WELCOME_WRITES, False))
    else:
        overwrite.update(view_channel=False)
    return overwrite


def _content_channels(channels):
    # A category contains no messages or voice. Changing its overwrites can
    # propagate to existing synced children, so gate each actual content channel.
    return [channel for channel in channels if channel.type != discord.ChannelType.category]


def _role_ids(member):
    raw = getattr(member, "_roles", None)
    ids = set(raw) if raw is not None else {role.id for role in member.roles}
    return ids | {member.guild.id}


def _roles(guild, roles, ids=None):
    def unique(name):
        matches = [role for role in roles if role.name.casefold() == name.casefold()]
        if len(matches) != 1:
            raise GateError(f"Exactly one safe {name} role is required.")
        return matches[0]

    if guild.me is None or not guild.me.guild_permissions.manage_roles:
        raise GateError("The bot needs Manage Roles to operate the arrival gate.")
    newcomer, member = unique(NAME), unique("Member")
    labels = tuple(unique(name) for name in ACCESS_NAMES)
    top = next((role for role in roles if role.id == guild.me.top_role.id), None)
    staff = [role for role in roles if role.name.casefold() == "staff"]
    if len(staff) > 1:
        raise GateError("Resolve ambiguous Staff roles before enabling arrival access.")
    if ids is not None and (newcomer.id != ids.get("role_id") or member.id != ids.get("member_id")):
        raise GateError("The configured Newcomer or Member role changed. Preview setup again.")
    for role in (newcomer, member, *labels):
        if (role.guild.id != guild.id or role.managed or role.is_default() or role.mentionable
                or role.permissions.value != 0 or top is None or role >= top):
            raise GateError(f"{role.name} must be an unmanaged, non-mentionable, permissionless role below the bot.")
    if newcomer >= member or (staff and (member >= staff[0] or newcomer >= staff[0])):
        raise GateError("Newcomer must be below Member and Staff; Member must be below Staff when Staff exists. Reorder manually.")
    if any(label >= member or label >= top or (staff and label >= staff[0]) or newcomer >= label for label in labels):
        raise GateError("Move Goons and Goonets below Member and Staff, but above Newcomer, manually.")
    if ids is not None and ids.get("access_ids") != [role.id for role in labels]:
        raise GateError("Configured Goons/Goonets roles changed; preview setup again.")
    return newcomer, member, top


def access_roles(roles):
    return tuple(server_layout.unique_named(roles, name) for name in ACCESS_NAMES)


def _private_channels(guild, channels, configured):
    categories = {channel.id: channel.name.casefold() for channel in channels if channel.type == discord.ChannelType.category}
    private_ids = {configured.get(key) for key in ("bot-logs", "royalty-chat", "royalty-voice")}
    return [channel for channel in _content_channels(channels)
            if channel.id in private_ids or channel.name.casefold() in {"bot-logs", "royalty-chat", "the-baby-yap"}
            or categories.get(getattr(channel, "category_id", None), "") in {"royalty", "bot management"}
            or getattr(getattr(channel, "category", None), "name", "").casefold() in {"royalty", "bot management"}]


def _unsafe_default(guild, roles):
    default = next((role for role in roles if role.id == guild.id), guild.default_role)
    return any(getattr(default.permissions, flag, False) for flag in BASELINE_RISK)


def validate(guild, roles, channels, gate, configured, require_system_channel=True):
    """Return current Newcomer/Member roles only when the entire live gate is safe."""
    if not isinstance(gate, dict) or not all(isinstance(gate.get(key), int) and gate[key] > 0
                                             for key in ("role_id", "member_id", "welcome_id")):
        raise GateError("Arrival setup is not verified; ask staff to preview setup.")
    if _unsafe_default(guild, roles):
        raise GateError("@everyone has elevated permissions; arrival restrictions cannot be guaranteed.")
    newcomer, member, top = _roles(guild, roles, gate)
    if gate.get("version") != VERSION or gate.get("welcome_id") != configured.get("welcome"):
        raise GateError("Arrival setup is not verified; ask staff to preview setup.")
    welcome_id = gate["welcome_id"]
    welcome = next((channel for channel in _content_channels(channels) if channel.id == welcome_id), None)
    if welcome is None or welcome.type not in (discord.ChannelType.text, discord.ChannelType.news):
        raise GateError("The configured New Here text channel is missing.")
    if require_system_channel and getattr(getattr(guild, "system_channel", None), "id", None) != welcome_id:
        raise GateError("New Here must be the server welcome channel; rerun setup.")
    for channel in _content_channels(channels):
        for role in (guild.default_role, member, *access_roles(roles)):
            allowed, _ = channel.overwrites_for(role).pair()
            if any(getattr(allowed, flag, False) for flag in BASELINE_RISK):
                raise GateError(f"{role.name} has elevated channel permissions in #{channel.name}; review them manually.")
        for role in access_roles(roles):
            if _pair(channel.overwrites_for(role)) != _pair(channel.overwrites_for(member)):
                raise GateError(f"{role.name} access does not match legacy Member in #{channel.name}; rerun setup.")
        is_welcome = channel.id == welcome_id
        default_perms = channel.permissions_for(guild.default_role)
        arrival_perms = channel.permissions_for(newcomer)
        if _pair(channel.overwrites_for(newcomer)) != _pair(arrival_overwrite(is_welcome)):
            raise GateError(f"Arrival overwrite changed in #{channel.name}; rerun setup.")
        if is_welcome:
            if not (default_perms.view_channel and default_perms.read_message_history
                    and arrival_perms.view_channel and arrival_perms.read_message_history):
                raise GateError("New Here must be readable by arrivals.")
            if any(getattr(default_perms, flag, False) or getattr(arrival_perms, flag, False) for flag in WELCOME_WRITES):
                raise GateError("New Here must be read-only for arrivals.")
        elif (channel.overwrites_for(guild.default_role).view_channel is not False
                or default_perms.view_channel or arrival_perms.view_channel):
            raise GateError(f"#{channel.name} is accessible before onboarding; rerun setup.")
    for channel in _private_channels(guild, channels, configured):
        if channel.permissions_for(member).view_channel:
            raise GateError(f"Member must not unlock the private channel #{channel.name}.")
    return newcomer, member, top


async def current_gate(guild, roles=None, channels=None):
    state = server_layout.read_state().get(str(guild.id), {})
    gate = state.get("arrival_gate", {})
    if not isinstance(gate, dict) or gate.get("version") != VERSION:
        raise GateError("Arrival setup is not verified; ask staff to preview setup.")
    roles = await guild.fetch_roles() if roles is None else roles
    channels = await guild.fetch_channels() if channels is None else channels
    return validate(guild, roles, channels, gate, state.get("channels", {}))


def _ordered(roles, guild_id):
    # Discord's equal-position tie-break: higher snowflake is lower role.
    return sorted(roles, key=lambda role: (role.id != guild_id, role.position, -role.id))


def _snapshot_order(rows, guild_id):
    return tuple(row[0] for row in sorted(rows, key=lambda row: (row[0] != guild_id, row[2], -row[0])))


def _role_snapshot(roles):
    return tuple(sorted((role.id, role.name, role.position, role.permissions.value, role.managed, role.mentionable)
                        for role in roles))


@dataclass(frozen=True)
class RoleRepair:
    before: tuple
    after: tuple
    baseline_flags: tuple
    moved: tuple

    def display(self):
        lines = []
        if self.baseline_flags:
            lines.append("@everyone guild permissions: disable " + ", ".join(
                flag.replace("_", " ") for flag in self.baseline_flags) + "; preserve all other permissions.")
        previous = {row[0]: row for row in self.before}
        for row in self.after:
            if row[0] in self.moved:
                lines.append(f"Move {row[1]} (ID {row[0]}) from position {previous[row[0]][2]} to {row[2]}, "
                             "below Member and Staff; only cosmetic/access hierarchy changes.")
        if self.moved:
            shifts = [f"{row[1]} (ID {row[0]}): {previous[row[0]][2]} → {row[2]}"
                      for row in self.after if row[0] not in self.moved and row[2] != previous[row[0]][2]]
            if shifts:
                lines.append("Unavoidable numeric shifts (no relative order or permission changes): " + "; ".join(shifts))
            lines.append("Other roles retain their relative order and permissions; original positions are backed up.")
        return lines

    @property
    def changed(self):
        return bool(self.baseline_flags or self.moved)


def _plan_repair(guild, roles, member, arrival, labels, staff, top, blockers):
    before = _role_snapshot(roles)
    default = next((role for role in roles if role.id == guild.id), None)
    if default is None:
        blockers.append("Cannot verify @everyone role.")
        return RoleRepair(before, before, (), ())
    flags = tuple(flag for flag in REPAIRABLE_BASELINE if getattr(default.permissions, flag, False))
    permission = discord.Permissions(default.permissions.value)
    permission.update(**dict.fromkeys(flags, False))
    if any(getattr(permission, flag, False) for flag in BASELINE_RISK):
        blockers.append("@everyone has elevated permissions beyond the safe automatic repair; review them manually.")
    # Only lower safe existing labels. This never raises a user's hierarchy.
    to_move = [label for label in labels if label and member and label >= member]
    positions = {role.id: role.position for role in roles}
    moved = []
    if to_move:
        ordered = _ordered(roles, guild.id)
        original_order = list(ordered)
        if (top is None or member >= top or (staff and member >= staff)
                or any(label >= top or label.managed or label.mentionable or label.permissions.value for label in to_move)
                or (arrival and arrival >= member)):
            blockers.append("Goons/Goonets hierarchy cannot be repaired safely below Member.")
        else:
            for label in [role for role in original_order if role in to_move]:
                ordered.remove(label)
                ordered.insert(ordered.index(member), label)
                moved.append(label.id)
            # Reuse existing numeric slots where possible; only shifted range
            # needs normalization. Ties are legal and resolved by snowflake ID.
            first = next(i for i, (old, new) in enumerate(zip(original_order, ordered)) if old.id != new.id)
            last = max(i for i, (old, new) in enumerate(zip(original_order, ordered)) if old.id != new.id)
            slots = [role.position for role in original_order[first:last + 1]]
            if len(set(slots)) != len(slots):
                # Expand over tied boundary roles without crossing Goon.
                while first > 1 and original_order[first - 1].position == original_order[first].position:
                    first -= 1
                while last + 1 < len(ordered) and original_order[last + 1].position == original_order[last].position:
                    last += 1
                lower = original_order[first - 1].position + 1
                upper = original_order[last + 1].position if last + 1 < len(ordered) else top.position
                if lower + last - first >= upper:
                    # Use all below-bot slots if that permits a stable order.
                    first, last = 1, original_order.index(top) - 1
                    lower, upper = 1, top.position
                if last >= original_order.index(top) or lower + last - first >= upper:
                    blockers.append("Not enough distinct positions below Goon to safely repair tied role hierarchy.")
                    moved.clear()
                    return RoleRepair(before, before, flags, ())
                slots = list(range(lower, lower + last - first + 1))
            for role, position in zip(ordered[first:last + 1], slots):
                positions[role.id] = position
            # Confirm the proposed position assignment itself produces the exact order.
            proposed = sorted(roles, key=lambda role: (role.id != guild.id, positions[role.id], -role.id))
            if proposed != ordered:
                # A tie at an outer boundary may affect the order despite
                # unique slots inside the moved range. Normalize below Goon
                # only when enough distinct positions exist.
                end = original_order.index(top)
                if end <= top.position:
                    for index, role in enumerate(ordered[1:end], 1):
                        positions[role.id] = index
                    proposed = sorted(roles, key=lambda role: (role.id != guild.id, positions[role.id], -role.id))
                if proposed != ordered:
                    blockers.append("Role order would remain ambiguous after repair; no changes will be applied.")
                    moved.clear()
                    positions = {role.id: role.position for role in roles}
    after = tuple((role_id, name, positions[role_id], permission.value if role_id == guild.id else value, managed, mentionable)
                  for role_id, name, _, value, managed, mentionable in before)
    return RoleRepair(before, after, flags, tuple(moved))


async def apply_repair(guild, repair, reason, completed, actor_id):
    if repair is None or not repair.changed:
        return
    fresh = await guild.fetch_roles()
    if _role_snapshot(fresh) != repair.before:
        raise GateError("Role permissions or hierarchy changed after preview; preview again.")
    old = {row[0]: row for row in repair.before}
    expected = {row[0]: row for row in repair.after}
    by_id = {role.id: role for role in fresh}
    if repair.baseline_flags:
        await by_id[guild.id].edit(permissions=discord.Permissions(expected[guild.id][3]), reason=reason)
        completed.append("@everyone: disabled only " + ", ".join(repair.baseline_flags))
        if not audit_action("arrival_baseline_permissions", guild.id, actor_id=actor_id, role_id=guild.id):
            completed.append("Baseline permission edit applied; local audit write failed (backup retained).")
        fresh = await guild.fetch_roles()
        provisional = tuple(expected[guild.id] if row[0] == guild.id else row for row in repair.before)
        if _role_snapshot(fresh) != provisional:
            raise GateError("Baseline permissions or role positions could not be verified; preview again.")
        by_id = {role.id: role for role in fresh}
    if repair.moved:
        # Discord's own role-move algorithm sends the position changes of shifted
        # roles as well. Specify exact final numbers, then verify all roles.
        positions = {by_id[role_id]: row[2] for role_id, row in expected.items() if old[role_id][2] != row[2]}
        await guild.edit_role_positions(positions=positions, reason=reason)
        completed.append("Goons/Goonets moved below Member and Staff; other role ordering preserved.")
        for role_id in repair.moved:
            if not audit_action("arrival_access_role_position", guild.id, actor_id=actor_id, role_id=role_id):
                completed.append("Access role position edit applied; local audit write failed (backup retained).")
        fresh = await guild.fetch_roles()
    final = _role_snapshot(fresh)
    # Discord may normalize numeric positions. The user-approved consequence
    # is the exact relative hierarchy and unchanged role data/permissions.

    def metadata(rows):
        return tuple(row[:2] + row[3:] for row in rows)

    if (metadata(final) != metadata(repair.after)
            or _snapshot_order(final, guild.id) != _snapshot_order(repair.after, guild.id)):
        raise GateError("Role repair did not produce the previewed result; preview again.")


@dataclass(frozen=True)
class GateStep:
    channel_id: int
    name: str
    welcome: bool
    snapshot: tuple
    old_default: tuple
    new_default: tuple
    old_arrival: tuple
    new_arrival: tuple
    label_changes: tuple = ()

    def display(self):
        def details(old, new):
            before, after = _from_pair(old), _from_pair(new)
            fields = tuple(flag for flag, _ in before)
            words = {True: "allow", False: "deny", None: "inherit"}
            return ", ".join(f"{flag.replace('_', ' ')} {words[getattr(before, flag)]} → {words[getattr(after, flag)]}"
                             for flag in fields if getattr(before, flag) != getattr(after, flag))
        changes = []
        if self.old_default != self.new_default:
            title = "@everyone read-only" if self.welcome else "@everyone View Channel deny"
            changes.append(f"{title} ({details(self.old_default, self.new_default)})")
        if self.old_arrival != self.new_arrival:
            title = "Newcomer read-only" if self.welcome else "Newcomer View Channel deny"
            changes.append(f"{title} ({details(self.old_arrival, self.new_arrival)})")
        for name, _, old, new in self.label_changes:
            changes.append(f"{name} copy legacy Member overwrite ({details(old, new) or str(old) + chr(8594) + str(new)})")
        return f"Arrival access #{self.name} (ID {self.channel_id}): {'; '.join(changes)}; preserve every other overwrite."


@dataclass(frozen=True)
class GatePlan:
    steps: tuple[GateStep, ...]
    welcome_name: str
    welcome_id: int
    arrival_id: int
    blockers: tuple[str, ...] = ()
    repair: RoleRepair | None = None

    def display(self):
        lines = self.repair.display() if self.repair is not None else []
        lines.extend(step.display() for step in self.steps)
        lines.append("New template channels use gated access at creation; arrivals can only read New Here.")
        lines.extend(f"ARRIVAL GATE BLOCKED: {blocker}" for blocker in self.blockers)
        return lines

    def backup_changes(self):
        return [server_layout.Change("access", step.name, channel_id=step.channel_id, snapshot=step.snapshot)
                for step in self.steps]


def _preserves_view(channel, member, default_id, arrival_id, deny_default, deny_arrival):
    if not channel.permissions_for(member).view_channel:
        return True
    if getattr(member.guild_permissions, "administrator", False) or member.id == member.guild.owner_id:
        return True
    ids = _role_ids(member)
    if not deny_default and not (deny_arrival and arrival_id in ids):
        return True
    # Discord member overwrites take priority over role overwrites. A role-level
    # allow takes priority over the @everyone deny or another role's deny.
    member_overwrite = channel.overwrites_for(member).view_channel
    if member_overwrite is not None:
        return member_overwrite
    return any(target.id in ids and target.id not in {default_id, arrival_id}
               and overwrite.view_channel is True for target, overwrite in channel.overwrites.items())


async def _all_members(guild):
    count = getattr(guild, "member_count", None)
    if getattr(guild, "chunked", False) and count == len(guild.members):
        return list(guild.members)
    try:
        roster = [member async for member in guild.fetch_members(limit=None)]
    except (discord.ClientException, discord.HTTPException, OSError):
        raise GateError("Cannot verify existing members. Enable Server Members Intent or manually prepare private channel access.") from None
    if count is not None and len(roster) < count:
        raise GateError("Existing member roster could not be verified; preview again after Members Intent is ready.")
    return roster


async def plan(guild, template, layout_plan, mode):
    """Preview narrowly scoped gate changes without changing permissions or users."""
    if not enabled(template):
        return None
    spec_list = [(category, spec) for category, specs in template["categories"].items() for spec in specs
                 if spec.get("key") == "welcome" and spec.get("type") == "text"]
    if len(spec_list) != 1:
        raise GateError("Exactly one welcome text channel must be in the setup template.")
    category, spec = spec_list[0]
    welcome_name = spec["name"]
    welcome = (server_layout.scoped_channel(guild, "text", welcome_name, category)
               if mode in server_layout.MANAGED_MODES
               else server_layout.unique_named(guild.text_channels, welcome_name))
    welcome_id = welcome.id if welcome else 0
    roles, channels = await guild.fetch_roles(), await guild.fetch_channels()
    fresh_welcomes = [channel for channel in _content_channels(channels) if channel.name.casefold() == welcome_name.casefold()]
    if len(fresh_welcomes) > 1 or (fresh_welcomes and fresh_welcomes[0].id != welcome_id):
        raise GateError("Welcome channel mapping changed or is ambiguous; preview again.")
    existing_arrival = server_layout.unique_named(roles, NAME)
    arrival_id = existing_arrival.id if existing_arrival else 0
    blockers, steps = [], []
    existing_member = server_layout.unique_named(roles, "Member")
    labels = access_roles(roles)
    if existing_arrival and (existing_arrival.permissions.value or existing_arrival.managed
                             or existing_arrival.mentionable or existing_arrival.is_default()):
        blockers.append("Existing Newcomer role is not a safe permissionless arrival role; fix it manually.")
    if existing_member and (existing_member.permissions.value or existing_member.managed
                            or existing_member.mentionable or existing_member.is_default()):
        blockers.append("Existing Member role is not a safe permissionless member role; fix it manually.")
    staff = server_layout.unique_named(roles, "Staff")
    top = next((role for role in roles if role.id == guild.me.top_role.id), None)
    if existing_member and (top is None or existing_member >= top or (staff and existing_member >= staff)):
        blockers.append("Existing Member role must be below Goon and Staff.")
    if existing_arrival and (top is None or existing_arrival >= top
                             or (existing_member and existing_arrival >= existing_member)
                             or (staff and existing_arrival >= staff)):
        blockers.append("Existing Newcomer must be below Member, Staff and Goon.")
    repair = _plan_repair(guild, roles, existing_member, existing_arrival, labels, staff, top, blockers)
    if existing_arrival and not all(labels):
        blockers.append("Existing Newcomer would be above newly created access roles; create missing Goons/Goonets above it manually.")
    if existing_member is None and any(labels):
        blockers.append("Existing access roles would be above newly created legacy Member; create and position Member manually.")
    if staff is None and existing_member and mode not in server_layout.MANAGED_MODES:
        blockers.append("Existing Member would be above newly created Staff; create Staff and position it manually.")
    for label in labels:
        if label and (label.permissions.value or label.managed or label.mentionable or label.is_default()
                      or top is None or label >= top
                      or (staff and label >= staff and label.id not in repair.moved)
                      or (existing_member and label >= existing_member and label.id not in repair.moved)
                      or (existing_arrival and existing_arrival >= label)):
            blockers.append(f"{label.name} must be safe and below Member and Staff, above Newcomer; reorder manually.")
    managed_changes = [step for step in layout_plan if step.kind in {"access", "archive"} and step.channel_id]
    if managed_changes:
        # A gated rerun must preserve exact existing role/member overwrites. Use
        # the additive setup rather than overwriting existing private-channel access.
        blockers.extend(f"Managed replacement would alter existing access in #{step.name}; use existing mode to preserve it."
                        for step in managed_changes)
    checks = []
    active = server_layout.read_state().get(str(guild.id), {}).get("arrival_gate", {})
    for channel in _content_channels(channels):
        for role in (guild.default_role, existing_member, *labels):
            if role is None:
                continue
            allowed, _ = channel.overwrites_for(role).pair()
            if any(getattr(allowed, flag, False) for flag in BASELINE_RISK):
                blockers.append(f"{role.name} has elevated channel permissions in #{channel.name}; review them manually.")
        is_welcome = channel.id == welcome_id
        default = guild.default_role
        old_default = channel.overwrites_for(default)
        new_default = _new_default(channel, default, is_welcome)
        old_arrival = channel.overwrites_for(existing_arrival) if existing_arrival else discord.PermissionOverwrite()
        new_arrival = arrival_overwrite(is_welcome)
        if is_welcome and not channel.permissions_for(default).view_channel:
            blockers.append(f"Existing #{channel.name} is not public-readable; do not expose private history automatically.")
        if existing_arrival and _pair(old_arrival) not in {(0, 0), _pair(new_arrival)}:
            blockers.append(f"Existing Newcomer overwrite in #{channel.name} is unexpected; inspect it manually.")
        target = _pair(channel.overwrites_for(existing_member)) if existing_member else (0, 0)
        label_changes = []
        for name, label in zip(ACCESS_NAMES, labels):
            old = _pair(channel.overwrites_for(label)) if label else (0, 0)
            if old not in {(0, 0), target}:
                blockers.append(f"{name} has conflicting access in #{channel.name}; review it manually.")
            elif old != target and label is not None and target[1]:
                blockers.append(f"{name} would acquire existing Member denies in #{channel.name}; review existing access manually.")
            elif old != target:
                label_changes.append((name, label.id if label else 0, old, target))
        if _pair(old_default) != _pair(new_default) or _pair(old_arrival) != _pair(new_arrival) or label_changes:
            steps.append(GateStep(channel.id, channel.name, is_welcome, server_layout.snapshot_channel(channel),
                                  _pair(old_default), _pair(new_default), _pair(old_arrival), _pair(new_arrival), tuple(label_changes)))
        if not is_welcome:
            deny_default = channel.permissions_for(default).view_channel
            # Existing Newcomer members might predate this feature; do not demote them.
            deny_arrival = bool(existing_arrival and old_arrival.view_channel is not False)
            if deny_default or deny_arrival:
                checks.append((channel, deny_default, deny_arrival))
    if checks and not blockers:
        try:
            members = await _all_members(guild)
        except GateError as exc:
            blockers.append(str(exc))
        else:
            for channel, deny_default, deny_arrival in checks:
                losses = []
                for member in members:
                    if member.bot or member.id == guild.owner_id:
                        continue
                    ids = _role_ids(member)
                    if (active.get("version") in {1, VERSION} and active.get("role_id") == arrival_id
                            and arrival_id in ids and not ids.intersection({active.get("member_id"), *active.get("access_ids", [])})
                            and not any(role.name.casefold() in {"staff", "royalty"} for role in member.roles)):
                        continue  # Already-enrolled pending arrivals are intentionally gated.
                    if not _preserves_view(channel, member, guild.default_role.id, arrival_id, deny_default, deny_arrival):
                        losses.append(member.id)
                if losses:
                    blockers.append(f"#{channel.name} would hide from {len(losses)} existing person(s). "
                                    "Preserve their access via role/member allow first.")
    # Never widen existing private channels by assigning Member.
    configured = server_layout.read_state().get(str(guild.id), {}).get("channels", {})
    if existing_member:
        for channel in _private_channels(guild, channels, configured):
            if channel.permissions_for(existing_member).view_channel:
                blockers.append(f"Existing Member role can view private #{channel.name}; review that access manually.")
    return GatePlan(tuple(sorted(steps, key=lambda step: step.channel_id)), welcome_name, welcome_id, arrival_id, tuple(blockers), repair)


async def apply(guild, gate_plan, configured_layout, reason, completed, actor_id):
    """Apply exact previewed overwrite pairs, then verify the fresh baseline."""
    if gate_plan.blockers:
        raise GateError("Arrival gate cannot be applied until the preview blockers are resolved.")
    roles, channels = await guild.fetch_roles(), await guild.fetch_channels()
    gate = {"version": VERSION, "role_id": configured_layout["roles"][NAME],
            "member_id": configured_layout["roles"]["Member"], "access_ids": [configured_layout["roles"][name] for name in ACCESS_NAMES],
            "welcome_id": configured_layout["channels"]["welcome"]}
    newcomer, _, _ = _roles(guild, roles, gate)
    by_id = {channel.id: channel for channel in _content_channels(channels)}
    for step in gate_plan.steps:
        channel = by_id.get(step.channel_id)
        if channel is None or server_layout.snapshot_channel(channel) != step.snapshot:
            raise GateError(f"#{step.name} changed after preview; preview again.")
        if step.old_default != step.new_default:
            await channel.set_permissions(guild.default_role, overwrite=_from_pair(step.new_default), reason=reason)
            if not audit_action("arrival_everyone_overwrite", guild.id, actor_id=actor_id,
                                channel_id=channel.id, role_id=guild.default_role.id):
                completed.append(f"#{channel.name}: default-role overwrite applied; local audit write failed (backup retained).")
        if step.old_arrival != step.new_arrival:
            await channel.set_permissions(newcomer, overwrite=_from_pair(step.new_arrival), reason=reason)
            if not audit_action("arrival_newcomer_overwrite", guild.id, actor_id=actor_id,
                                channel_id=channel.id, role_id=newcomer.id):
                completed.append(f"#{channel.name}: newcomer overwrite applied; local audit write failed (backup retained).")
        for name, role_id, _, target in step.label_changes:
            role = server_layout.unique_named(roles, name)
            if role is None or (role_id and role.id != role_id):
                raise GateError("An access role changed after preview; preview again.")
            await channel.set_permissions(role, overwrite=_from_pair(target), reason=reason)
            if not audit_action("arrival_access_overwrite", guild.id, actor_id=actor_id,
                                channel_id=channel.id, role_id=role.id):
                completed.append(f"#{channel.name}: access overwrite applied; local audit write failed.")
        completed.append(step.display())
    # All newly created template channels already include their explicit gate
    # during creation. A new/unpreviewed channel appearing mid-apply must fail verification.
    roles, channels = await guild.fetch_roles(), await guild.fetch_channels()
    validate(guild, roles, channels, gate, configured_layout["channels"], require_system_channel=False)
    return gate


async def assign_newcomer(member):
    """New joins get only Newcomer (never Member), with handoff-race recovery."""
    guild = member.guild
    if member.bot or member.id == guild.owner_id:
        return
    try:
        newcomer, ordinary, top = await current_gate(guild)
        fresh = await guild.fetch_member(member.id)
        ids = _role_ids(fresh)
        access_ids = {ordinary.id, *(role.id for role in access_roles(await guild.fetch_roles()))}
        if ids.intersection(access_ids) or any(role.name.casefold() in {"staff", "royalty"} for role in fresh.roles):
            return
        if fresh.top_role >= top or newcomer.id in ids:
            return
        await fresh.add_roles(newcomer, reason="Arrival role until member chooses their own squad label")
        # If the picker promoted this user concurrently, do not leave the arrival role behind.
        latest = await guild.fetch_member(member.id)
        if access_ids.intersection(_role_ids(latest)) and newcomer.id in _role_ids(latest):
            await latest.remove_roles(newcomer, reason="Already completed newcomer onboarding")
        elif newcomer.id in _role_ids(latest):
            state = server_layout.read_state().get(str(guild.id), {})
            welcome_id = state.get("arrival_gate", {}).get("welcome_id")
            channels = await guild.fetch_channels()
            if any(channel.id != welcome_id and channel.permissions_for(latest).view_channel
                   for channel in _content_channels(channels)):
                logger.warning("Arrival %s in guild %s has another role or overwrite allowing access; staff review required.",
                               latest.id, guild.id)
    except (GateError, OSError, ValueError, discord.HTTPException):
        # Never grant Member as a fallback. The @everyone baseline still protects
        # a configured server during a transient role assignment failure.
        logger.warning("Could not verify or assign newcomer role in guild %s; no Member fallback.", guild.id)
