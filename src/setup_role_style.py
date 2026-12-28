"""Previewed role colours and explicit owner-only Grimm Staff assignment."""
from dataclasses import dataclass
import os

import discord

from src import server_layout
from src.activity_logger import audit_action

GOLD = 0xF1C40F
GOLD_NAMES = ("Staff", "Royalty", "Server booster")
BOT_COLOURS = {"Bloom": 0xE67E22, "Curse": 0xFFFFFF, "Goon": 0x0ABAB5, "Grimm": 0x151515}


def _colour(role):
    return getattr(getattr(role, "colour", None), "value", None)


def _id(name):
    value = os.getenv(f"{name.upper()}_APPLICATION_ID", "")
    return int(value) if value.isdigit() and int(value) > 0 else None


def _role_ids(member):
    raw = getattr(member, "_roles", None)
    return set(raw) if raw is not None else {role.id for role in member.roles}


def _safe_bot_role(role, member):
    return (member.bot and role.id in _role_ids(member) and role.managed
            and getattr(getattr(role, "tags", None), "bot_id", None) == member.id)


async def _editable(guild, author, role, roles):
    try:
        actor = await guild.fetch_member(guild.me.id)
        role_ids = _role_ids(actor)
        by_id = {item.id: item for item in roles}
        if (not actor.bot or actor.id != guild.me.id or actor.guild.id != guild.id
                or not role_ids or not role_ids.issubset(by_id)):
            return False
        effective = discord.Permissions(by_id[guild.id].permissions.value)
        for role_id in role_ids:
            effective.value |= by_id[role_id].permissions.value
        top = max((by_id[role_id] for role_id in role_ids), key=lambda item: (item.position, -item.id))
        if not (effective.manage_roles or effective.administrator) or role >= top:
            return False
        if author.id == guild.owner_id:
            return True
        owner = await guild.fetch_member(author.id)
        if owner.id != author.id or owner.guild.id != guild.id or not _role_ids(owner).issubset(by_id):
            return False
        owner_roles = [by_id[role_id] for role_id in _role_ids(owner)]
        owner_permissions = discord.Permissions(by_id[guild.id].permissions.value)
        for item in owner_roles:
            owner_permissions.value |= item.permissions.value
        owner_top = max(owner_roles, key=lambda item: (item.position, -item.id), default=by_id[guild.id])
        return owner_permissions.administrator and role < owner_top
    except (discord.HTTPException, KeyError):
        return False


@dataclass(frozen=True)
class ColourStep:
    role_id: int
    label: str
    old: int
    new: int
    bot_id: int | None = None

    def display(self):
        return f"Role colour: {self.label} (ID {self.role_id}) #{self.old:06X} → #{self.new:06X}"


@dataclass(frozen=True)
class ColourPlan:
    changes: tuple = ()
    notices: tuple = ()

    def display(self):
        return [item.display() for item in self.changes] + list(self.notices)


async def plan(guild, author):
    roles = await guild.fetch_roles()
    changes, notices = [], []

    async def consider(role, label, desired, bot_id=None):
        old = _colour(role)
        if old is None or old == desired:
            return
        if old != 0:
            notices.append(f"{label} already has custom colour #{old:06X}; preserve it.")
        elif await _editable(guild, author, role, roles):
            changes.append(ColourStep(role.id, label, old, desired, bot_id))
        else:
            notices.append(f"{label}: owner can set #{desired:06X} in Server Settings > Roles; bot cannot safely edit it.")

    for name in GOLD_NAMES:
        candidates = [role for role in roles if role.name.casefold() == name.casefold()
                      and not role.managed and not role.is_default()]
        if len(candidates) == 1:
            await consider(candidates[0], name, GOLD)
        elif len(candidates) > 1:
            notices.append(f"{name}: multiple ordinary roles found; preserve them for owner review.")
    for name, desired in BOT_COLOURS.items():
        bot_id = _id(name)
        if bot_id is None:
            continue
        matching = [role for role in roles if getattr(getattr(role, "tags", None), "bot_id", None) == bot_id]
        try:
            member = await guild.fetch_member(bot_id)
        except discord.HTTPException:
            member = None
        if len(matching) != 1 or member is None or member.guild.id != guild.id or not _safe_bot_role(matching[0], member):
            notices.append(f"{name}: verified bot-managed role unavailable; owner can set #{desired:06X} manually, no new role created.")
            continue
        await consider(matching[0], name, desired, bot_id)
    return ColourPlan(tuple(changes), tuple(notices))


