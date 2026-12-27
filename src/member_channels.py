"""Conservative member-channel access predicates for public bot features."""


def ordinary_roles(guild):
    members = [role for role in guild.roles if role.name.casefold() == "member"]
    # Do not guess between ambiguous Member roles.
    return [guild.default_role] + (members if len(members) == 1 else [])


def member_readable(guild, channel):
    if channel is None:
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
