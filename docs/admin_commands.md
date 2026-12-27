# Goon administrator commands

Run Goon's commands from the private Bot Logs channel as a server administrator.
Use `~help` for status/diagnostics and `~help-admin` for the live administrative
command list. Discord's own role hierarchy and bot permissions also apply.

## Moderation records

- `~warn @member <reason>` records a warning, including moderator, UTC time
  and the reason. It does not send a DM or apply a timeout.
- `~warnings @member [limit]` shows active warning reasons from this server
  only. The default is 10; choose 1–20.
- `~clearwarnings @member <reason>` clears active warnings and retains the
  historical records locally. The alias is `~clearwarns`.
- `~mute @member <seconds> [reason]` accepts 1 second–28 days.
- `~audit [lines]` shows recent action records from this server. Successful
  role creation, deletion, grants, removal, reaction-role signup and reaction
  changes, moderation and warning actions record actor/target IDs as applicable.
  Audit records omit moderation reasons, role/member names, and message contents.

Warning reasons are required and limited to 500 characters. Persistent warning
data is private, local to the installation, and survives restarts; it is never
published with the GitHub project. Warnings created before persistent storage
was introduced were only held in RAM.

## Cog management

Only the bot owner may load, reload, unload, or list cogs. The full names shown
by `~listcogs` work directly, as do bare names. For example,
`~reload cogs.moderation_cog` and `~reload moderation_cog` are equivalent.
Goon remains limited to its explicitly allowed administrator cogs.

## Grimm's roast command

`!roast [member]` is available to the configured Roasters role, authorized
users in the command configuration, the current server owner, and current server
administrators. Its per-user 10-second cooldown still applies. The regular
`!help` menu shows the role requirement. No role is created or granted
automatically.

- `~clear <1-100> <#channel>` clears messages only from the explicit target
  channel. Run it from Bot Logs; Bot Logs itself is protected. Both the admin
  and Goon must have target-channel permissions.
