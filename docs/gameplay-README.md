# Neon Goon City — Player Handbook

**A persistent, six-player cooperative cyberpunk tabletop adventure for Goon Squad.** Curse is your cat-shaped dungeon master; Grimm and Bloom are supporting companions. You do not need an OpenAI key, Spotify, voice processing, or a paid game currency to play.

*Verified against the current GrimmBot offline campaign source, including the owner-only cheat controls. This guide describes implemented rules and command signatures, not proposed mechanics or a new live playtest.*

## Quick start — copy these into Discord

Under **Side Quests**, open **#neon-goon-city**. Every campaign command below uses Curse's question-mark prefix `?`; owner cheat controls are the exception that must be entered in a private DM. **#bot-playground** is for casual bot interactions; **Party Chat** is optional voice for human players. If the campaign channel is missing, ask staff to run the setup preview.

```text
?cyberstart medium medium
?cybercreate netrunner Street tech from the undercity
?cyberparty
?cyberquest
?cyberchoose broker
?cyberexplore
?cyberact tech Restore the street-grid relay
?cyberstatus
```

The example uses a Netrunner's strongest skill, Tech, and the broker route's +2 Tech bonus. After the first successful progress point on the default pace, the next progress-point fight is a boss. Use `?cybertactics` to see odds before committing; try `?cyberfight aimed` on your turn. Read `?cyberinventory` for actual loot and exact item keys. On returning later, type **`?cyberstart` alone** to see your existing campaign. There is no automatic reset. After the finale, a server manager can use `?cybernew medium medium CONFIRM` to archive the completed campaign and start fresh without deleting chat. Choose a different difficulty or length if desired. Normal campaign rollover preserves the Hall of Heroes. Only a separate server-owner-confirmed hard reset in Bot Logs clears test history and the Hall; New Here, roles, members, artwork and shared collectibles remain.

Open `?cyberstatus`, `?cyberquest` or `?cybertactics` to use short-lived, optional buttons for exploration, routes, combat and personal inventory. Buttons belong to the requesting player in that channel, expire in 90 seconds, and reject stale game revisions. The current player sees available turn actions; wounded players can also use eligible healing buttons outside combat even when it is not their turn. Other active party members can view their own inventory privately with **My inventory**. Typed commands are always available, including if AI narration or a restart makes a menu stale.

After actions, Curse shows a short list of relevant, copyable next commands. In combat, the footer lists attack styles, tactics, and healing only when applicable; out of combat it offers route, exploration, skill, and inventory actions. The actual rules still validate every turn.

Bloom runs the campaign's Neon Bazaar; visit with `?cybershop` and purchase with `?cyberbuy <item>`. Curse still processes transactions rules-authoritatively; Bloom never changes prices or rewards through dialogue. An explicit trusted relationship favor can offer a small, limited discount; see below.

The read-only **Neon Hall of Heroes** channel archives public game milestones and the final ranking by actual player XP, chapter contributions, level, and credits. The owner can preview a campaign-only clean slate in private Bot Logs after completion; the Hall is preserved. See [Hall of Heroes](campaign_hall.md) and [campaign welcome](campaign-welcome.md).

## Complete command reference

Square brackets mean optional; angle brackets mean required. Do not type the brackets. Item keys use underscores, and Discord member arguments are mentions. All commands in this table are player commands; the manager and owner commands appear in a separate section below.

| Command | What it does | Example |
|---|---|---|
| `?cyberhelp` | Shows the in-game help menu. | `?cyberhelp` |
| `?cyberstart [difficulty] [length]` | Starts or resumes a save; settings lock after first character joins. | `?cyberstart hard long` |
| `?cybercreate <class> [background]` | Joins or restores your saved character; background is optional. Alias: `?cyberjoin`. | `?cybercreate ghost Rooftop courier` |
| `?cyberparty` | Lists active characters, HP, pauses and current/initiative order. | `?cyberparty` |
| `?cyberstatus` | Scene, objective progress, encounter and your XP, level, credits and attributes. | `?cyberstatus` |
| `?cyberquest` | Objective and available routes. Alias: `?cyberquests`. | `?cyberquest` |
| `?cyberchoose <route>` | Current character locks a listed route before the first roll. | `?cyberchoose broker` |
| `?cyberexplore` | Reveals the saved scene outside combat (can earn scout souvenir). | `?cyberexplore` |
| `?cyberact <skill> <action>` | Resolves one actual d20 skill check (combat, tech, stealth, talk, medicine). | `?cyberact stealth Slip past the proxy` |
| `?cyberfight [style]` | Starts battle or performs one exchange on your turn; default standard. | `?cyberfight guarded` |
| `?cybertactics` | Preview next pattern, odds, damage and protection. Does not spend turn. | `?cybertactics` |
| `?cyberheal [item]` | Use a medkit (default), repair patch or trauma kit. Uses turn in combat. | `?cyberheal trauma_kit` |
| `?cyberuse <item>` | Use a harmless novelty item outside combat. | `?cyberuse rubber_duck` |
| `?cyberrest` | Party safehouse recovery once per chapter, outside combat. | `?cyberrest` |
| `?cyberfavor [companion] [bonded]` | Show availability or request limited self-only aid; bonded is optional at 35 affinity. | `?cyberfavor bloom bonded` |
| `?cyberevent [operation] [value]` | Optional API-free side encounter: catalog, start, choose or decline. | `?cyberevent start random` |
| `?cybervillains` | Lists recurring rivals and battle history. | `?cybervillains` |
| `?cyberinventory` | Your usable item keys, medkits, credits, equipped slots, charges. | `?cyberinventory` |
| `?cybershop` | Visit Bloom's Neon Bazaar: universal equipment, health and novelty supplies. | `?cybershop` |
| `?cyberbuy <item> [bonded]` | Buy ordinary stock outside combat; eligible bonded health discount consumes Bloom’s chapter favor. | `?cyberbuy medkit` |
| `?cybergear <class> [page]` | Catalog of earned class-specific gear; page 1 or 2. | `?cybergear solo 2` |
| `?cyberequip <item>` | Equip an owned eligible item outside combat. | `?cyberequip pulse_shield` |
| `?cyberunequip <slot>` | Remove weapon, armor, tool or cyberware; keep ownership. | `?cyberunequip armor` |
| `?cybercharge [item]` | Restore battery of owned rechargeable gear for 4 credits outside combat; defaults to pulse_shield. | `?cybercharge pulse_shield` |
| `?cybertrade @member <offered_key> <requested_key>` | Propose one-for-one eligible gear trade; requires consent. | `?cybertrade @Player arc_baton padded_vest` |
| `?cybertrades` | Show your pending gear offers. | `?cybertrades` |
| `?cyberaccept <code>` | Recipient accepts exact gear offer. | `?cyberaccept CODE` |
| `?cyberdecline <code>` | Recipient declines an offer. | `?cyberdecline CODE` |
| `?cybercancel <code>` | Sender withdraws an offer. | `?cybercancel CODE` |
| `?cybercatalog [chapter]` | Browse 30 collectible unlocks; chapter 1–5 optional. | `?cybercatalog 3` |
| `?cyberchampion [status]` | Check your earned cosmetic final-boss title. | `?cyberchampion` |
| `?cyberjournal` | Displays five most recent saved campaign events. | `?cyberjournal` |
| `?cyberchat <message>` | Ask Curse, the narrator, for contextual story or advice. | `?cyberchat What should we investigate next?` |
| `?cybertalk <Grimm|Bloom|Curse> <message>` | Speak to a chosen companion. | `?cybertalk Grimm What is your plan?` |
| `?cyberwhispers [on/off/status/request]` | Opt in/out, inspect your preference or request a private story clue. | `?cyberwhispers on` |
| `?cyberpause` | Temporarily remove yourself from active turns, preserving your sheet. | `?cyberpause` |
| `?cyberresume` | Rejoin turn order with saved HP/XP/gear. | `?cyberresume` |
| `?cyberleave` | Leave outside combat, preserving saved character to rejoin. | `?cyberleave` |

