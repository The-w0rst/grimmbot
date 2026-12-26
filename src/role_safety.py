"""Enforce the requesting staff member's hierarchy, not just the bot's."""
SENSITIVE_ROLE_FLAGS = (
    "administrator", "manage_guild", "manage_roles", "manage_channels",
    "moderate_members", "ban_members", "kick_members", "manage_messages",
    "manage_webhooks", "view_audit_log", "mention_everyone", "manage_threads",
    "manage_events", "manage_guild_expressions",
)


def privileged(role):
    return (getattr(role, "name", "").casefold() in {"staff", "royalty"}
            or any(getattr(role.permissions, perm, False) for perm in SENSITIVE_ROLE_FLAGS))


def role_allowed(guild, actor, role):
    if role.is_default() or role.managed:
        return False
    if role >= guild.me.top_role:
        return False
    if actor.id != guild.owner_id and role >= actor.top_role:
        return False
    # Assigning or deleting administrator roles is reserved to the server owner.
    if getattr(role.permissions, "administrator", False) and actor.id != guild.owner_id:
        return False
    return True


def target_allowed(guild, actor, member):
    if member.id in {guild.owner_id, guild.me.id, actor.id}:
        return False
    if member.top_role >= guild.me.top_role:
        return False
    return actor.id == guild.owner_id or member.top_role < actor.top_role


def safe_fun_role(guild, role):
    """Playful role assignments never grant elevated permissions."""
    return bool(
        role and guild.me.guild_permissions.manage_roles
        and role_allowed(guild, guild.me, role) and not privileged(role)
    )
