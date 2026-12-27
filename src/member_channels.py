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
        state = _configured(guild)
        gate = state.get("arrival_gate", {})
        expected = {"member": gate.get("member_id")}
        if gate.get("version") == 2 and isinstance(gate.get("access_ids"), list) and len(gate["access_ids"]) == 2:
            expected.update(zip(("goons", "goonets"), gate["access_ids"]))
        roles = []
        for name, id_ in expected.items():
            matches = [role for role in guild.roles if role.name.casefold() == name]
            if len(matches) != 1 or matches[0].id != id_ or getattr(matches[0], "managed", False):
                return []
            perms = getattr(matches[0], "permissions", None)
            if perms is None or perms.value != 0:
                return []
            roles.append(matches[0])
        return roles
    return [guild.default_role] + (members if len(members) == 1 else [])


def pending_arrival(guild, member):
    if not arrival_configured(guild):
        return False
    names = {role.name.casefold() for role in getattr(member, "roles", ())}
    if (getattr(member, "id", None) == getattr(guild, "owner_id", -1)
            or getattr(getattr(member, "guild_permissions", None), "administrator", False)
            or names.intersection({"staff", "royalty"})
            or {getattr(role, "id", None) for role in ordinary_roles(guild)}.intersection(
                getattr(role, "id", None) for role in getattr(member, "roles", ()))):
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
    return ordinary_view(guild, channel)


def ordinary_view(guild, channel):
    roles = ordinary_roles(guild)
    if not roles:
        return False
    if _configured(guild).get("arrival_gate", {}).get("version") == 2:
        # External role/channel edits may diverge from the last verified gate.
        # Do not treat a newly private subset as public or reaction-signup safe.
        return all(channel.permissions_for(role).view_channel for role in roles)
    return any(channel.permissions_for(role).view_channel for role in roles)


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
