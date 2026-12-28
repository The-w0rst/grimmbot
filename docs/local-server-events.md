# Optional local server events

Local events are API-free, work-safe mini-challenges hosted by Grimm with
rotating Grimm, Bloom and Curse themes. They start **disabled** in every server.
A server administrator explicitly enables them; members opt into an individual
challenge only by choosing to play. No person is automatically enrolled or
pinged, and nothing changes a Discord role, nickname, warning, permission,
existing XP balance, or access level.

## Administrator controls

- `!event enable`: opt this server in. An eligible challenge is posted on the
  next poll (within roughly one minute once the bot is online). One event is
  permitted every rolling 24 hours, and events expire after 24 hours.
- `!event disable`: stop scheduled posts and close the current challenge.
  Scores are retained; repeated disable/enable commands cannot restart the
  posting interval or create another event early.
- `!event preview`: in `#bot-playground`, preview the next challenge without
  starting or reserving an event or modifying any score.

Scheduled posts **only** go to the exact, unique, member-readable and
member-writable `#bot-playground` (under **Side Quests** or uncategorized).
The bot needs view/send access there, the channel/category cannot be NSFW, and
a private or staff channel mapping is never accepted. If the channel cannot be
safely resolved, the scheduler waits without sending elsewhere. It does not
create a channel or modify access.

## Member commands

In `#bot-playground`:

- `!event` (or `!events`): view the current daily challenge and three choices.
- `!event join A`, `!event join B`, or `!event join C`: play one round, receive
  a short persona-themed outcome and 1–3 local event fun points. All choices
  are playful and rewards have no monetary or permission value. You may play
  once per active challenge; repeating the command does not award extra points.
- `!event score`: view your own cumulative local event score for this server,
  kept separate from the normal progression/XP system.

No external music, lyrics, media, or AI provider is used. All event text is
curated locally, and no free-form user submissions are stored or broadcast.

## Persistence and behavior on outages

The ignored local `config/local_events.sqlite3` database retains each server's
settings, next due time, current event, and per-member event-score counters.
Only current-event participation identifiers are retained; no message content
or user profiles are collected. The event database is never published.

The scheduler claims the occurrence before sending a Discord post so a process
restart or uncertain delivery cannot create repeated announcements. If an
announcement fails, there is no retry spam; the event is still visible through
`!event` in the safe playground, if the channel remains eligible. A long
outage produces one fresh eligible event, never a backlog of missed posts.

## Expanded challenge rotation

The event library now includes 21 original work-safe scenes with a rotating
Grimm, Bloom and Curse theme: crypt trials, omens and patrols; Bloom's bazaar,
picnic, karaoke, lost companion and festival; Curse's cat-burglar mystery,
sushi tribute, glitch portal and fictional world boss; and squad feuds and
heists. They remain optional standalone activities in Bot Playground, separate
from Neon Goon City combat, credits and inventory. After the first six events,
the selection is shuffled within each persona's pool without repetition within
a cycle. The live challenge identity is saved so upgrades or restarts do not
change a posted challenge or its answers. The preview and next actual event
use the same selection.
