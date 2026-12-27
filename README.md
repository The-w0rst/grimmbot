# Grimmbot

[![CI](https://img.shields.io/github/actions/workflow/status/The-w0rst/grimmbot/python.yml?style=for-the-badge)](https://github.com/The-w0rst/grimmbot/actions/workflows/python.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue?style=for-the-badge)](https://www.python.org/)

Hello, puny mortals. **Curse** speaking here. This repository holds me and my fellow goons in all our chaotic glory. Clone it from [GitHub](https://github.com/The-w0rst/grimmbot) if you dare and run whichever of us you want. I'm lightweight and unpredictable, just like the others.

**Current build: v2.0.3** – official release

## Quickstart
1. Run the bootstrap script:
   ```bash
   bash <(curl -L https://raw.githubusercontent.com/The-w0rst/grimmbot/main/bootstrap.sh)
   ```
   This checks prerequisites, grabs the repo, installs dependencies and launches the installer.
2. Provide your Discord tokens and API keys when asked. They will be saved to `config/setup.env`.
   You can optionally set `ADMIN_USER_ID` in that file to receive DM alerts on
   critical errors.
3. The wizard checks dependencies and shows a masked setup summary before saving.
4. Choose the full squad, an individual bot, or exit without launching. Use Ctrl+C to stop the bots.

### API Key Notice
Provide Discord tokens for the bots you plan to run. OpenAI, Spotify, and dashboard credentials are optional.
- **Keep your keys secret.** Never commit them to public repositories.
- All API usage is governed by each provider's terms of service.
- Each bot can be given up to three `*_API_KEY_#` values and a `*_GPT_ENABLED`
  flag in `config/setup.env`. The keys are rotated automatically to avoid
  hitting rate limits.
- The author is not responsible for any API misuse, key theft, account bans, or charges incurred.

## What lurks inside

```
grimm_bot.py – Grimm the cranky skeleton (! prefix)
bloom_bot.py – Bloom the bubbly chaos (* prefix)
curse_bot.py – yours truly (? prefix)
goon_bot.py – load every cog at once
cogs/ – trivia, moderation, music and more
install.py – interactive installer with my charming narration and colorful prompts (via Colorama)
```

The installer installs the `colorama` package automatically so the prompts and
log output show up in vivid hues on any platform.

Each cog has a `COG_VERSION` for tracking updates. Check the [`docs`](docs) folder for deeper secrets.

#### To Clarify the Cogs Section

Cogs are modular command sets stored inside the `cogs/` directory. When you run
`goon_bot.py`, every file that ends with `_cog.py` is loaded automatically.
You can add or remove them at runtime using the Admin commands (`load`,
`unload`, `reload`). For guidance on writing your own, see
[`docs/creating_cogs.md`](docs/creating_cogs.md).

## Installation
This project requires **Python 3.10 or newer**. The quick way is with the bootstrap script:

```bash
bash <(curl -L https://raw.githubusercontent.com/The-w0rst/grimmbot/main/bootstrap.sh)
```

Prefer manual control? Clone the repo and run:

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
All required Python packages live in:

```
requirements/base.txt
```

This file is installed when you run:

```
install.py
```

If you use the helper:

```
setup.sh
```

script instead, it installs:

```
requirements.txt
```

which includes the base list plus the packages:

```
requests
beautifulsoup4
```

for the music cog. Install FFmpeg separately if you want to play music—see
[`docs/music_setup.md`](docs/music_setup.md) for instructions. Developers can
pull in optional linting and test tools with:

```
requirements/extra-dev.txt
```

## Updating
Pull the latest changes and reinstall dependencies at any time:

```bash
./update.sh
```

## Running the bots
Once configured, pick a personality:

```bash
python grimm_bot.py   # the cranky one
python bloom_bot.py   # the bubbly one
python curse_bot.py   # obviously the best one
python goon_bot.py    # the whole squad
```

Each bot now speaks in colorful embeds—Tiffany blue for Grimm, orange for Bloom
and deep red for Curse—making it easy to tell who's talking at a glance.

Bloom's music features require FFmpeg. Follow [`docs/music_setup.md`](docs/music_setup.md) if the `*play` command complains.

### Help commands
Use each bot's prefix followed by `help` for a quick rundown:

```bash
!help      # Grimm
*help      # Bloom
?help      # Curse
!helpall   # or *helpall or ?helpall to hear from everyone at once
!health    # or *health or ?health to view bot health
!status    # check health of all bots
```

For more details on every cog, including the GPT-powered ones, see [`docs/cogs_overview.md`](docs/cogs_overview.md).

## Testing
Install the dev dependencies and run the test suite:

```bash
pip install -r requirements/extra-dev.txt
pytest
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
load
unload
reload
listcogs
```

Add your own twisted creations under:

```
cogs/
```

and I'll happily cause mayhem with them.

### Expanding the personalities
Each bot keeps its catchphrases in lists inside the Python files. Check:

```
docs/personality_customization.md
```

for tips on adding your own quips or moving them to JSON.

Enjoy the curse.

## License

This project is licensed under the [MIT License](LICENSE).
Remember to keep all API keys secret. You are responsible for any usage costs
or violations incurred while operating the bots.


### Discord server setup (administrator only)

Customize the desired server name, roles, channel names and categories in
`config/server_template.json`, then start GoonBot.

- `!setupserver preview fresh Goon Squad`: preview the complete starter layout
  and a server rename. The server name is optional and defaults to the template.
- `!setupserver preview existing`: preview missing roles, categories, and
  channels without renaming anything.
- `!setupserver apply <code>`: apply the exact preview within five minutes,
  from the administrator who requested it.

The setup never deletes or moves an existing channel, edits existing roles,
or grants elevated permissions to new roles. A new bot-log channel is private;
an existing log channel is not changed. The bot needs Manage Channels and
Manage Roles for creation and Manage Server only for an explicitly confirmed
rename. Review the preview before applying. On failure, it reports completed
actions; a fresh preview safely resumes. Successful setup records server-specific
channel IDs in `config/guild_layouts.json` (ignored by Git).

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

The setup wizard also offers Basic, Voice/DJ, Managed Server, and explicit
Administrator invite permission presets with a feature matrix. Enter a bot's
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

The recommended install mode uses one shared OpenAI project key (or no AI at
all) under the shared limiter. GPT-4o mini is the default chat model; configure
AI_MODEL and optional persona model overrides only if your project has access.
A read-only token and intent check is optional
before launch; `python install.py --doctor --online` repeats it later.
Use `--repair` to repair dependencies or `--update` for a safe fast-forward
update of a clean checkout. The Goon supervisor bounds recovery attempts after
unexpected child crashes.

Commands use their persona prefix when the corresponding child is running;
use `~` to address Goon directly. `~health` shows the supervisor's child status.
`!squadchat` creates a short, explicit scripted scene shared between the three
bots, with an expiry and per-server cooldown, not autonomous AI chatter.
Edit the text personalities locally with `python personality_editor.py bloom`
(or grimm/curse). No Discord user can edit those files through chat.
Voice interactions are deferred; voice playback is only for authorized local media.

#### Optional managed access layout

- `!setupserver preview managed Goon Squad` previews full channel permissions,
  moves template channels into their intended categories, sets Intake first and
  configures its welcome channel. Newcomers can read Intake, Member can access
  general chat and voice, Royalty gets its own channels, and Staff and the
  configured squad can access bot logs. Administrators can bypass channel
  restrictions. Goon's existing welcome listener assigns Member to new users
  when the Members intent and role hierarchy permit it.
- `!setupserver preview managed-clean Goon Squad` also archives the unused
  default General voice channel, if present, in Bot management as
  `legacy-general`. It never deletes channels or their history.
- Both modes explicitly preview replacements of overwrites on template
  channels, and add a Staff moderation role (no Administrator) if needed.
  Staff assignment is manual; the setup never assigns privileged roles.
  Existing role permissions are not rewritten. Put Goon above the template
  roles before setup; existing members may need Member assigned manually.
  Managed setup saves recent pre-change channel overrides and role/category
  positions in ignored `config/guild_access_backups.json` for manual recovery.
- The original `fresh` and `existing` modes remain additive. Apply only the
  exact preview using `!setupserver apply <code>`.

### Optional sticker, emoji and visual branding setup

Local artwork in `assets/` is ignored by Git, so your own PNGs remain private.
The installer offers a separate opt-in prompt if artwork exists. You can also
run `.venv/Scripts/python.exe asset_setup.py` on Windows (`.venv/bin/python
asset_setup.py` on macOS/Linux) after inviting the bots and without reinstalling.
The tool previews the named target server, actual Boost Level, sticker/emoji
capacity and all proposed additions or profile replacements. It skips existing
expression names, stops at available slots and waits for you to type `APPLY`.
Avatar updates are global to the bot accounts with supplied local portraits; others are unchanged.
Server artwork uses the PNG files named for the current tier and checks the
server's actual banner and invite-background features; no assets or boosts are
purchased and no changes run automatically when boost levels change. See
`assets/README.md` for the exact filenames.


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
`new-here` channel, never an arbitrary fallback channel. The approved server
setup can also publish one optional self-selection role menu there for Goon,
Goonet or Neither. See [onboarding setup](docs/onboarding_picker.md).
Bloom grants Member once for a full squad; a single-persona install grants it
from the selected bot. No public welcome DMs are sent and Goon records member
events in private logs. Legacy person-specific Jojo scheduled chatter is not
loaded by default.

A bot with Administrator may still appear in a channel's member list even
when it does not send messages there; Discord administrators bypass channel
overrides.

The public personas share a deterministic 15% random-chatter roll per eligible
human message; at most one persona wins that spontaneous-reply roll. Keyword
responses and welcome messages are separate. Goon never participates.

Server setup also creates a non-mentionable gold **Neon Champion** role with
zero permissions. Actual final-boss contributors can earn it in the offline
campaign; nothing is granted merely by setup. Use existing-server preview to
add the role without changing existing permissions, and `?cyberchampion` to
check award status.
