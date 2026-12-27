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
