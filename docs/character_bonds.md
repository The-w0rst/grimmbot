# Optional character bonds (API-free)

Grimm, Bloom, and Curse each have their own local, playful relationship
progression. It is a game mechanic, not an AI memory or analysis of chat.

Use the character's own prefix: `!` Grimm, `*` Bloom, `?` Curse.

| Command (Grimm examples) | What it does |
| --- | --- |
| `!bond` | Explains this optional feature and command menu. |
| `!bond join` | Explicitly opts in to Grimm in this server, starting at zero. |
| `!bond talk` | A short, characterful scripted response based on earned affinity and credited activity categories. |
| `!bond status` | Shows your own affinity (0–100), title, and category counts. |
| `!bond achievements` or `!bond badges` | Shows your own earned milestone and activity badges. |
| `!bond privacy` | Explains the stored data and reward limits. |
| `!bond leave` | Opts out and deletes your own saved profile for Grimm in this server. |

Repeat with `*bond` or `?bond` to interact with Bloom or Curse. Opt-in and
progress are separate for each character, server, and member. Other people
can see command replies in channels where they have access.

After you opt in, a successful allowlisted personality command (such as
`!gloom`, `*hug`, or `?sushi`) or a bond talk may earn one affinity point.
Credited categories are banter, support, play, and conversation. Each
character awards at most one point per five minutes, six per UTC day, and
100 total affinity. Talks themselves have a persisted one-minute cooldown
and remain available after the daily or lifetime reward cap. Progress is
never lost because you do not play; there are no streaks, decay, or
unsolicited check-ins. No achievements grant roles or elevated permissions.

Only explicit completed character commands are considered. There is no
ambient message surveillance, message history, command argument storage,
raw content, external API call, public leaderboard, or administrator
lookup command. The local SQLite database records server/member/character
IDs, affinity/category counts, the UTC reward day/count, and the last
credit/talk timestamps. It survives restart. `bond leave` deletes the selected
profile; the bot also removes the relevant profile(s) when Discord reports
a member or the bot left the server. If the bot was offline when that
happened, the live departure event may not be available.

The database `config/character_bonds.sqlite3` and its SQLite sidecars are
private runtime files; do not commit them. Back them up while the bots are
stopped if you intend to move existing local progress to another computer.