### Manager and owner commands — not ordinary player commands

| Command | Required permission | Purpose |
|---|---|---|
| `?cyberpauseplayer @member` | Manage Server | Pause an absent player without deleting progress. |
| `?cyberresumeplayer @member` | Manage Server | Resume a paused player. |
| `?cyberchampion enable` | Actual server owner | Verify/create the safe cosmetic champion role and enable awards. |
| `?cyberchampion disable` | Actual server owner | Disable future title grants; keep already-earned titles. |
| `?cybercheat [status]` | Actual server owner; Curse DM only | Open the private menu and automatically select a sole active owned campaign. |
| `?cybercheat targets` / `?cybercheat select 1` | Actual server owner; Curse DM only | List campaigns and select a displayed number if more than one exists. |
| `?cybercheat enable CONFIRM` | Actual server owner; Curse DM only | Enable and permanently mark the current campaign as cheat-assisted in the private owner menu/audit without deleting progress. |
| `?cybercheat next <easy/medium/hard/normal>` | Actual server owner; Curse DM only | Set or clear a one-encounter difficulty override before combat. |
| `?cybercheat gear <item_key>` | Actual server owner; Curse DM only | Give your own campaign character any catalog equipment, even off-class or legendary. |
| `?cybercheat catalog <class> [1/2]` / `?cybercheat shop` | Actual server owner; Curse DM only | Find item keys privately. |
| `?cybercheat restore` | Actual server owner; Curse DM only | Restore your own HP and shield charges, including in combat. |
| `?cybercheat finish` | Actual server owner; Curse DM only | Instantly finish an active boss on your own turn, with one of 20 comedic scenes and normal rewards. |
| `?cybercheat credits <1–1000>` / `?cybercheat xp <1–300>` | Actual server owner; Curse DM only | Add positive credits or XP, subject to bounded cheat totals. |

**Owner cheat mode:** Open a private DM with Curse and type `?cybercheat`. No IDs are needed. If multiple active campaigns are listed, select the displayed number. The older `?cybertest <server_id> <campaign_channel_id> <action> [value]` still works. Public invocations do not run or receive a bot reply. Curse checks current server ownership and the exact configured campaign channel. Gear, XP and credits are added outside combat; restore may be used during battle. The next difficulty override changes only the next fight, including enemy DC, HP and retaliation; normal campaign settings resume afterward. Off-class test gear may be equipped by the owner's character, but normal trade restrictions (including bonded legendaries) remain intact. Cheat mode is marked only in the private owner menu and local audit; no public cheat label, override announcement, or private adjustment appears in the journal or AI narrator context. Normal gameplay still shows actual stats, gear and tactical odds; regular loot, trophies and Champion awards operate normally. The controls do not directly mint shared collectibles or Discord roles. The boss finish uses ordinary victory reward logic; see [cinematic boss finish](campaign_boss_finish.md). No API keys are needed.

There is no normal player reset command. Existing campaign saves remain intact on a restart. If the group wants to begin again, staff may arrange a differently configured campaign channel or separately authorize an archived reset using installation's admin tools.

## Private story messages

Use `?cyberwhispers on` to opt in for the current campaign. Once you've explored or chosen a route, Curse may privately DM you a chapter-specific clue attributed to Grimm, Bloom or Curse. `?cyberwhispers request` tries the same clue pool; `?cyberwhispers status` checks your setting, and `?cyberwhispers off` stops future notes. Only living, active, unpaused characters outside combat are eligible. There is one delivery attempt per player per chapter, including after restarts and toggles. If Discord DMs are closed, no clue or delivery result is posted publicly. Clues do not change your HP, equipment, XP, favors, rewards or mechanics. A new campaign requires a new opt-in. Let your party know only if you choose to share a clue.

## Health, consumables and optional private interactions

Buy fictional health items with `?cyberbuy repair_patch` (3 credits, heals 3 HP,
cap 5), `?cyberbuy medkit` (6 credits, heals 6 HP, cap 5) or
`?cyberbuy trauma_kit` (10 credits, heals 10 HP, cap 3).
Use `?cyberheal <item_key>`; bare `?cyberheal` still uses a medkit.
Combat healing consumes a valid turn and cannot exceed maximum HP.
Purely cosmetic `rubber_duck` and `neon_confetti` cost one credit each,
cap 3. Use `?cyberuse <item_key>` outside combat; no stats or rewards change.

DM Curse `?cybersecret` for optional private in-world interactions. Curse
automatically identifies a sole eligible campaign, or asks you to select from
a numbered campaign list. Both attacker and participating target must explicitly
opt in via `?cybersecret pvp on`; either may opt out at any time. The private
menu identifies valid actions, prices and consenting eligible targets.
Effects are fictional, limited and nonlethal; one attempt per chapter, one
targeted player effect per chapter, no stacking, and no public actor identity.
The Glitch Brick stalls one exchange or causes one harmless exploration detour
and requires unanimous party opt-in in multiplayer. Solo players may use it
on their own. NPC actions are an in-world skill check against the current
chapter's fictional foe and consume a turn. Actions and private purchases are
not announced or journaled; public gameplay can show a generic disruption
and the actual resulting stats, never the actor's identity.

