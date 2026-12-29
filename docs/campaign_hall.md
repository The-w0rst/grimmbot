# Neon Hall of Heroes

Managed server setup provides **Side Quests → #neon-hall-of-heroes** as
a member-readable, read-only chronicle. Curse mirrors committed public
gameplay milestones (joins, routes, scenes, skill checks, fights, healing,
rests, favors and party changes) and authored public story narration from
Neon Goon City. No extra game command or API key is required.

The Hall records the public mechanic's outcome, not the player's raw
skill-check intention, background, private cheat adjustment, inventory
lookup, dialogue prompt or story whisper. AI-generated text can repeat
private prompt or journal material, so it is not independently copied
into the Hall; authored offline narration and offline fallback narration
are included. Cheat labels (including legacy test labels) and private owner actions are excluded. No
mentions ping members.

The completed-campaign leaderboard includes actual saved character class,
level, XP, credits and distinct chapters contributed (not invented kills),
and clearly states difficulty, length, victories and retreats. All saved
characters are listed, including departed or paused characters. Ranking
uses XP, chapter count, level and credits. A finale is posted once per
campaign; multiple pages are used for long lists.

Delivery requires matching source/Hall read audiences, regular member
read access, a read-only Hall for ordinary roles, and Curse's send/history
access. If unavailable or unsafe, no output is copied; gameplay continues.
A local outbox holds sanitized pending public text, retries on subsequent
gameplay interactions and deduplicates through a stable nonce, record
marker and persisted delivery state. Confirmed bodies are erased locally;
a missing acknowledgement is recovered by checking Curse's Hall messages.
An inconclusive recovery search is not resent. The latest completed campaign’s compact ranking can recover a missed finale after channel access is repaired. Delivered public messages remain in Discord; local delivery receipts and queued text are bounded. If a Hall outage fills the queue, new chronicle entries are skipped, with space reserved for the finale. Keep
`config/campaign_hall.sqlite3` private and include it in local state backups.
This file is ignored by Git. Removing a server clears that server's records
when the bot observes the guild-removal event.

## Explicit hard reset

Ordinary cleanup, campaign-only cleanup, and normal campaign completion
preserve the Hall. The server owner's `~cleanupserver preview hard-reset`
and separately confirmed `~cleanupserver apply <code>` are the only cleanup
mode that includes eligible Hall messages. Successfully archiving/resetting the
campaign records a private durable per-server cutoff so old queued Hall
records and recoverable rankings cannot be reposted. The latest private
campaign recovery snapshot remains; persistent earned collectibles and
moderation records are not wiped. The cutoff applies even when the prior active
save was already gone. New campaigns produce Hall entries normally.
