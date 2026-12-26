# Goon Squad Bots | Installation Guide

Curse here. Let's get these bots running without handing your secrets to the
entire underworld.

## Get started

Install Git and Python 3.10 or newer, then open a terminal:

```bash
git clone https://github.com/The-w0rst/grimmbot.git
cd grimmbot
python install.py
```

On Windows use `py -3 install.py` if `python` is not available. On Linux and
macOS use `python3 install.py` if needed. Choose the specific review branch
you want to test when cloning using `git clone --branch BRANCH_NAME ...`.

Run `python install.py --preview` to see the wizard without installing
packages, saving keys or launching bots. The wizard handles dependency
installation: when necessary it creates a local `.venv` and installs pinned
packages without changing the system Python installation. If your distribution
does not include Python's venv module, install that module first.

## Five steps

1. **Preflight:** Check the Python version.
2. **Dependencies:** Verify or install the runtime packages.
3. **Configure:** Choose the full squad or one personality. Create separate
   bot applications at [Discord Developer Portal](https://discord.com/developers/applications).
   Enable Message Content Intent. If your bot uses member events, enable
   Server Members Intent as well. Enter only the Discord tokens required
   for the selected profile. Turn on optional OpenAI features and Spotify
   catalog lookup only if you need them.
4. **Review:** Verify the masked configuration and confirm before saving.
   Keys are never printed, and existing settings are retained until save.
5. **Launch:** Choose Grimm, Bloom, Curse, or the full squad. GoonBot launches
   the three personality processes automatically. Exit to start later.

Use `--configure-only` to save and exit without launching. Use `--no-color`
for plain terminal output.

## Fresh Discord server

Create a test server yourself and invite the configured bot applications using
the Discord Developer Portal's OAuth2 URL generator. Give the bots only the
permissions needed for the features you want; server setup needs Manage
Channels, Manage Roles, and Manage Server only for a confirmed rename.
Do not give Administrator just to make installation easier.

Once GoonBot is online, run `!setupserver preview fresh Goon Squad` as a server
administrator, inspect the exact additions and optional rename, then apply the
one-time code. For an existing server use `!setupserver preview existing`.

## Voice and resident DJ

Install FFmpeg and FFprobe separately if you want voice playback. Place audio
you are authorized to share in `localtracks/dj` and use `!dj start rotate`.
The resident DJ learns from listening preferences and does not download songs.
Spotify lookup is optional and links to playback in the Spotify client.

## Credentials and maintenance

- Keep `config/setup.env` private. It is ignored by Git and written with
  owner-only permissions on systems supporting POSIX permissions.
- Use a separate Discord token per bot and restricted OpenAI project keys.
- Never share tokens in chat, logs, screenshots, or commits. Rotate any
  credential that is accidentally exposed.
- Avoid bypassing rate limits; set provider usage alerts and applicable budgets.
- Set optional `ADMIN_USER_ID` to your numeric Discord user ID.

To start manually after using the installer-created virtual environment:

- Windows: `.venv\Scripts\python.exe goon_bot.py`
- Linux/macOS: `.venv/bin/python goon_bot.py`

Change the script name to run a single persona. Press Ctrl+C to stop.

The diagnostic script and tests are helpful local checks; a successful setup
does not prove Discord authentication or voice playback until tested with
real credentials and a test server.

### Choose permissions visibly

The wizard generates optional invite links using public application IDs
and the permission preset you select. It never changes Discord permissions
or invites a bot automatically.

| Feature | Basic | Voice | Managed | Administrator |
| --- | --- | --- | --- | --- |
| Chat, embeds, games | Yes | Yes | Yes | Yes |
| Voice / resident DJ | No | Yes | Yes | Yes |
| Server setup / rename | No | No | Yes | Yes |
| Role management / moderation | No | No | Yes | Yes |
| Bypass channel overwrites | No | No | No | Yes |

Managed is recommended for the intended fresh-server layout. Administrator
is optional and requires explicit confirmation. Discord role hierarchy,
the requesting user's own permissions, separately enabled privileged intents,
FFmpeg, and API credentials still govern the actual features. Run
`!permissions` after inviting GoonBot to see real granted permissions and intents.

### Discord connection checklist

1. Create your Discord test server. Open the [Developer Portal](https://discord.com/developers/applications)
   in your own browser, and create one application per selected bot (four for
   the full squad).
2. In each application, open **Bot** and enable **Message Content Intent**.
   Enable **Server Members Intent** if you want member joins, departures and
   member-driven features; confirm the same choice in the installer.
3. Under **Bot**, copy the private token (or reset it if you need a new one).
   Enter it only into the matching hidden installer prompt. Under **General
   Information**, copy the public Application ID for the invite-link prompt.
4. Confirm the permission preset and masked configuration. Open each printed
   URL yourself, select your test server and review the requested permissions.
5. Launch the full squad. Put the bot roles above any ordinary roles they need
   to assign, but below protected staff roles. Check `!permissions`, then use
   `!setupserver preview fresh Goon Squad` and approve the exact preview.

Usage caps are shared across all bot processes and default to conservative daily
and per-minute limits. You can change them during setup or in config/setup.env.
The USD estimate is not a provider bill. Set provider-side key limits too.

For optional account-wide anomaly monitoring, run `python install.py --monitor`
in a **separate** terminal after installation, or run usage_monitor.py --watch
with the venv Python. The monitor prompts for its own organization Admin key,
Discord alert token, and explicit owner user ID without saving those credentials
into the bots' configuration. It watches reported OpenAI Platform usage/costs,
not your ChatGPT subscription. Use --dry-run via usage_monitor.py to check
without DMing, and --pause-on-alert only if you want automatic local AI pause.
No voice recordings or transcripts are made.

### One OpenAI key and preflight checks

Choose **one shared OpenAI project key** in the installer (recommended). It
can serve Grimm, Bloom, Curse and Goon; the shared budget still applies to all
requests. Choose separate keys only for a deliberate advanced setup, or turn
AI off entirely. Discord tokens remain separate for each Discord application.
The installer can perform an optional read-only verification with Discord
before saving and launching: it checks that each credential is a bot token,
matches the supplied public application ID, and that the requested privileged
intent flags are present when Discord exposes them. No actual Discord login
or API-model test is performed. Missing checks are explicitly reported.

Use these maintenance commands from the checkout:
- `python install.py --doctor`: dependency, FFmpeg and local configuration checks.
- `python install.py --doctor --online`: optionally verify tokens and Discord intents.
- `python install.py --repair`: install/repair dependency versions without launching.
- `python install.py --update`: fast-forward a clean Git checkout and repair dependencies.
  This refuses dirty checkouts instead of overwriting changes.

A single supervisor manages Grimm, Bloom and Curse, attempts up to three bounded
backoff restarts when a child exits unexpectedly, and stops retrying if repeated
failures continue. It never restarts a child that exits successfully.
Use `~health` for supervisor status.

The standalone bots own their own familiar commands (`!`, `*`, and `?`).
Shared commands such as `!permissions` or `!setupserver` go to Goon.
Use the `~` prefix to address Goon directly if a command also exists on a persona.
`!squadchat` requests one short, scripted three-persona scene at most once per
minute in the same server. No AI calls, user dialogue retention, or autonomous
bot-to-bot conversation are needed.

To edit the personalities without changing code, use
`python personality_editor.py bloom --show`, or run the editor without
`--show` to change the AI prompt and add a quip. Overrides are stored locally
in ignored `config/personalities.local.json`; restart the relevant bot to
load updated quips. The bots remain text-based for conversation (no voice
listening, recording, or speech generation in this launch).