## Classes and starting resources

Every new player begins at **level 1, 0 XP, 10 credits, two medkits, empty equipment slots**. Solo begins with 16 HP; everyone else with 12 HP. Classes do not change during a save. Rejoining restores your old sheet rather than replacing it. Party size is at most six active characters. New joins wait until the current battle finishes.

| Class | HP | Combat | Tech | Stealth | Talk | Medicine | Speed | Reflex | Intelligence | Playstyle |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Solo | 16 | +4 | 0 | +1 | +1 | 0 | 2 | 3 | 1 | Frontline fighter, reliable combat and largest HP. |
| Netrunner | 12 | +1 | +4 | +2 | 0 | 0 | 2 | 2 | 3 | Hacking and infiltration. |
| Ghost | 12 | +2 | +1 | +4 | 0 | 0 | 3 | 3 | 1 | Stealth specialist, fastest starting initiative. |
| Face | 12 | +1 | +1 | 0 | +4 | +1 | 2 | 2 | 2 | Negotiation and social checks. |
| Medic | 12 | +1 | +1 | 0 | +1 | +4 | 1 | 2 | 3 | Medicine checks; healing commands still self-only, not a separate targeted spell. |
| Tech | 12 | +1 | +4 | 0 | 0 | +2 | 1 | 2 | 3 | Technology and medical backup. |

Class aliases at character creation: fighter/warrior/runner = solo; hacker = netrunner; rogue = ghost; bard = face; cleric = medic; engineer = tech. The catalog uses the six canonical class names.

## How turns, experience, damage and recovery work

- One successful check or won fight grants one progress point. A natural 1 fails; a natural 20 succeeds. Skill checks roll d20 + class skill + level minus one + equipment + route modifier when applicable; high Intelligence adds a Tech bonus. A failed check costs 2 HP but cannot reduce you below 1 HP. The current player advances to the next conscious, unpaused participant after a check or exchange.
- A victory grants participating players 10 XP and 5 credits; chapter completion grants 20 additional XP, 15 credits (some routes add 5), one medkit up to five, and universal chapter gear if not already owned. Personal class loot and collectible trophies have separate contribution rules.
- Level is 1 + floor(XP / 30); each gained level increases maximum and current HP by 3. Levels and XP have no stated cap.
- An attack on a living foe can cause retaliation whether it hits or misses. Defeating the foe prevents retaliation. If everyone available is down, the party retreats, recovers half maximum HP (at least one), and retains quest progress; no victory rewards for a retreat.
- A medkit restores up to 6 HP to yourself. It costs 6 credits in the shop, and you may carry up to five. In combat it consumes your turn and marks your contribution; no enemy attack or pattern advance occurs on the healing turn. Downed characters cannot act; recover outside combat.
- Safehouse rest fully heals and charges gear for participating, unpaused characters once per chapter, outside combat. When no one needs health or charge, it does not spend the rest.
- Pausing is especially useful if someone leaves Discord mid-battle. It does not erase their initiative, HP, inventory or saved sheet. If everyone is paused, the fight waits.

## Campaign rules in detail
### Routes, recurring villains and equipment

All five original chapters remain playable at every length.
The default Medium difficulty and Medium length still require two successful
checks or victories per chapter. At the start of any chapter, **?cyberquest** shows optional
routes; the current turn's player can lock one route with **?cyberchoose
<route>** before the first skill check or fight. If the party simply plays,
the classic route stays available. Every chosen route changes the actual
quest objective, featured rival, difficulty, favored skill (+2), chapter loot
and sometimes extra credits. The finale also remembers earlier decisions.

| Chapter | Branch choices |
| --- | --- |
| The Midnight Blackout | `community` (clinic power) or `broker` (fixer contract) |
| Ghosts on the Wire | `witness` (escort) or `splice` (relay infiltration) |
| The Last Encore | `liberate` (free performers) or `deal` (backstage bargain) |
| The Sushi Signal | `rescue` (save dockworkers) or `hunt` (intercept a rival) |
| The City Beneath | `commons` (shared network) or `accord` (public charter) |

**?cybervillains** reveals recurring rivals Switchback and Velvet Relay.
Their defeated proxies return with bounded stronger defenses; each new
encounter uses their persisted history. A fight at the final required progress
point in a chapter is a distinct boss proxy, with extra HP and difficulty
(e.g. the second point on the default pace, the first on Easy Short, and the
fourth on Hard Long). A skill
check can complete the chapter without fighting its boss. Random exploration
scenes are story flavor; only the rules engine awards actual loot or credits.

Each completed chapter gives equipment loot alongside the existing XP,
credits and medkit rewards. **?cybershop** shows available gear and prices.
Use **?cyberbuy medkit** or **?cyberbuy <item>** to spend saved credits,
**?cyberequip <item>** to equip owned gear, and **?cyberunequip
<weapon|armor|tool|cyberware>** to remove it. Manage gear outside combat. Inventory
lists the exact item keys and currently equipped gear. Weapons improve
damage/accuracy, armor reduces incoming damage (minimum 1), and tools
improve skill checks. Gear is unique and does not stack; medkits cap at five.
All gear, credits, choices, rival history and campaign state survive restarts. Before each chapter transition, the store atomically replaces the private rolling recovery snapshot. Confirmed reset/rollover also replaces that single full snapshot. A compact latest finale ranking remains for Hall delivery, not a collection of old saves. No automatic restore or public backup-content command is provided. See [local storage policy](storage-policy.md).

### Optional companion favors

Use **?cyberfavor** to see current availability, explicit costs and limits.
These are optional, self-only rules actions outside combat, available once
per companion per party per chapter:

- **?cyberfavor curse** — the selfish cat demands **5 campaign credits** for
  emergency sushi that restores up to 6 HP. No credits or favor are spent if
  the character is already at full HP or cannot pay.
- **?cyberfavor bloom** — Bloom offers free encouragement and care, restoring
  up to 4 HP when injured.
- **?cyberfavor grimm** — Grimm reluctantly puts a protective ward on you.
  It reduces the next incoming hit that can be reduced by up to 2 damage
  (minimum damage 1), persists across a restart, and expires at chapter end.

A full-HP healing request, paused character, unavailable favor, or
in-combat request cannot consume a favor or cost credits. Using a favor
does not complete an objective, earn XP, advance turns, or award collectible
souvenirs. The mechanic changes saved state only when a player explicitly
requests the favor; ordinary character dialogue never applies it.

