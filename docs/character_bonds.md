# Optional character bonds and social scenes (API-free)

Grimm, Bloom, and Curse each have a local, playful relationship progression
outside Neon Goon City. It works without an AI key, using curated character
dialogue and fixed social choices. It is a game mechanic, not AI memory,
profiling, or analysis of chat.

Use the character's own prefix: `!` Grimm, `*` Bloom, `?` Curse.
Try these in Bot Playground (or another allowed ordinary server channel).

| Command (Grimm examples) | What it does |
| --- | --- |
| `!bond` | Explains this optional feature and command menu. |
| `!bond join` | Explicitly opts in to Grimm in this server, starting at zero. |
| `!bond talk` | A characterful scripted reply based on affinity, credited categories and preferred branch. |
| `!bond status` | Shows your own affinity (0–100), milestone, character title, preferred branch and category counts. |
| `!bond tree` | Shows all three character paths, the affinity and scene requirements, and earned badges. |
| `!bond branch` | Lists the character's branch IDs and shows your current preference. |
| `!bond branch rival` | Selects a preferred branch at 15 affinity. Choose a different branch or use `!bond branch clear` anytime without losing progress. |
| `!bond scene` | Lists nine short scenes and unlock requirements. |
| `!bond scene reaper-trial` | Reads a scene prompt and two exact A/B commands to play. |
| `!bond scene reaper-trial a` | Plays option A; option B has a different scripted outcome and credited activity category. `bond activity` is an alias. |
| `!bond keepsakes` | Shows your unique cosmetic first-completion scene keepsakes, separate from tradable gifts. |
| `!bond achievements` or `!bond badges` | Shows your own earned existing and branch milestone badges. |
| `!bond squad` | Shows your own three character scores; at 70 affinity with all three, unlock the Squad Family title and a unique group greeting. |
| `!bond privacy` | Explains stored data, reward limits and opting out. |
| `!bond leave` | Opts out and deletes your own saved profile and scene progress for Grimm in this server. |

The scene list also offers an optional menu of available scenes, then buttons for A/B. A menu belongs only to the requesting member in that channel, expires after 90 seconds and cannot submit twice. Another bond action, opt-out or rejoin makes the old choice stale. No button bypasses the unlocks or reward cooldown; the typed commands above remain available.

Repeat with `*bond` or `?bond` to interact with Bloom or Curse. Opt-in and
progress are separate for each character, server and member. Other people
can see command replies in channels where they have access. There is no
public bond leaderboard or way to look up another member's profile.

## The relationship trees

The original milestones (1, 5, 15, 35, 70 and 100 affinity) and activity
badges are unchanged. A preferred branch is unlocked at 15 affinity; it
affects scripted talk dialogue, **not** permissions or the ability to play
other branches' scenes. Character titles at 5, 15 and 100 reflect each
personality. Branch badges require both affinity and completed scenes
from that branch: 15 affinity and one scene, 35 and two scenes, 70 and all
three scenes. Selection alone never awards badges, and switching doesn't
take earned badges or keepsakes away.

| Character | Branch ID | Branch | Scene IDs (unlock at 0 / 15 / 35) |
| --- | --- | --- | --- |
| Grimm | `shieldbearer` | Shieldbearer | reliquary, midnight-patrol, lost-relic |
| Grimm | `rival` | Rival | reaper-trial, graveyard-gambler, scythe-riddle |
| Grimm | `confidant` | Confidant | ominous-omen, candlelit-crypt, last-stand |
| Bloom | `caretaker` | Caretaker | lost-companion, emergency-picnic, garden-rescue |
| Bloom | `performer` | Performer | karaoke-ambush, improv-show, sparkle-festival |
| Bloom | `merchant` | Merchant's Friend | midnight-bazaar, cafe-favor, treasure-map |
| Curse | `chaos` | Chaos Companion | cat-burglar, vending-court, glitch-portal |
| Curse | `sushi` | Sushi Supplier | sushi-tax, missing-sushi, sushi-hunt |
| Curse | `co-conspirator` | Co-Conspirator | suspicious-deal, fortune-cookie, midnight-heist |

Grimm goes from Stranger to Familiar Face to Trusted Goon; at 100 he
welcomes you into Grimm's Inner Circle. Bloom becomes Petal Pal, Bloom's
Sunshine, and finally Bloom's Favorite. Curse tolerates a Potential Victim,
then calls them a Sushi Accomplice and eventually Curse's Favorite Human
(he refuses to admit it).

All scenes are optional, short and entirely fictional. Each provides two
curated alternatives with different story outcomes. First completion gives
one unique bond keepsake, even if affinity is capped; replaying never
duplicates it. Keepsakes are profile achievements, not tradable items,
credits, role grants, permission changes, or consumable campaign gear.

## Affinity and privacy

After you opt in, a successful allowlisted personality command (such as
`!gloom`, `*hug`, or `?sushi`), bond talk, or completed scripted scene may
earn one affinity point. Credited categories are banter, support, play,
and conversation. Each character awards at most one point per five
minutes, six per UTC day, and 100 total affinity. Talks and completed
scenes share a persisted one-minute cooldown and remain available after
the daily or lifetime reward cap. The scene menu and preview don't award
progress or consume this cooldown.

Progress is never lost because you do not play; there are no streaks,
decay, or unsolicited check-ins. All keepsakes and achievement badges
are cosmetic and do not grant Discord roles or elevated permissions.

Only explicit completed character commands are considered. There is no
ambient message surveillance, message history, raw command text, external
API call, public leaderboard, or administrator lookup command. The local
SQLite database records server/member/character IDs, affinity/category
counts, the UTC reward day/count, last credit/talk timestamps, the
optional fixed branch ID, scene completion flags, and opaque menu generation/revision identifiers for stale-action protection. Scene
choices are not stored as raw text. The database survives restart;
existing rows are migrated additively without resetting scores or badges.

`bond leave` deletes the selected profile, branch and scene progress. The
bot also removes the relevant profile(s) when Discord reports a member or
the bot left the server. If the bot was offline when that happened, the
live departure event may not be available.

The database `config/character_bonds.sqlite3` and its SQLite sidecars are
private runtime files; do not commit them. Back them up while the bots
are stopped if you intend to move existing local progress to another
computer.