async def apply(guild, author, preview, completed):
    if not preview.changes:
        return
    current = await plan(guild, author)
    if current != preview:
        raise ValueError("Role colours or bot identity changed after preview; preview again.")
    for step in preview.changes:
        fresh = await guild.fetch_roles()
        role = next((item for item in fresh if item.id == step.role_id), None)
        if role is None or _colour(role) != step.old or not await _editable(guild, author, role, fresh):
            completed.append(f"{step.label}: colour changed or became uneditable; owner review required.")
            continue
        if step.bot_id is not None:
            try:
                member = await guild.fetch_member(step.bot_id)
            except discord.HTTPException:
                member = None
            if member is None or member.guild.id != guild.id or not _safe_bot_role(role, member):
                completed.append(f"{step.label}: bot role no longer verifiable; owner review required.")
                continue
        elif role.managed or role.is_default() or role.name.casefold() != step.label.casefold():
            completed.append(f"{step.label}: role no longer verifiable; owner review required.")
            continue
        try:
            await role.edit(colour=discord.Colour(step.new), reason=f"Role colour setup approved by {author.id}")
            final = next((item for item in await guild.fetch_roles() if item.id == role.id), None)
            if final is None or _colour(final) != step.new:
                completed.append(f"{step.label}: colour could not be verified; owner review required.")
                continue
        except discord.HTTPException:
            completed.append(f"{step.label}: Discord refused or could not verify colour; owner can set #{step.new:06X} manually.")
            continue
        completed.append(f"{step.label}: colour verified #{step.new:06X}.")
        if not audit_action("setup_role_colour", guild.id, actor_id=author.id, role_id=role.id):
            completed.append("Colour applied; local audit write failed.")


@dataclass(frozen=True)
class StaffPlan:
    staff_id: int
    grimm_id: int
    staff_permissions: int
    grimm_roles: tuple
    goon_roles: tuple
    role_positions: tuple
    channel_overwrites: tuple

    @property
    def already(self):
        return self.staff_id in self.grimm_roles


async def plan_staff(guild, author):
    if author.id != guild.owner_id:
        raise ValueError("Only the server owner can opt Grimm into Staff.")
    grimm_id = _id("Grimm")
    if not grimm_id or grimm_id == guild.me.id:
        raise ValueError("Grimm's distinct configured application ID is unavailable.")
    roles = await guild.fetch_roles()
    staff = server_layout.unique_named(roles, "Staff")
    configured = server_layout.read_state().get(str(guild.id), {}).get("roles", {}).get("Staff")
    if staff is None or configured != staff.id or staff.managed or staff.is_default():
        raise ValueError("Run server setup first; Staff must be the exact configured ordinary role.")
    allowed = discord.Permissions.none()
    allowed.update(**dict.fromkeys(server_layout.STAFF_PERMS, True))
    if staff.permissions.value & ~allowed.value:
        raise ValueError("Staff has additional guild privileges beyond the setup moderation preset; review manually.")
    grimm, goon = await guild.fetch_member(grimm_id), await guild.fetch_member(guild.me.id)
    if (not grimm.bot or not goon.bot or grimm.id != grimm_id or goon.id != guild.me.id
            or any(member.guild.id != guild.id for member in (grimm, goon))
            or sum(_safe_bot_role(role, grimm) for role in roles) != 1):
        raise ValueError("Grimm's bot identity could not be verified.")
    ids = _role_ids(goon)
    grimm_roles = _role_ids(grimm)
    by_id = {role.id: role for role in roles}
    if not ids or not grimm_roles or not ids.issubset(by_id) or not grimm_roles.issubset(by_id):
        raise ValueError("Current bot role memberships could not be verified.")
    effective = discord.Permissions(by_id[guild.id].permissions.value)
    for role_id in ids:
        effective.value |= by_id[role_id].permissions.value
    top = max((by_id[role_id] for role_id in ids), key=lambda item: (item.position, -item.id))
    target_top = max((by_id[role_id] for role_id in grimm_roles), key=lambda item: (item.position, -item.id))
    if not (effective.manage_roles or effective.administrator) or staff >= top or target_top >= top:
        raise ValueError("Goon needs Manage Roles and must be above both Grimm and Staff.")
    channels = await guild.fetch_channels()
    # Allowed Staff channel overrides are the ordinary setup access + preset
    # moderation permissions, never role/guild administration.
    channel_allowed = discord.Permissions(allowed.value)
    channel_allowed.update(view_channel=True, send_messages=True, read_message_history=True, connect=True, speak=True)
    snapshots = []
    for channel in channels:
        allow, deny = channel.overwrites_for(staff).pair()
        if allow.value & ~channel_allowed.value:
            raise ValueError(f"Staff has additional channel privileges in #{channel.name}; review manually.")
        snapshots.append((channel.id, allow.value, deny.value))
    return StaffPlan(staff.id, grimm.id, staff.permissions.value, tuple(sorted(grimm_roles)), tuple(sorted(ids)),
                     tuple(sorted((role.id, role.position, role.permissions.value) for role in roles)), tuple(sorted(snapshots)))


async def grant_staff(guild, author, preview):
    current = await plan_staff(guild, author)
    if current != preview:
        raise ValueError("Staff permissions, membership or hierarchy changed; preview again.")
    if current.already:
        return "Grimm already has Staff; nothing changed."
    role = next(role for role in await guild.fetch_roles() if role.id == current.staff_id)
    member = await guild.fetch_member(current.grimm_id)
    # Last fresh snapshot before assigning exactly one role.
    if await plan_staff(guild, author) != current:
        raise ValueError("Staff configuration changed; preview again.")
    await member.add_roles(role, reason=f"Owner explicitly opted Grimm into Staff ({author.id})")
    final = await guild.fetch_member(current.grimm_id)
    if current.staff_id not in _role_ids(final):
        raise ValueError("Grimm Staff assignment was not verified; check Discord and preview again.")
    audit = audit_action("setup_grimm_staff", guild.id, actor_id=author.id, target_id=member.id, role_id=role.id)
    return "Grimm now has the verified Staff role." + ("" if audit else " Local audit write failed.")