### Discord relationships and trusted campaign favors

Outside the campaign, the three characters have API-free relationship
trees and optional local social scenes. In Bot Playground use
`!bond` (Grimm), `*bond` (Bloom), or `?bond` (Curse) to see the live menus.
Opt in separately with the corresponding `bond join`. These relationships
are server-specific and separate from campaign XP. See [character bonds](character_bonds.md).

At 35 or more affinity with the relevant character, request an explicit
bonded favor instead of the ordinary version:

- `?cyberfavor grimm bonded` raises the next reducible ward from 2 to 3.
- `?cyberfavor bloom bonded` heals up to 5 HP rather than 4, still free.
- `?cyberfavor curse bonded` costs 4 rather than 5 campaign credits; the
  normal healing limits still apply.
- `?cyberbuy repair_patch bonded` uses Bloom's same party favor to save
  one credit on an eligible ordinary healing supply.

These share the same once-per-companion, per-party, per-chapter limits;
the discount and Bloom healing are alternatives, not additional charges.
Normal prices and favors remain available without any Discord bond.
Opt-in/opt-out never deletes already-earned campaign equipment or progress.

### Optional side encounters

`?cyberevent catalog` lists all 15 scripted encounters and hosts. While
outside combat, try `?cyberevent start random` or choose `grimm`, `bloom`,
`curse` or `squad`. Curse prints the current offer's choices and token;
use exactly the displayed `?cyberevent choose <code> A/B/C` or
`?cyberevent decline <code>`. There is one offer per party per chapter.
The squad-hosted scenes allow each eligible party character a personal
choice, and never force anyone to participate. The local skill check may
reward a small number of credits, a consumable, healing or a cosmetic
souvenir. Failure costs no rewards or supplies. No route selection,
main-quest progress or active combat turn is consumed.

The 15 encounters vary by personality: Grimm's trials, omens and survival
drills; Bloom's bazaar, picnic, karaoke and rescue; Curse's sushi challenge,
cat burglar, glitch portal and suspicious deal; plus squad feuds, heists
and a training world boss. The 30 main chapter collectible catalog is
unchanged; four additional successful side-encounter souvenirs are cosmetic: Cyber-Moth Rescue Charm, Glitched Portal Token, Midnight Practice Relic and Wandering Hologram Trophy.

### 30 campaign-only collectibles

The shared member collectible inventory contains 30 distinct main-chapter Neon Goon City
items (source `cyber`): four chapter souvenirs plus two boss trophies in
each of the five chapters. They are fictional keepsakes, not usable gear,
and do not change character stats or credits. The seventeen shop equipment items
remain separate in **?cyberinventory**.

**?cybercatalog [chapter number]** lists names, rarities and unlocks; without a chapter it includes the four optional side-encounter souvenirs.  Each
reward is awarded at most once per eligible member in a saved campaign:

- **Scout (common):** personally use `?cyberexplore` while conscious and outside
  combat in that chapter. Revisiting the same scene cannot award it again.
- **Objective (common):** personally pass a real `?cyberact` skill check in the
  chapter. Failed rolls and nonparticipants receive nothing.
- **Combat (rare):** actually attack or consume a medkit in an ordinary proxy
  or boss battle that the party wins. You must still be participating when
  it is won. Earning this souvenir from a proxy prevents a second one from
  the chapter's boss. Retreats never award it.
- **Route (rare):** contribute a successful skill check or participate in a
  won battle in the chapter, still be participating at completion, and finish
  either explicitly chosen branch. Both branch choices share that chapter's
  souvenir. Playing the default classic route does not award this item.
- **Boss (rare):** participate and contribute to the win against the chapter's
  distinct boss proxy.
- **Finisher (legendary):** land the decisive attack against that boss; only
  that player gets the separate finisher trophy.

| Chapter | Scout | Objective | Combat | Route | Boss | Finisher |
| --- | --- | --- | --- | --- | --- | --- |
| 1 — The Midnight Blackout | Market Blackout Pass | Relay Calibration Seal | Sentinel Circuit Shard | Midnight Route Charter | Midnight Relay Trophy | Midnight Relay Final Spark |
| 2 — Ghosts on the Wire | Undercity Wayfinder Chip | Courier Checksum Seal | Wireguard Proxy Coil | Ghostwire Passage Token | Wireghost Memory Trophy | Wireghost Final Signal |
| 3 — The Last Encore | Backstage Holo Ticket | Encore Cue Crystal | Prism Warden Fragment | Neon Theater Playbill | Encore Prism Trophy | Encore Standing Ovation |
| 4 — The Sushi Signal | Harbor Tide Tag | Sushi Signal Marker | Salvage Proxy Bearing | Dockworker's Route Flag | Harbor Beacon Trophy | Harbor Last Light |
| 5 — The City Beneath | Forgotten Metro Token | Network Handshake Seal | Guardian Proxy Lens | City Charter Emblem | Neon City Core Trophy | Neon City Final Spark |

All 30 are obtainable in one solo campaign at the default pace or longer:
choose a route, explore, pass at least one skill check, then defeat the
chapter's boss as the final progress point. On Easy or Medium Short there
is only one available progress point per chapter, so a skill-check finish
or a boss finish earns different souvenirs; not all 30 can be earned in
one such short run. In multiplayer campaigns the actual contributors earn their own
eligible items. Paused or inactive players do not receive combat, route or
boss awards while inactive. Earned reward IDs prevent claiming another copy
merely by trading the original.

Each collectible is committed first to the campaign's private durable
outbox. If the shared collection is temporarily unavailable, pending
rewards retry on later campaign interactions. Delivery uses stable
per-campaign, chapter/milestone and member reward IDs to avoid granting the
same item again after a restart. No earlier progress is retroactively
credited for the new souvenirs. Existing character sheets, progress and
reward IDs are preserved; older in-progress battles keep their original
enemy HP and difficulty and do not retroactively become trophy bosses.

Five quest chapters, d20 skill checks and turn-based combat work without an OpenAI
key. With a configured key and Curse AI explicitly enabled, Curse narrates the already-resolved turn with recent
campaign events and authoritative stats. Dialogue and narration use the same
installation-wide API budget, one bounded request per eligible command. AI cannot
award XP, change items, decide rolls, or execute server commands. API failures do
not erase a completed turn. The engine saves rules results in the ignored local
`config/campaigns.sqlite3` database, per server and channel. Back up that database
with the bots stopped before moving installs. No raw Discord chat history is
collected for game memory. Voice is a place for players to talk; no voice processing
is added. This is an original lightweight tabletop system, not a complete D&D rules
implementation.

