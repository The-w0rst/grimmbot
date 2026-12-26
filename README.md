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

Spotify catalog search is separate and optional: supply Spotify client credentials
during installation to use `!spotify <search>`; otherwise share a Spotify track
link directly. Spotify results link to the Spotify client for listening; the
bot does not relay Spotify audio into Discord.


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
