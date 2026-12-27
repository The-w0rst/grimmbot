# Durable member features

## Private reminders

- `*remindme <seconds> <text>` accepts a delay of 1 second to 30 days,
  up to 1,500 characters, with at most ten pending reminders per user.
- Bloom sends the reminder as a DM to the member who requested it.
  Enable direct messages from the server. The bot never reposts the reminder
  text publicly if DMs fail. In a public command, the user's own original
  message remains visible.
- `*reminders` sends your own reminder IDs and scheduled times for this
  server privately; `*cancelreminder <ID>` cancels one of your own
  pending or failed reminders in this server.
- Due reminders are recovered after a restart. Failed delivery is retried
  up to five total attempts; after failure the saved reminder text is
  removed. Delivery uses a stable Discord nonce to reduce duplicate DMs
  after an interrupted send, although an extended outage during the
  final delivery acknowledgment can still leave ambiguity.

## Starboard

Bloom reposts text from the configured non-gooning channel at three stars.
It refuses Gooning, other channels, bot/empty messages, NSFW channels, and
sources/destinations without ordinary member access and matching channel
view/read-history overrides. Only source/message and posted message IDs are
stored locally, not the original text. An atomic reservation prevents
duplicate posts during parallel reactions and across restarts. In the
rare case of an ambiguous interruption before or during posting, Bloom
keeps the reservation rather than risk posting twice. Posts created before
this update did not record source IDs and cannot be safely reconstructed.

## Chat XP

Rank and leaderboards remain per-server. Only ordinary member-readable
chat earns XP; blank messages, bots, commands (all squad prefixes), exact
custom-command triggers, private channels, welcome, Starboard and campaign
chat do not earn points. The default is at most one XP per member per
server in 30 seconds, enforced even across restart or concurrent events.
The optional `XP_COOLDOWN_SECONDS` local environment setting is bounded
between 5 and 3,600 seconds.

## Custom commands

Admins can use `?addcmd <name> <response>` and `?delcmd <name>`.
Members can trigger a custom response by typing the exact name alone or
`?name` alone; no argument/substring matching. `?listcmds` lists the
available names. A new custom name cannot shadow a built-in command or
alias. Existing colliding legacy names remain usable as bare text only.
All three bots suppress their automatic replies to a known bare custom
trigger so Curse can deliver the response. Existing channel protections
still apply.

## Data

Keep `config/durable_events.sqlite3` (including SQLite sidecars),
`config/guild_data.sqlite3`, and `config/custom_commands.local.json`
private and back up with the bots stopped. The reminder database contains
personal reminder text and Discord IDs until delivery. These files belong
in local storage, never GitHub.