### Tactical exchanges (optional, offline)

`?cyberfight` still uses the original standard D20 attack: 2–6 damage on a
hit, +2 on a natural 20; a surviving foe returns 1–3 + chapter-index/2
(rounded down) damage, minus armor, minimum 1. Character skill, level,
route and properly equipped gear continue to modify the rolls.
`?cybertactics` previews the next enemy pattern, exact hit probability,
outgoing damage and possible retaliation for your character. It does not
spend a turn. A natural 1 always misses and a natural 20 always hits.

Choose a style on your turn with `?cyberfight <style>`:

| Style | Accuracy | Damage on hit | Incoming damage |
|---|---:|---:|---:|
| standard | unchanged | unchanged | unchanged |
| aimed | +2 | −1 | unchanged |
| guarded | −1 | −1 | −2 (min 1) |
| burst | −2 | +2 | +1 |

The next exchange's holographic telegraph is displayed in status and after
each non-final attack. Three distinct patterns rotate according to chapter
and proxy/boss phase: Exposed Hologram cancels aimed's −1 damage penalty;
Charged Pulse gives guarded another point of protection; Fractured Ward
restores one point of burst's accuracy penalty. No pattern changes standard
combat; these are optional tactical opportunities rather than mandatory new
penalties. Bosses start one phase further into each chapter's pattern.
Pattern state is saved per encounter and restores after restart. A medkit
uses the existing healing turn; it does not advance the enemy pattern.

Three optional sidegrades expand the original nine gear items:

- Focus Prism (tool, 16 credits): +1 combat, giving up a non-combat skill tool.
- Spectral Wand (weapon, 20 credits): +2 combat, no damage bonus; more
  reliable than the Neon Blade, but less damaging on a successful hit.
- Veil Weave (armor, 20 credits): −1 incoming damage (minimum 1), +1 stealth;
  a less protective alternative to the heavier Mirror Coat.

Purchased gear still must be equipped, each character has only one slot of
each type, and equipment cannot be changed mid-fight. There are no real-world
weapon specifications, extra API calls or paid currencies involved.

### Viewing and trading collectible souvenirs separately

Go to **#bot-playground** or **#gooning** (not the campaign channel) for Grimm's shared collection commands. These use the exclamation-mark prefix. The campaign collectibles appear under source `cyber`.

| Command | Purpose |
|---|---|
| `!collection cyber [page]` | View your earned campaign souvenirs, rarity, counts and 16-character item codes. |
| `!gifttrade @member <offered_code> <requested_code>` | Offer a collectible swap using the two item codes. |
| `!giftaccept <offer_code>` | Recipient accepts the collectible offer. |
| `!giftdecline <offer_code>` | Recipient declines. |
| `!giftcancel <offer_code>` | Sender cancels. |

Collectible offers expire after 24 hours, require participant consent and use a separate 12-character offer code. They never transfer playable equipment. Use the `?cybertrade` family in the campaign channel for usable gear, with its different item keys and offer codes.

### API-free narrator and supporting characters

Curse narrates committed scenes with varied, selfish and playful local lines.
Use ?cyberchat <question> for advice or ?cybertalk Grimm|Bloom|Curse <question>
to speak to the supporting characters. Their scripted answers depend on the
current chapter, route, encounter, HP, and question type. A brief supportive or
dry companion reaction can follow consequential actions. Dialogue itself never
changes the rules engine; only explicit campaign commands resolve mechanics.
The journal records a controlled dialogue topic instead of raw questions.
When optional AI narration is configured but unavailable, the same local
storytelling takes over; saved progress, inventories, and turn order stay authoritative.

### Campaign difficulty

- **Easy:** skill and attack target numbers are 2 lower, enemy HP reduced by 2–4 as chapters advance, and retaliation reduced by 1 (minimum 1).
- **Medium:** original balanced rules with no changes to existing saves.
- **Hard:** target numbers rise by 1 and enemy HP rises by 1–3 as chapters advance. Retaliation remains unchanged to avoid overwhelming weaker classes.

All difficulties retain routes, gear, boss identity and party-size scaling.
New characters have the same starting resources on every mode.

### Campaign length

All five chapters are always available. Difficulty still controls the
challenge of a check or fight; length separately controls how many successful
progress points advance a chapter. New Hard campaigns require one additional
milestone per chapter.

| Difficulty | Short | Medium | Long |
| --- | ---: | ---: | ---: |
| Easy | 1 / 5 total | 2 / 10 total | 3 / 15 total |
| Medium | 1 / 5 total | 2 / 10 total | 3 / 15 total |
| Hard | 2 / 10 total | 3 / 15 total | 4 / 20 total |

Cells show required successful progress points per chapter / across all five
chapters, not combat turns or a guaranteed duration. A failed check or
incomplete fight does not advance the objective. The final progress-point
fight is always the chapter boss, but a successful skill check at that point
is a valid alternative. Status, quest, narration, and tactics preview use
the saved target.

Before anyone joins, a party may run **?cyberstart easy short** or any of the
nine combinations. **?cyberstart short** and **?cyberstart long** change just
the length; a single **medium** is interpreted as difficulty. Use two words
to choose Medium length explicitly. **?cyberstart** alone never resets
progress or settings. Both settings lock permanently after a character
joins, including inactive characters retained in the save. Ask staff to configure another campaign channel for a fresh campaign.

Older saves keep their exact prior two-point chapter target, even if they
were Hard, and their in-flight foe, initiative, HP and existing rewards are
unchanged. A new Hard Medium campaign uses three points per chapter; that
new pacing does not retroactively alter a saved campaign.

### Initiative, attributes and rechargeable armor

At the beginning of each multiplayer battle the engine rolls d20 + Speed +
Reflex (bonus capped at 8) for each participating character. Higher totals act
first; ties favor higher Reflex and then the current party rotation. If the
initiating player is not first, the battle starts without consuming an attack.
The order is displayed in the encounter and `?cyberparty`, persists through
restarts, and skips paused/downed characters. Solo play still proceeds directly.
Existing in-flight encounters keep their original order; skill checks outside
battle use ordinary party rotation.

| Class | Speed | Reflex | Intelligence |
| --- | ---: | ---: | ---: |
| Solo | 2 | 3 | 1 |
| Netrunner | 2 | 2 | 3 |
| Ghost | 3 | 3 | 1 |
| Face | 2 | 2 | 2 |
| Medic | 1 | 2 | 3 |
| Tech | 1 | 2 | 3 |

