# Scheduled character gifts

- Grimm and Bloom give at most one scheduled gift per server in each rolling
  24-hour period, starting when an eligible member and announcement channel
  are available.
- Curse's random gift and daily cosmetic curse are separate once-daily
  occurrences at noon UTC. If the bot is offline at noon, it can deliver the
  current day's occurrence after returning online (no backlog from earlier days).
  The daily curse is banter only, not a nickname or role change, and expires at
  the next noon UTC.
- The first run of a server's new schedule creates its initial claim. Claims
  are stored in private local `config/gift_schedule.sqlite3` so a restart
  cannot reissue the same occurrence. If a delivery's result is uncertain
  (for example a crash after claiming), the bot waits until the next scheduled
  occurrence instead of risking a duplicate.
- The server's configured Gooning channel (or legacy General) is the only
  scheduled gift channel. All human members, including the owner, Staff,
  Royalty, and higher-role members, can receive a cosmetic gift. Real gift
  role changes remain restricted to safe, non-privileged targets below the
  bot; a permission to mention everyone inherited from the default role
  does not make an ordinary member staff. Daily cosmetic curses may target
  any human except members protected by Grimm's Shield or Bloom's Blessing.
- In Discord, administrators may run `!giftpreview`, `*giftpreview`, or
  `?giftpreview` to preview each character's current cadence, destination,
  eligible count, and a random example gift. The preview sends no real gift,
  modifies no roles or nicknames, and never claims a scheduled occurrence.

## Bloom's local EPIC catalog

Bloom lists all 40 released tracks in nine sagas, in the order of the
[creator's official concept album playlist](https://open.spotify.com/playlist/3sdEH7HfFE3d4xry5RnnLr).
- `*drama list` shows the full catalog and the number with local text.
- `*drama available` lists only usable local text sing-alongs.
- `*drama missing` lists unavailable official titles with expected filenames.
- `*drama <song title>` selects a song, accepting straight or curly apostrophes
  and underscore-separated filenames. Calling `*drama` without a title picks
  only from available local files.

The menu is text-only, not audio playback. Supply authorized local text in
`localtracks/epic_lyrics`; new files are recognized without restarting the
bot, and remain local. No external lyrics or audio are fetched.

## Collectible gifts

New scheduled gifts from Grimm, Bloom and Curse are saved to each recipient's
server-specific collection. A collectible receives common (70%), rare (25%)
or legendary (5%) rarity independently of favorable/mischievous flavor. The
award and daily claim are in the same SQLite transaction; a restart cannot
duplicate the item. If a Discord announcement fails, the item remains saved.
No prior gift is retroactively fabricated, and preview commands never award items.

Use `!collection`, `*collection` or `?collection` to view your own collection in Bot Playground or Gooning.
Optional arguments: `*collection curse 2` filters to Curse and shows page 2.
Collections are cosmetic and have no real-money value, permission changes,
or AI/API requirement. The campaign inventory and Grimm's stash joke remain separate.

Members can share individual item codes from their collections to make voluntary
one-for-one trades: `!gifttrade @member <your-code> <their-code>`. The invited
member accepts with `!giftaccept <offer-code>` or declines with
`!giftdecline <offer-code>`. The offer maker can cancel or wait for its 24-hour
expiry. Both ownership checks and the exchange occur in one transaction; there
is no server currency, auto-transfer, or wagering.

Neon Goon City milestone trophies appear under the `cyber` collection filter.

## Owner-authored gifts

Only the Discord server owner can award a new custom gift, even if other users
hold administrator permissions. From private Bot Logs, run
`~giftgrant @member rare Silver Moon Token` (choose common, rare or legendary).
The item is awarded directly to that member's inventory under the `owner`
collection filter. Each command grants one item at most; no roles or schedules
change, and Goon acknowledges the award only in Bot Logs. The audit stores numeric
actor/recipient/message identifiers, not the gift name. The owner can also grant
an item to themselves intentionally. These items are cosmetic, not campaign gear.

The Discord server owner can use `~ownercollection @member [source] [page]`
in Bot Logs. The read-only result is sent privately to the owner, never the
channel; it lists collectible names, rarities and quantities from this server
only. Other administrators cannot use it. Trade codes remain private to their
holders until voluntarily shared.
