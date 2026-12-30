# Goon administrator commands

Run Goon's commands from the private Bot Logs channel as a server administrator.
Use `~help` for status/diagnostics and `~help-admin` for the live administrative
command list. Discord's own role hierarchy and bot permissions also apply.

## Squad runtime health

Use `~health` or `~allhealth` in private Bot Logs. The supervisor reports
whether each persona's process is running, reconnecting, waiting for a
bounded restart, or stopped. Fresh local observations include Discord
readiness, latency, loaded cog count, aggregate error count, resident
memory where available, CPU time and uptime. Missing or stale observations
are explicitly marked unavailable, not healthy. On Windows, a virtual-environment launcher can have a separate Python child; health accepts only its exact direct child with the matching per-launch identifier, while maintaining freshness checks. The report is read-only;
it does not reveal tokens, raw log records, member IDs or message text.
An OS-backed lock prevents duplicate launches of the same persona from
one installation, and the supervisor does not restart an already-running
independent process. Stop the visible supervisor before updating.

The characters' `!health`, `*health` and `?health` commands report elapsed
uptime using a monotonic clock, the current gateway ping (or unavailable),
loaded cogs, and whether AI is disabled, not configured or configured but
not verified. They never send a paid provider request to check status.

## Moderation records

- `~warn @member <reason>` records a warning, including moderator, UTC time
  and the reason. It does not send a DM or apply a timeout.
- `~warnings @member [limit]` shows active warning reasons from this server
  only. The default is 10; choose 1–20.
- `~serverwarnings [page]` shows server-wide active warning counts, ordered
  by count then member ID, 15 distinct member IDs per page. It is read-only,
  omits reasons and mentions, includes records for departed members, and
  uses the same verified private Bot Logs administrator gate. No other
  server's records appear. Use `~warnings @member [limit]` for a current
  member's warning details.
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

## Post-test clean slate (server owner only)

**Irreversible message deletion.** This is never part of automatic setup and
must be invoked by the actual server owner in private Bot Logs, not merely
another administrator.

- `~cleanupserver preview` lists every eligible standard text channel and the
  exact count of selected messages, including older messages. It deletes nothing.
- `~cleanupserver preview campaign` additionally previews a reset of this
  server's campaign saves, including character sheets, campaign XP, credits,
  gear and pending campaign trades. The old save JSON replaces the previous full recovery snapshot privately
  inside the campaign database. Shared collectible trophies, general server XP,
  tags, gift inventories, Discord roles, channels and members remain unchanged.
- `~cleanupserver preview hard-reset` is the explicit clean-test-server option.
  It includes eligible history in Gooning, Non-Gooning, Bot Playground, Neon
  Goon City, Neon Hall of Heroes and verified private Bot Logs (and other
  eligible standard text channels). New Here, its entire history, the system/
  welcome/chooser channels, pinned posts, campaign welcome and signup
  bindings are protected. Reset of active campaign saves is attempted only
  after a complete successful selected batch. A durable Hall reset marker
  prevents the prior campaign's pending chronicle and archived ranking from
  appearing again. The rolling private campaign archive stays recoverable.
  Roles, members, permissions, artwork, shared collectibles, ordinary XP/tags,
  relationship progress, gift inventories, moderation records and local audit
  logs are not wiped. Undelivered earned collectibles block the hard reset
  until delivered. The command's own exact preview/apply posts and progress
  message are removable after processing; the final summary remains. Unrelated
  new posts are never selected; the summary reports newer Bot Logs messages
  left and elapsed time/observed deletion throughput.
- Review the preview carefully, then use the exact
  `~cleanupserver apply <code>` command within five minutes if desired.
  Codes are single-use and bound to the owner, server and Bot Logs channel.
  Restarting Goon discards outstanding previews.

Bot Logs and Neon Hall of Heroes are protected outside the explicit hard-reset
mode. In every mode the current onboarding chooser, campaign welcome binding,
stored reaction-role signup messages, pinned posts, thread starters,
announcements/news channels and system messages are protected. New Here welcome
history is eligible in ordinary cleanup only when the persisted chooser binding
can be verified; hard-reset never scans New Here.
Only regular text channels where Goon can view, read history and manage messages
are eligible. New posts after the preview, edits, newly pinned messages, and
permission changes are skipped; Discord has no atomic check-and-delete API, so
avoid editing or pinning during the confirmed cleanup itself.

Each ordinary cleanup pass selects up to 250 messages per channel and 1,500 across the server,
including at most 50 older messages per channel and 200 older messages overall.
The ordinary scan checks up to 500 history entries per channel and 5,000 across the server.
Hard reset scans all eligible history before its fixed cutoff (up to a safety
ceiling of 100,000 inspected entries), previews exact counts, and processes
the entire approved selection in batches under one confirmation.
Older posts are explicitly counted, individually re-fetched and deleted. Recent
messages are checked using fresh history pages of up to 100, with individual
lookups when approved IDs are missing from a page. Only approved, still-eligible
IDs are submitted to Discord's bulk deletion endpoint. One live progress message
in Bot Logs shows the deleted, skipped, failed and remaining counts; a final
report confirms the outcome. Goon suppresses duplicate message-delete log
events for the exact IDs submitted by cleanup and ignores edits within Bot
Logs itself, so the progress bar does not produce a second flood of messages.
Logging requires the same verified private Bot Logs audience as admin
commands; if access becomes unsafe, no administrative output is sent there.
The local numeric cleanup audit remains independent of Discord delivery.
Repeat ordinary cleanup with a new preview if history remains. If missing
permissions, a history-read error, or the safety ceiling prevents a full
hard-reset scan, no confirmation code is issued and nothing is deleted. An incomplete, failed
or stale cleanup leaves campaign saves untouched; a new preview is required
before further action. Pause campaign play and posting until the final hard
reset report; messages after the preview are preserved, and Discord cannot
atomically verify and delete or cancel a send already in flight.
Campaign archive/reset also checks the exact save digest and aborts if progress
changed after preview. A partial text cleanup cannot be undone, and no failed
deletion is blindly retried. Audit logs contain numeric counts, not message text.


### Completed campaign-only cleanup

In private Bot Logs use `~cleanupserver preview campaign-only` to preview clearing only eligible chat in the configured Neon Goon City channel and archiving the exact completed save. The actual owner must separately apply the returned one-use code. No other channel, save, role, member, or shared collectible is cleared. Neon Hall of Heroes is protected in this mode; only the separate explicit hard-reset mode includes it. Pending campaign collectibles must be delivered before campaign-only reset.