Intelligence above 2 gives +1 Tech per two points. Reflex of 4+ reduces
guarded retaliation by an additional point; minimum incoming damage remains 1.
The new cyberware slot accepts one item: Synaptic Accelerator (+2 Reflex),
Kinetic Leg Augments (+2 Speed), Neural Coprocessor (+2 Intelligence), or
Reflex Dampener (-1 incoming damage). Each costs 20 campaign credits; attributes
are capped at 5. Mirror Coat trades one Speed for reliable protection.
The other ordinary armor remains unchanged.

Pulse Shield is an alternative armor (22 credits) with three charges.
It reduces a hit by up to two damage, consuming one charge only if it actually
absorbs damage. At zero charges, it provides no protection. Its battery persists
through restart and equipment swapping; a safehouse rest recharges it or use
`?cybercharge pulse_shield` outside combat for 4 campaign credits. Full batteries
cannot be charged again. The inventory and tactics preview show live charge.

### Class-specific equipment, rare drops and trades

The campaign now has 113 usable equipment choices: 17 universal pieces in
the shop, plus 96 class-specific earned pieces (16 per class). Medkits and
the separate 30 collectible trophies are not counted as equipment. Use
`?cybergear <solo|netrunner|ghost|face|medic|tech> [1|2]` to inspect builds.
The first page lists five common, three uncommon and two rare pieces; page two
shows five legendary implants and one legendary weapon. They offer different weapon, armor, tool and
cyberware combinations instead of a single class best-in-slot weapon.

Each active contributor receives one personal class-item roll per completed
chapter: common 60%, uncommon 30%, rare 10%. Items are not shared rolls or
bought in the shop; players cannot farm an earlier award by trading it.
If every unearned item of a rolled rarity is unavailable, another available
tier is used. Universal route loot continues independently.

At the end of chapter four, the story awards exactly one legendary item to
a random participating contributor, chosen from their six class-specific
legendaries (five implants and a weapon). It synchronizes with their neural signature and is permanently
bound to that character. It can be unequipped and re-equipped but never
traded. When equipped, it grants +2 hit accuracy and +2 damage against the
City Core Guardian; every build can defeat the boss without it. No earlier
awards are retroactively generated for migrated saves.

Outside combat, `?cybertrade @member <your_item_key> <their_item_key>` creates
a one-for-one trade offer with a 24-hour expiry. Both players must be active
and unpaused, and both items must be owned, distinct, unequipped, unbound, and
compatible with their recipients' classes. Check item keys in
`?cyberinventory` and pending offers with `?cybertrades`. The recipient uses
`?cyberaccept <code>` or `?cyberdecline <code>`; the sender can use
`?cybercancel <code>`. Acceptance rechecks both items and swaps them atomically
including exact shield battery charge; no equipment changes until acceptance.
Offer codes do not unlock other players' data or allow an outsider to accept.

Longer campaigns award an additional personal gear roll at each intermediate
milestone after the first, provided unearned class gear remains. XP and levels
remain uncapped. All six legendary weapons are neural-bound just like the
five implants per class, and can occupy the weapon slot without becoming tradable.

### Cosmetic Neon Champion title

Confirmed initial/server setup creates a gold **Neon Champion** role with no
permissions and no channel access overrides, and captures its ID. No role is
granted merely for setup. Every participating contributor to the actual final
boss victory earns the title, even if they did not land the last hit. It is
queued in the campaign save and delivered through the verified role if the bot
has Manage Roles and the hierarchy permits. A missing/unsafe role or absent
member leaves the title pending and retryable. The server owner cannot
receive automatic role assignments: an earned owner title is recorded without
granting a Discord role and does not block starting the next campaign. Other
queued role awards must be delivered or explicitly disabled by the owner before
rollover. No role is created automatically during combat.

Use `?cyberchampion` to check your title or, as the actual server owner,
`?cyberchampion enable` to create/verify the cosmetic role if needed and
`?cyberchampion disable` to stop future role grants without removing earned
titles. Existing saves that already finished before this update are not
retroactively awarded titles. The title grants no access, powers, currency,
or game advantage.

## Equipment catalog appendix — all 113 items

The exact keys and effects below are generated from the released equipment definitions. The shop's 17 universal items are available to every class; class items are earned through loot. Equip one per slot; effective gear bonuses are capped at +5 per skill, +4 damage and 4 ordinary guard (minimum incoming hit 1). Attributes are bounded from 0 to 5. A listed legendary is a possible story drop, not a guaranteed award to every player.

### Universal shop gear

| Item key | Name | Slot | Price (credits) | Effect |
|---|---|---|---:|---|
| `arc_baton` | Arc Baton | weapon | 12 | damage +1 |
| `neon_blade` | Neon Blade | weapon | 28 | combat +1, damage +2 |
| `padded_vest` | Padded Vest | armor | 12 | incoming damage -1 (minimum 1) |
| `mirror_coat` | Mirror Coat | armor | 28 | speed -1, incoming damage -2 (minimum 1) |
| `coil_glove` | Coil Glove | tool | 12 | tech +2 |
| `ghost_key` | Ghost Key | tool | 12 | stealth +2 |
| `med_patch` | Med Patch | tool | 12 | medicine +2 |
| `holo_badge` | Holo Badge | tool | 12 | talk +2 |
| `signal_core` | Signal Core | tool | 35 | tech +2, talk +1 |
| `focus_prism` | Focus Prism | tool | 16 | combat +1 |
| `spectral_wand` | Spectral Wand | weapon | 20 | combat +2 |
| `veil_weave` | Veil Weave | armor | 20 | stealth +1, incoming damage -1 (minimum 1) |
| `synaptic_accelerator` | Synaptic Accelerator | cyberware | 20 | reflex +2 |
| `kinetic_leg_augments` | Kinetic Leg Augments | cyberware | 20 | speed +2 |
| `neural_coprocessor` | Neural Coprocessor | cyberware | 20 | intelligence +2 |
| `reflex_dampener` | Reflex Dampener | cyberware | 20 | incoming damage -1 (minimum 1) |
| `pulse_shield` | Pulse Shield | armor | 22 | incoming damage -2 (minimum 1); 3 rechargeable charges |

### Solo — earned equipment

