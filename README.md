# Grimmbot

[![CI](https://img.shields.io/github/actions/workflow/status/The-w0rst/grimmbot/python.yml?style=for-the-badge)](https://github.com/The-w0rst/grimmbot/actions/workflows/python.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue?style=for-the-badge)](https://www.python.org/)

Hello, puny mortals. **Curse** speaking here. This repository holds me and my fellow goons in all our chaotic glory. Clone it from [GitHub](https://github.com/The-w0rst/grimmbot) if you dare and run whichever of us you want. I'm lightweight and unpredictable, just like the others.

**Installer v2.4 | Local-first play** — AI is optional, not a requirement.

## Quickstart

Install Git and Python 3.10+, then use the same setup wizard on Windows,
Linux or macOS:

```bash
git clone https://github.com/The-w0rst/grimmbot.git
cd grimmbot
python install.py --preview
python install.py
```

Use `py -3` on Windows if needed or `python3` on Linux/macOS. The preview
changes nothing. The wizard creates a local virtual environment when required,
checks dependencies, guides you through Discord applications and permission
presets, masks credentials, and waits for review before saving. Choose a
single persona or full squad; launch explicitly or exit. Use Ctrl+C to stop.
For a complete walkthrough, see [INSTALL.md](INSTALL.md).

### Local-first experiences

Discord credentials and connectivity are required, but **No AI** is the default
for new installs. OpenAI and Spotify keys are optional.

- Three independent scripted personalities: Grimm (`!`), Bloom (`*`), Curse (`?`).
- Opt-in, persistent [character bonds](docs/character_bonds.md), nine relationship branches and 27 scripted social scenes, [collectible gifts and trades](docs/scheduled-gifts.md), and
  [local server events](docs/local-server-events.md) in Discord; scene menus and
  [expanded offline trivia](docs/trivia.md) are optional.
- [Neon Goon City campaign](docs/gameplay-README.md): scripted narration,
  gear, companion favors and trusted-bond bonuses, 15 optional side encounters, loot, private
  story clues and campaign Hall of Heroes. Use `?cyberhelp` to view commands,
  or `?cyberstatus` for contextual player-bound buttons and private inventory.
- Goon (`~`) supervises the full squad and provides private administration;
  safe layout preview, optional role onboarding, health checks, private
  warning summaries and cleanup.

### API key notice

- Enter Discord tokens only into the matching hidden installer prompts. Never
  share or commit credentials; rotate any exposed token or key.
- If enabling AI, one restricted OpenAI project key is recommended. Separate
  persona keys are supported for existing/advanced configurations; the shared
  installation-wide limiter still applies. Keys do not bypass rate limits.
- OpenAI, Spotify and external dashboard integrations are optional; no local
  feature requires their credentials. See the AI cost and safety section below.

## What lurks inside

```
grimm_bot.py – Grimm the cranky skeleton (! prefix)
bloom_bot.py – Bloom the bubbly chaos (* prefix)
curse_bot.py – yours truly (? prefix)
goon_bot.py – private administrative hub and personality supervisor (~ prefix)
cogs/ – trivia, moderation, music and more
install.py – interactive setup, read-only preview, repair, doctor and safe update
```

The installer installs the `colorama` package automatically so the prompts and
log output show up in vivid hues on any platform.

Check the [`docs`](docs) folder for deeper secrets.

#### To Clarify the Cogs Section

Cogs are modular command sets stored inside `cogs/`. Goon supervises the three
character processes and loads only approved administrative cogs. Each persona
loads its own command set. The bot application owner can manage allowed Goon
administrative cogs in private Bot Logs using the Admin commands (`load`,
`unload`, `reload`). For guidance on writing your own, see
[`docs/creating_cogs.md`](docs/creating_cogs.md).

## Installation
This project requires **Python 3.10 or newer**. Clone the repository using
the Quickstart above, review the setup wizard, then run:

```bash
python install.py
```

I'll ask for every token with bright prompts and set up:

```
config/setup.env
```

See `INSTALL.md` for a detailed walkthrough. If you're experimenting, create a test Discord server and generate bot tokens at <https://discord.com/developers>. Use those tokens in:

```
config/setup.env
```

before launching a bot. A full list of variables is documented in `config/README.md`.

For automated setups (CI, Docker, etc.) you can create the environment file from
existing variables with:

```bash
python generate_env.py
```

### Dependencies

Runtime dependencies are listed in `requirements/base.txt` (including the
Discord.py 2.7.1 encrypted DAVE voice, PyNaCl, davey, and Socket.IO client extras). The top-level `requirements.txt` references this same manifest. `install.py` checks package versions, transitive dependencies, and real imports before launching; it checks and installs them in the local
virtual environment when required. `setup.sh` and `configure.py` use the same
masked setup wizard; `configure.py` saves without launching. FFmpeg/FFprobe are external executables and
are optional for authorized local audio playback; see
[voice setup](docs/music_setup.md). Developers can install the test/lint
extras from `requirements/extra-dev.txt`.

## Updating

Stop the bots first and privately back up local state. Run from the clean Git
checkout with the same virtual environment Python used for installation:

```bash
python install.py --update-preview
python install.py --update --backup-before-update
python install.py --repair  # also run once when upgrading from older installers
```

On Windows use `.venv\Scripts\python.exe install.py --update` if needed; on
Linux/macOS use `.venv/bin/python install.py --update` or `bash update.sh`.
The read-only preview reviews the configured upstream. The updater only fast-forwards
a clean checkout while the bot locks are free, then runs the freshly downloaded
installer in repair mode. The optional backup flag replaces one verified private
local recovery bundle before pulling; see [local recovery](docs/recovery.md). A
dirty or divergent checkout is refused. It never reconfigures credentials,
changes Discord permissions, runs cleanup, resets progress or restarts the
bots. Start them explicitly and review an optional setup preview after updating.

## Running the bots
Once configured, choose the selected profile in the installer launch menu.
For a manual full-squad launch, keep the terminal visible (do not start each
character separately as well):

```powershell
# Windows, from the repository folder
.\.venv\Scripts\python.exe goon_bot.py
```

On Linux/macOS use `.venv/bin/python goon_bot.py`. Substitute `grimm_bot.py`,
`bloom_bot.py`, or `curse_bot.py` if intentionally running one character.
If you used an already active virtual environment instead of `.venv`, use
that verified interpreter. Press Ctrl+C once and allow [graceful shutdown](docs/shutdown.md) to complete;
the supervisor requests a cooperative stop from its owned children before escalating.

Each bot now speaks in colorful embeds—Tiffany blue for Grimm, orange for Bloom
and deep red for Curse—making it easy to tell who's talking at a glance.

Bloom's local voice playback requires FFmpeg and FFprobe. Follow [`docs/music_setup.md`](docs/music_setup.md) if the `*play` command complains.

### Help commands
Use each bot's prefix followed by `help` for a quick rundown:

```bash
!help      # Grimm
*help      # Bloom
?help      # Curse
!helpall   # or *helpall or ?helpall to hear from everyone at once
!health    # or *health or ?health to view bot health
!status    # check Grimm's own connection status
~health    # squad health; private Bot Logs
~intents   # feature-specific Gateway intent prerequisites; private Bot Logs
~serverwarnings  # private warning overview
```

The [current command reference](command.txt) is generated from all four offline startup catalogs using `python tools/generate_command_reference.py`; CI verifies it against the actual registrations. In Discord, `!help-admin`, `*help-admin`, `?help-admin` and `~help-admin` list restricted commands with their required access; Goon uses private Bot Logs, including `~help` and `~permissions`.

The [Neon Goon City player handbook](docs/gameplay-README.md) explains all campaign commands, six classes, gear, initiative, dice, trading, difficulty and length. Curse narrates without API keys; AI narration is optional. Players can opt in to private, companion-attributed story clues via `?cyberwhispers on`; no public fallback when DMs are closed. See [private story whispers](docs/campaign_whispers.md). The actual server owner can privately DM Curse `?cybercheat` for a no-ID owner-only testing menu (the legacy ID-targeted `?cybertest` remains available), then explicitly enable private CHEAT MODE and one-fight difficulty overrides, owner gear grants, HP/shield restore, XP and credits on a testing campaign, or [finish a boss](docs/campaign_boss_finish.md) with twenty randomized comedic defeats and normal victory rewards. Public invocations do not execute; the cheat marker and audit remain private. Ordinary trophies and Champion awards remain functional. See [campaign rules](docs/cyberpunk_adventure.md) for all test controls. The [pinned welcome](docs/campaign-welcome.md) and [Neon Hall of Heroes](docs/campaign_hall.md) keep play easy to start and preserve the public chronicle and finale rankings.

For details on the modules, see [`docs/cogs_overview.md`](docs/cogs_overview.md).
The [release validation checklist](docs/release-validation.md) separates offline checks from live Discord verification.

## Testing
Install the dev dependencies and run the test suite:

```bash
python -m pip install -r requirements.txt -r requirements/extra-dev.txt
python -m pip check
python tools/generate_command_reference.py --check
python -m pytest
```

## Simple logging
Use the helper in `src/logger.py` to print timestamped messages:

```python
from src.logger import log_message

log_message("Bot starting up")
```
The console output is colorized when `colorama` is available (installed
automatically by `install.py`). Log files are still plain text.

## Developing your own chaos
Peek at:

```
goon_bot.py
```

for a modular design. Load or unload cogs on the fly with the Admin commands:

```
~load <allowed-cog>
~unload <allowed-cog>
~reload <allowed-cog>
~listcogs
```

Add your own twisted creations under:

```
cogs/
```

and add them to the explicit persona or administrator allowlist in
`src/command_routing.py`; arbitrary files are not auto-loaded.

### Expanding the personalities
Use `personality_editor.py` to keep custom dialogue in an ignored local
override without editing stock source. See:

```
docs/personality_customization.md
```

for tips on adding your own quips or moving them to JSON.

Enjoy the curse.

## License

This project is licensed under the [MIT License](LICENSE).
Remember to keep all API keys secret. You are responsible for any usage costs
or violations incurred while operating the bots.


### Optional Discord server setup (server administrator only)

The installer and updater configure code and local credentials; they never
automatically change a Discord server's roles, channels or messages. Customize
the desired layout in `config/server_template.json`, start Goon, then preview
in private Bot Logs (or bootstrap setup when it does not yet exist).

- `~setupserver preview fresh Goon Squad` previews the fresh gated starter layout.
- `~setupserver preview existing` adds missing template elements and previews
  distinct Newcomer gate changes. A public channel's @everyone view denial is
  proposed only when complete roster verification proves no existing readable
  human loses view. Unsafe changes are blocked; private Staff/Royalty access
  is never widened by the gate. Existing mode does not rename the server.
  The preview also shows default topics on newly created or existing blank text
  channels and any needed Gooning age restriction (18+); existing customized
  topics are preserved. Voice-channel purposes appear in related text topics;
  Bot Logs has no default topic.
  The preview includes safe, manageable Goons/Goonets position corrections and
  supported @everyone baseline normalization if needed; no unreviewed changes.
- `~setupserver preview managed Goon Squad` previews the full managed layout,
  channel permissions and optional gated onboarding.
- For an existing server, supply its current name explicitly in managed mode
  to avoid a rename, and review proposed access changes before applying.
- `~setupserver apply <code>` applies the reviewed exact preview within five
  minutes, by the administrator who requested it.

Normal managed setup needs Manage Channels and Manage Roles (plus Manage
Server for welcome-channel configuration or a rename, and specific moderation
flags if creating Staff). Bot Administrator is **not required**. Hierarchy and
channel overwrites still limit the actual actions. On partial failure, inspect
the completed actions and preview again. Server-specific channel IDs are
stored in ignored `config/guild_layouts.json`.

### Resident DJ (optional)

The unified GoonBot now has an opt-in DJ that learns per-server preferences.
Supply audio that you are authorized to share in `localtracks/dj/`, and install
FFmpeg and FFprobe. There is no automatic download of songs.

- `!dj start rotate` cycles through Grimm, Bloom and Curse as announcers; use a
  specific name instead of rotate for one persona. A server manager must start it.
- `!dj like` and `!dj dislike` let listeners vote once per track.
- `!dj skip` records a skip and advances; `!dj stop` ends the session.
- `!dj history` displays the recent local track history.

Recommendations favor liked and frequently selected tracks while exploring new
ones and avoiding recent repeats. Each server's aggregate ratings and history
persist locally in `config/dj_preferences.json`; individual listener IDs are not
saved. The DJ stops when nobody remains in the voice channel.

Bloom's Spotify discovery and Listen Along mode requires no local music files:
- `*spotify <song or artist>` opens a Spotify search or optional catalog result.
- `*spotify playlist <name or mood>` and `*spotify recommend <mood>` suggest playlist searches.
- `*spotify <Spotify track or playlist URL>` shares the link.
- `*listenalong` explains Discord's official Spotify connection and shared listening invites.

Spotify app credentials are optional for richer track metadata, not required for
search links or Listen Along. Friends joining Listen Along need Spotify Premium.
Each listener plays through their own Spotify client; Bloom does not relay music
into Discord voice, download tracks, or store Spotify media. Authorized local
audio playback remains optional and separate.


### Preview the installation wizard

Run `python install.py --preview` for a read-only demo, or `python install.py`
to configure the bots. Use `--configure-only` to save without launching, or
`--no-color` for plain output. The installer prepares an isolated virtual
environment if the pinned dependencies are missing, hides tokens, allows
a single-persona or full-squad setup, and skips optional integrations unless
you enable them. Existing settings are retained until you confirm the
masked review. To start manually from the environment on Windows, use
`.venv\Scripts\python.exe goon_bot.py`; on Linux/macOS use
`.venv/bin/python goon_bot.py`.

The setup wizard offers Basic, Voice/DJ, Managed Server with Voice, explicitly
confirmed Administrator, and option 5 Managed Text (no voice permissions)
with a feature matrix. Managed is sufficient for ordinary setup and onboarding. Enter a bot's
public application ID to get an invite link for that choice. Check the actual
granted permissions with `!permissions` once GoonBot is in Discord.

### AI cost guardrails and optional independent watchdog

Every AI request must pass the installation-wide persistent limiter before
calling OpenAI. It enforces per-user, per-server, per-key, and shared daily
request/token caps, does not automatically retry chargeable requests, and
stores counts and key fingerprints rather than secrets or prompt text.

Default limits are 3 requests/minute per user, 10 per server/key, 100 per UTC
day across the installation, 25,000 global tokens and 15,000 per server.
An additional estimated $1/day cap at a configurable assumed maximum of
$50 per million tokens makes the effective default global allowance 20,000
tokens. This is a conservative local estimate, **not a provider invoice or
guaranteed dollar limit**. Provider pricing, reporting, and usage outside this
installation may differ. Set project/key spending limits and alerts directly
in the OpenAI Platform as well.

Managers can run `!aiusage`. The bot application owner may pause all new AI
requests with `!aipause` and explicitly resume with `!airesume`; regular bot
commands keep working. Local high-usage warnings go privately to the affected
guild owner, and global warnings to the installation's configured ADMIN_USER_ID.

For organization-wide OpenAI API monitoring, run `python install.py --monitor`
in a separate terminal (or `.venv/bin/python usage_monitor.py --watch`;
Windows: `.venv\Scripts\python.exe usage_monitor.py --watch`). Enter the
organization Admin key and the explicit account owner's Discord alert recipient
and bot token in that separate process. They are not saved into setup.env.
Alternatively supply the monitor-specific environment variables
`OPENAI_MONITOR_ADMIN_KEY`, `DISCORD_MONITOR_TOKEN`, and
`DISCORD_MONITOR_OWNER_ID` only to that process. Never share an organization
Admin key with Discord bot processes. The watchdog checks reported organization
text generation usage and costs, compares to recent historical patterns, and
privately alerts about unusual use. Use `--dry-run` to see findings without
sending DMs, `--watch` for periodic checks and optional `--pause-on-alert` to
pause new local AI calls. It does not revoke keys, alter account settings, or
claim to prove key theft. Reports can lag and do not include ChatGPT subscription
usage. Review [OpenAI usage](https://platform.openai.com/usage) and revoke
compromised keys in the Platform if necessary.

Security defaults: AI outputs are text-only, no tools or shell execution;
arbitrary external URL fetching is disabled (owner-only allowlisted HTTPS JSON
requests are opt-in); image editing accepts Discord-hosted attachment URLs with
size limits. Manual music and DJ playback use authorized local audio only.
No voice recording/transcription is implemented, and edit/delete logs keep
event metadata rather than message bodies. Playful roles continue to work but
cannot carry privileged permissions.

### First-run reliability and personality maintenance

New installs default to No AI. When enabling AI, the recommended credential
mode uses one shared OpenAI project key under the shared limiter. GPT-4o mini is the default chat model; configure
AI_MODEL and optional persona model overrides only if your project has access.
A read-only token and intent check is optional
before launch; `python install.py --doctor --online` repeats it later.
Use `--repair` to repair dependencies or `--update` for a safe fast-forward
update of a clean checkout. The Goon supervisor bounds recovery attempts after
unexpected child crashes. OS-backed per-persona installation locks prevent duplicate launches.

Commands use their persona prefix when the corresponding child is running;
use `~` to address Goon directly. `~health` and `~allhealth` in private Bot Logs show the supervisor's child status, connection readiness, latency, loaded cogs, aggregate errors and resource observations. Missing observations are unavailable, not healthy.
`!squadchat` in Bot Playground requests one of six curated three-persona scenes, with a 30-second expiry, one-minute server cooldown and ordered delivery after each prior message succeeds. No autonomous AI chatter.
Edit the text personalities locally with `python personality_editor.py bloom`
(or grimm/curse). No Discord user can edit those files through chat.
Voice interactions are deferred; voice playback is only for authorized local media.

#### Optional managed access layout and Newcomer gate

- `~setupserver preview managed <server name>` previews managed role-based
  access, moving template channels and configuring Intake/New Here.
  Safely confirmed onboarding gives newcomers the low-access Newcomer role
  and only read access to New Here. Self-selecting Goons or Goonets grants
  that ordinary access role directly, not a separate Member role. The picker
  verifies the new role before removing Newcomer, the other access role or
  legacy Member. Neither keeps an arrival-only user in New Here and preserves
  established users' access. No gender is inferred.
- Existing legacy Member holders retain access until they select Goons/Goonets.
  Review explicitly previewed channel overwrite changes; unsafe migration
  is blocked, private Staff/Royalty access is never widened, and setup does
  not mass-reset roles. Safe normalization previews only manageable,
  permissionless Goons/Goonets moved beneath Goon, Staff and any legacy Member
  role, and above Newcomer; unrelated roles retain their relative order. It can
  also preview removal of @everyone Create Guild Expressions, Mention Everyone
  and Create Events permissions; other bits are preserved. Confirmed corrections
  are applied by Goon after local backups, and unsafe elevated or unmanageable
  roles block setup instead of being silently changed. If setup cannot safely
  enforce the gate, resolve the reported blockers. Administrators can
  bypass channel overwrites by Discord design, which is why bot Administrator
  is unnecessary and not recommended for normal setup.
- The thirty personality cosmetic roles are zero-permission, non-privileged
  titles. Staff is a separately trusted moderation role, assigned manually.
  Place bot roles above ordinary roles they need to manage, not indiscriminately
  above all protected roles.
- `~setupserver preview managed-clean <server name>` additionally previews
  archiving the unused default General voice channel if present. This is an
  access/layout operation, not message deletion. Setup's confirmed access/role
  normalization keeps the latest local pre-change backup per server in ignored `config/guild_access_backups.json`.
- Review and apply only an exact `~setupserver apply <code>` preview. Installation,
  routine restart and upgrade do not perform either access or history cleanup.

#### Separate, destructive post-test cleanup (server owner only)

In private Bot Logs, `~cleanupserver preview` previews eligible chat history
for deletion; `~cleanupserver preview campaign` also previews an archived
campaign-save reset. `~cleanupserver preview campaign-only` limits cleanup and save reset to the completed campaign channel.
`~cleanupserver preview hard-reset` also includes Hall of Heroes and old Bot Logs,
clears eligible test chat, and resets campaign saves after a full successful pass.
New Here is entirely protected in hard-reset mode. Only the server owner may apply the exact five-minute
token using `~cleanupserver apply <code>`. Chat deletions are permanent;
campaign saves selected for reset replace their private rolling recovery snapshots. Active onboarding
and reaction-role signup posts, pinned posts and other protected messages are
excluded; Bot Logs and Hall of Heroes are excluded except in hard-reset mode.
Roles, members, channels, artwork, shared collectibles, general XP and private
moderation records remain. Hard reset leaves a fresh report in Bot Logs with
elapsed time and messages per second. Hard reset previews all eligible history
up to a fixed cutoff and processes it internally in safe batches under one confirmation.
An incomplete hard-reset preview issues no code. Ordinary cleanup keeps bounded passes.
Fresh history pages recheck the approved IDs, and a single
live progress message shows counts before a separate final report. Failed,
incomplete or stale cleanup cannot reset campaign saves. This is never
automatic. See [cleanup safeguards](docs/admin_commands.md).

### Optional sticker, emoji and visual branding setup

The reviewed Goon Squad artwork ships with GitHub: 46 expression PNGs (emoji
and sticker source), four bot portraits, level-specific server icons, invite
splash and the approved Level 2/3 banners. A fresh install needs no separate
asset download. Your own custom images in `assets/stickers/`, `assets/avatars/`
and `assets/server/` remain local and ignored; choose overrides explicitly.
The installer offers a separate opt-in visual setup after inviting the bots,
or run `.venv/Scripts/python.exe asset_setup.py` on Windows
(`.venv/bin/python asset_setup.py` on macOS/Linux).
The tool checks actual Create Expressions and Manage Server permissions on Goon,
Boost Level, sticker/emoji capacity and all selected profile replacements.
Existing names are skipped; missing permissions or slots are explained.
Use the optional Goon visual-setup invite for Create Expressions if needed;
Administrator is not required. Confirm the exact preview with `APPLY`; stale
previews are rejected. Global avatar changes affect the configured bot accounts.
No assets or boosts are purchased, and no server artwork changes automatically
when boost levels change. See [visual setup](assets/README.md).


### Goon is the private control hub

Goon loads only administrative cogs. Use `~health`, `!permissions`,
`!setupserver`, moderation, role management and AI budget commands as a server
administrator in `#bot-logs`. If setup has not created a private logs channel
yet, an administrator may run only the setup command to bootstrap it. Goon never
stands in for a missing character or issues public personality messages.
An administrator can use `~reactrole #channel @role <signup text>` in
`#bot-logs` to post a reaction-role signup in a member-visible text channel.
Members can add or remove the checkmark reaction to add or remove the cosmetic
role. Signups are retained across restarts. Protected roles, elevated
permissions, and roles that unlock private channels are rejected.

The public character bots own their cogs and existing command prefixes continue
to route to one appropriate bot (for example `!dj` or `*dj` routes to Bloom).
The three persona bots post a short startup hello only in the configured
`bot-playground` channel, and greet genuine newcomers in the configured
`new-here` channel, never an arbitrary fallback channel. The approved server setup can publish the optional gated onboarding
menu there. Newcomer arrivals see only New Here in a correctly configured
gate; their Goons/Goonets selection directly grants ordinary access and
removes Newcomer only after the grant is verified. New arrivals receive no
separate Member role. Existing legacy Member access remains until a verified
replacement choice, and Neither preserves existing access. See
[onboarding setup](docs/onboarding_picker.md). Member-driven features require
the relevant Members Intent and safe bot hierarchy; single-persona installs
do not provide Goon's role picker or server management. No public welcome DMs
are sent and Goon records member events in private logs. Legacy person-specific Jojo scheduled chatter is not
loaded by default.

A bot with Administrator may still appear in a channel's member list even
when it does not send messages there; Discord administrators bypass channel
overrides.

The public personas share a deterministic 15% random-chatter roll per eligible
human message; at most one persona wins that roll. Passive keyword/cursed and random chatter share a durable two-minute per-server cooldown across the three personas. Explicit commands and welcome messages are separate. Goon never participates.

Server setup also creates a non-mentionable gold **Neon Champion** role with
zero permissions. Actual final-boss contributors can earn it in the offline
campaign; nothing is granted merely by setup. Use existing-server preview to
add the role without changing existing permissions, and `?cyberchampion` to
check award status.

### Local storage

The configured campaign channel keeps one active save and one rolling recovery save; the Hall keeps public rankings in Discord. Use `python install.py --storage` for local size and integrity checks or `--backup`, `--restore-preview` and `--restore` for the one optional local installation recovery bundle. See [storage policy](docs/storage-policy.md) and [local recovery](docs/recovery.md).
