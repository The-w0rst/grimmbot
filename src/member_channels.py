"""Conservative member-channel access predicates for public bot features."""


def _configured(guild):
    from src.server_layout import read_state
    try:
        state = read_state().get(str(getattr(guild, "id", "")), {})
        return state if isinstance(state, dict) else {"arrival_gate": {"unverified": True}}
    except (OSError, ValueError, AttributeError):
        return {"arrival_gate": {"unverified": True}}


def arrival_configured(guild):
    return (any(role.name.casefold() == "newcomer" for role in getattr(guild, "roles", ()))
            or bool(_configured(guild).get("arrival_gate")))


def ordinary_roles(guild):
    members = [role for role in guild.roles if role.name.casefold() == "member"]
    # The arrival gate must not treat @everyone/Newcomer as established Member.
    # Do not guess between ambiguous Member roles.
    if arrival_configured(guild):
        if len(members) != 1 or getattr(members[0], "managed", False):
            return []
        perms = getattr(members[0], "permissions", None)
        if perms is None or perms.value != 0:
            return []
        return members
    return [guild.default_role] + (members if len(members) == 1 else [])


def pending_arrival(guild, member):
    if not arrival_configured(guild):
        return False
    names = {role.name.casefold() for role in getattr(member, "roles", ())}
    if (getattr(member, "id", None) == getattr(guild, "owner_id", -1)
            or getattr(getattr(member, "guild_permissions", None), "administrator", False)
            or names.intersection({"member", "staff", "royalty"})):
        return False
    return True


def member_readable(guild, channel):
    if channel is None:
        return False
    if arrival_configured(guild):
        configured = _configured(guild).get("channels", {})
        if (channel.id in {configured.get(key) for key in ("welcome", "bot-logs", "royalty-chat")}
                or channel.name.casefold() in {"new-here", "bot-logs", "royalty-chat", "the-baby-yap"}
                or getattr(getattr(channel, "category", None), "name", "").casefold() in {"royalty", "bot management"}):
            return False
    return any(channel.permissions_for(role).view_channel for role in ordinary_roles(guild))


def same_read_audience(source, destination):
    """Require matching view/history overwrites; refuse broader or ambiguous channels."""
    def access(channel):
        return {
            # Role and member IDs are globally unique Discord snowflakes.
            target.id: (overwrite.view_channel, overwrite.read_message_history)
            for target, overwrite in channel.overwrites.items()
            if overwrite.view_channel is not None or overwrite.read_message_history is not None
        }

    return access(source) == access(destination)