| Item key | Name | Slot | Rarity | Effect |
|---|---|---|---|---|
| `solo_streetline_baton` | Streetline Baton | weapon | Common | speed +1, damage +1 |
| `solo_bulwark_mesh` | Bulwark Mesh | armor | Common | speed -1, incoming damage -2 (minimum 1) |
| `solo_breacher_sensor` | Breacher Sensor | tool | Common | combat +1, tech +1 |
| `solo_quickstep_weave` | Quickstep Weave | armor | Common | speed +1, incoming damage -1 (minimum 1) |
| `solo_impact_knuckles` | Impact Knuckles | weapon | Common | combat +1, damage +1 |
| `solo_ironheart_frame` | Ironheart Frame | cyberware | Uncommon | reflex +1, incoming damage -1 (minimum 1) |
| `solo_glare_edge` | Glare Edge | weapon | Uncommon | combat +2, damage +1 |
| `solo_watchtower_plating` | Watchtower Plating | armor | Uncommon | speed -2, incoming damage -3 (minimum 1) |
| `solo_vanguard_prism` | Vanguard Prism | tool | Rare | combat +2, reflex +1 |
| `solo_meteor_edge` | Meteor Edge | weapon | Rare | speed -1, damage +3 |
| `solo_aegis_marrow` | Aegis Marrow | cyberware | Legendary (bonded) | reflex +2, incoming damage -2 (minimum 1) |
| `solo_redline_spine` | Redline Spine | cyberware | Legendary (bonded) | speed +3, damage +1 |
| `solo_thunder_heart` | Thunder Heart | cyberware | Legendary (bonded) | combat +2, damage +2 |
| `solo_sentinel_cortex` | Sentinel Cortex | cyberware | Legendary (bonded) | combat +2, intelligence +2, incoming damage -1 (minimum 1) |
| `solo_last_stand_lattice` | Last Stand Lattice | cyberware | Legendary (bonded) | reflex +2, damage +1, incoming damage -1 (minimum 1) |
| `solo_dawncleaver` | Dawncleaver | weapon | Legendary (bonded) | combat +2, reflex +1, damage +3 |

### Netrunner — earned equipment

| Item key | Name | Slot | Rarity | Effect |
|---|---|---|---|---|
| `netrunner_patch_cord` | Patch Cord | tool | Common | tech +2 |
| `netrunner_circuit_needle` | Circuit Needle | weapon | Common | combat +1, tech +1 |
| `netrunner_packet_veil` | Packet Veil | armor | Common | stealth +1, incoming damage -1 (minimum 1) |
| `netrunner_syntax_lens` | Syntax Lens | tool | Common | tech +1, intelligence +1 |
| `netrunner_latency_chip` | Latency Chip | cyberware | Common | speed +2 |
| `netrunner_ghost_protocol` | Ghost Protocol | tool | Uncommon | tech +2, stealth +1 |
| `netrunner_proxy_lance` | Proxy Lance | weapon | Uncommon | combat +2, reflex +1 |
| `netrunner_firewall_mantle` | Firewall Mantle | armor | Uncommon | tech +1, speed -1, incoming damage -2 (minimum 1) |
| `netrunner_quantum_decoder` | Quantum Decoder | tool | Rare | tech +3, intelligence +1 |
| `netrunner_signal_breaker` | Signal Breaker | weapon | Rare | combat +1, tech +1, damage +2 |
| `netrunner_null_cathedral` | Null Cathedral | cyberware | Legendary (bonded) | tech +3, intelligence +2, incoming damage -1 (minimum 1) |
| `netrunner_zero_latency` | Zero Latency | cyberware | Legendary (bonded) | speed +2, reflex +2, damage +1 |
| `netrunner_dream_router` | Dream Router | cyberware | Legendary (bonded) | tech +2, stealth +2, intelligence +2 |
| `netrunner_black_ice_heart` | Black ICE Heart | cyberware | Legendary (bonded) | combat +2, damage +1, incoming damage -1 (minimum 1) |
| `netrunner_oracle_thread` | Oracle Thread | cyberware | Legendary (bonded) | tech +2, talk +2, intelligence +2 |
| `netrunner_paradox_needle` | Paradox Needle | weapon | Legendary (bonded) | combat +2, tech +2, damage +2 |

### Ghost — earned equipment

| Item key | Name | Slot | Rarity | Effect |
|---|---|---|---|---|
| `ghost_mothskin_wrap` | Mothskin Wrap | armor | Common | stealth +1, incoming damage -1 (minimum 1) |
| `ghost_silent_edge` | Silent Edge | weapon | Common | speed +1, damage +1 |
| `ghost_shade_lens` | Shade Lens | tool | Common | stealth +2 |
| `ghost_slipstream_chip` | Slipstream Chip | cyberware | Common | reflex +2 |
| `ghost_false_signal` | False Signal | tool | Common | stealth +1, talk +1 |
| `ghost_mirage_wrap` | Mirage Wrap | armor | Uncommon | stealth +2, incoming damage -1 (minimum 1) |
| `ghost_night_needle` | Night Needle | weapon | Uncommon | combat +1, damage +2 |
| `ghost_shadow_splicer` | Shadow Splicer | tool | Uncommon | stealth +2, tech +1 |
| `ghost_silhouette_frame` | Silhouette Frame | armor | Rare | stealth +2, speed +1, incoming damage -1 (minimum 1) |
| `ghost_phantom_edge` | Phantom Edge | weapon | Rare | combat +2, speed +1, damage +1 |
| `ghost_vanishing_point` | Vanishing Point | cyberware | Legendary (bonded) | stealth +3, speed +2 |
| `ghost_mothwing_nerves` | Mothwing Nerves | cyberware | Legendary (bonded) | reflex +2, speed +1, damage +1 |
| `ghost_silent_second_heart` | Silent Second Heart | cyberware | Legendary (bonded) | reflex +2, incoming damage -2 (minimum 1) |
| `ghost_nocturne_thread` | Nocturne Thread | cyberware | Legendary (bonded) | stealth +2, tech +2, intelligence +2 |
| `ghost_hush_engine` | Hush Engine | cyberware | Legendary (bonded) | combat +2, stealth +1, damage +1 |
| `ghost_eclipse_edge` | Eclipse Edge | weapon | Legendary (bonded) | combat +2, stealth +2, speed +1, damage +2 |

### Face — earned equipment

