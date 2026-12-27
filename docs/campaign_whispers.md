# Private story whispers

In Neon Goon City, use `?cyberwhispers on` to opt in for your current
campaign. `?cyberwhispers status` shows your preference; `?cyberwhispers off`
stops future private hints. Other players cannot enable whispers for you.
Only active, unpaused living characters can receive them, and only outside
combat.

After a successful `?cyberexplore` or `?cyberchoose <route>`, an opted-in
player may receive a private fictional clue from Curse's bot account.
The message explicitly identifies whether Curse, Bloom, or Grimm is the
speaking character. Use `?cyberwhispers request` to try a hint yourself
after exploring or selecting a route. It is the same pool, not an extra
hint. There is at most one delivery attempt per player per chapter,
including after process restart and preference toggles. Enable Discord
DMs from server members if you want messages. An unavailable or ambiguous
delivery consumes that chapter's attempt rather than risking duplicate
messages; it is never reposted publicly.

The clues are authored narrative details tied to the committed chapter
and chosen story branch. No AI key is required. They do not change the
rules, award XP, grant inventory, activate favors, alter HP, or reveal
other players' data. Share a clue with your party only if desired.

## Local data and cleanup

`config/campaign_whispers.sqlite3` keeps only guild/channel/campaign/member
IDs, the opt-in flag and highest attempted chapter. It does not store
private message content, player prompts, or external credentials. It is
ignored by Git and should stay local. Include the private database in
local deployment backups if preserving preferences across a reinstall.
A new campaign ID never reuses previous consent or attempts. Departing
members' records and removed servers' records are deleted when Discord
delivers those events. An administrator doing a deliberate local privacy
cleanup can remove the private database while bots are stopped, which
also clears all consent. It is separate from the campaign-save database.
