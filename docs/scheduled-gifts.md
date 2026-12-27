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
  scheduled gift channel. Bots, the server owner, Staff, Royalty, privileged
  members, and members above the bot in Discord's role hierarchy are excluded.
  Daily curse selection also respects Grimm's Shield and Bloom's Blessing.
- In Discord, administrators may run `!giftpreview`, `*giftpreview`, or
  `?giftpreview` to preview each character's current cadence, destination,
  eligible count, and a random example gift. The preview sends no real gift,
  modifies no roles or nicknames, and never claims a scheduled occurrence.

## Bloom's local EPIC catalog

Use `*drama list` to see which songs have usable authorized local lyric text
and which are not installed. Calling `*drama` without a song picks only from
available local files. You can supply authorized text in
`localtracks/epic_lyrics`; no external lyrics or audio are fetched.