| Item key | Name | Slot | Rarity | Effect |
|---|---|---|---|---|
| `face_silverline_badge` | Silverline Badge | tool | Common | talk +2 |
| `face_diplomat_shell` | Diplomat Shell | armor | Common | talk +1, incoming damage -1 (minimum 1) |
| `face_stage_cane` | Stage Cane | weapon | Common | talk +1, damage +1 |
| `face_empathy_lens` | Empathy Lens | cyberware | Common | talk +1, intelligence +1 |
| `face_mask_of_poise` | Mask of Poise | tool | Common | talk +1, stealth +1 |
| `face_velvet_resonator` | Velvet Resonator | tool | Uncommon | talk +3 |
| `face_peacemaker_coat` | Peacemaker Coat | armor | Uncommon | talk +1, speed -1, incoming damage -2 (minimum 1) |
| `face_encore_wand` | Encore Wand | weapon | Uncommon | combat +2 |
| `face_public_trust_seal` | Public Trust Seal | tool | Rare | talk +2, medicine +2 |
| `face_curtain_call` | Curtain Call | weapon | Rare | combat +1, talk +1, damage +2 |
| `face_command_chorus` | Command Chorus | cyberware | Legendary (bonded) | talk +3, intelligence +2, incoming damage -1 (minimum 1) |
| `face_diplomats_halo` | Diplomat's Halo | cyberware | Legendary (bonded) | talk +2, medicine +2, incoming damage -1 (minimum 1) |
| `face_silver_tongue_matrix` | Silver Tongue Matrix | cyberware | Legendary (bonded) | talk +3, stealth +1, speed +2 |
| `face_encore_heart` | Encore Heart | cyberware | Legendary (bonded) | combat +2, damage +1, incoming damage -1 (minimum 1) |
| `face_echo_of_velvet` | Echo of Velvet | cyberware | Legendary (bonded) | talk +2, tech +2, reflex +2 |
| `face_curtain_sovereign` | Curtain Sovereign | weapon | Legendary (bonded) | combat +2, talk +2, damage +2 |

### Medic — earned equipment

| Item key | Name | Slot | Rarity | Effect |
|---|---|---|---|---|
| `medic_triage_scanner` | Triage Scanner | tool | Common | medicine +2 |
| `medic_clinic_shell` | Clinic Shell | armor | Common | medicine +1, incoming damage -1 (minimum 1) |
| `medic_rescue_rod` | Rescue Rod | weapon | Common | medicine +1, damage +1 |
| `medic_pulse_reader` | Pulse Reader | cyberware | Common | medicine +1, intelligence +1 |
| `medic_calm_kit` | Calm Kit | tool | Common | medicine +1, talk +1 |
| `medic_rapid_response_vest` | Rapid Response Vest | armor | Uncommon | speed +2, incoming damage -1 (minimum 1) |
| `medic_field_surgeon_lens` | Field Surgeon Lens | tool | Uncommon | medicine +3 |
| `medic_stabilizer_rod` | Stabilizer Rod | weapon | Uncommon | combat +2, reflex +1 |
| `medic_lifeline_console` | Lifeline Console | tool | Rare | medicine +2, tech +2 |
| `medic_guardian_scalpel` | Guardian Scalpel | weapon | Rare | medicine +1, speed +1, damage +2 |
| `medic_everpulse_heart` | Everpulse Heart | cyberware | Legendary (bonded) | medicine +3, incoming damage -2 (minimum 1) |
| `medic_bloomfire_lattice` | Bloomfire Lattice | cyberware | Legendary (bonded) | medicine +2, talk +2, incoming damage -1 (minimum 1) |
| `medic_emergency_synapse` | Emergency Synapse | cyberware | Legendary (bonded) | medicine +2, speed +3, reflex +1 |
| `medic_guardian_bloodline` | Guardian Bloodline | cyberware | Legendary (bonded) | combat +2, damage +1, incoming damage -1 (minimum 1) |
| `medic_mercy_cortex` | Mercy Cortex | cyberware | Legendary (bonded) | medicine +2, tech +2, intelligence +2 |
| `medic_mercy_arc` | Mercy Arc | weapon | Legendary (bonded) | combat +2, medicine +2, damage +2 |

### Tech — earned equipment

| Item key | Name | Slot | Rarity | Effect |
|---|---|---|---|---|
| `tech_relay_wrench` | Relay Wrench | tool | Common | tech +2 |
| `tech_cablebreaker_rod` | Cablebreaker Rod | weapon | Common | tech +1, damage +1 |
| `tech_workshop_shell` | Workshop Shell | armor | Common | tech +1, incoming damage -1 (minimum 1) |
| `tech_diagnostic_eye` | Diagnostic Eye | cyberware | Common | tech +1, intelligence +1 |
| `tech_repair_probe` | Repair Probe | tool | Common | tech +1, medicine +1 |
| `tech_relay_hammer` | Relay Hammer | weapon | Uncommon | speed +1, damage +2 |
| `tech_surge_mesh` | Surge Mesh | armor | Uncommon | reflex +1, incoming damage -2 (minimum 1) |
| `tech_circuit_weaver` | Circuit Weaver | tool | Uncommon | tech +3 |
| `tech_workshop_matrix` | Workshop Matrix | tool | Rare | tech +2, medicine +2 |
| `tech_overclock_rod` | Overclock Rod | weapon | Rare | combat +2, intelligence +1, damage +1 |
| `tech_foundry_cortex` | Foundry Cortex | cyberware | Legendary (bonded) | tech +3, intelligence +2, incoming damage -1 (minimum 1) |
| `tech_forgeheart_spine` | Forgeheart Spine | cyberware | Legendary (bonded) | combat +2, damage +2 |
| `tech_solderblood_lattice` | Solderblood Lattice | cyberware | Legendary (bonded) | tech +2, medicine +2, incoming damage -1 (minimum 1) |
| `tech_surgewalker_matrix` | Surgewalker Matrix | cyberware | Legendary (bonded) | speed +2, reflex +2, incoming damage -1 (minimum 1) |
| `tech_city_key` | City Key | cyberware | Legendary (bonded) | tech +2, talk +2, intelligence +2 |
| `tech_foundry_crown` | Foundry Crown | weapon | Legendary (bonded) | combat +2, tech +2, intelligence +1, damage +2 |

## Checklist for a good first campaign

1. Pick **Medium Medium**; it leaves room to learn skills and fight each chapter boss.
2. Choose different classes for party variety. Read your route and choose it before rolling.
3. Explore, successfully check a skill, then fight the final milestone boss if chasing souvenirs.
4. Inspect and equip new loot outside combat. Save medkits; use one free safehouse rest strategically each chapter.
5. Use a legendary if your character earns the chapter-four neural-bound award; it is helpful, not essential.
6. Pause rather than vanish mid-fight. Resume when back. Use journal and status to catch up.
7. After your last boss, use `?cyberchampion` and `?cybercatalog` to see title status and unlock requirements.

**Source reference:** GrimmBot campaign cog, rules engine, progression/loot/trade/tactics, dialogue, champion service, and shipped campaign documentation. Gameplay examples are illustrative and depend on rolls, chosen routes, available gear, and saved state.
