# Configuration Guide

Listen up, I'm **Curse**. Every bot sniffs out its tokens and API keys from one
file: `config/setup.env`. Keep it tidy and your secrets stay safe. Grab updates
at https://github.com/The-w0rst/grimmbot

## Creating `setup.env`

1. The easiest way is to run the interactive installer:

   ```bash
   python install.py
   ```
   It creates `config/setup.env` and walks you through each value with colorful prompts.

2. Prefer manual setup? Copy the template file:

   ```bash
   cp config/env_template.env config/setup.env
   ```

   Open `config/setup.env` and fill in all the tokens and keys. Sections are grouped by bot
(Grimm, Bloom, Curse) and shared settings. Add `OPENAI_API_KEY` for ChatGPT
features or `SOCKET_SERVER_URL` if you want status reporting.

3. For automated environments you can generate the file from existing shell
   variables:

   ```bash
   python generate_env.py
   ```

   Each entry in the template is filled with the matching environment variable.

### Environment variables

| Variable | Description |
| --- | --- |
| `GRIMM_DISCORD_TOKEN` | Discord bot token for Grimm |
| `GRIMM_API_KEY_1`-`GRIMM_API_KEY_3` | OpenAI keys used by Grimm |
| `GRIMM_GPT_ENABLED` | Toggle Grimm's ChatGPT commands |
| `SOCKET_SERVER_URL` | Optional Socket.IO status endpoint |
| `BLOOM_DISCORD_TOKEN` | Discord bot token for Bloom |
| `BLOOM_API_KEY_1`-`BLOOM_API_KEY_3` | OpenAI keys used by Bloom |
| `BLOOM_GPT_ENABLED` | Toggle Bloom's ChatGPT commands |
| `CURSE_DISCORD_TOKEN` | Discord bot token for Curse |
| `CURSE_API_KEY_1`-`CURSE_API_KEY_3` | OpenAI keys used by Curse |
| `CURSE_GPT_ENABLED` | Toggle Curse's ChatGPT commands |
| `DISCORD_TOKEN` | Token for the unified GoonBot |
| `OPENAI_API_KEY` | Enables GPT-based commands |
| `SPOTIFY_CLIENT_ID` | Client ID for Spotify API searches |
| `SPOTIFY_CLIENT_SECRET` | Client secret for Spotify API searches |
| `ADMIN_USER_ID` | Discord user ID to DM on critical errors |

3. Save the file. Any bot you run will read these values automatically.

Bots load related API keys in a single call using `get_env_vars` from
`config.settings` for cleaner code.

Do **not** commit `setup.env` to git. Keep it private.

Refer to [`../INSTALL.md`](../INSTALL.md) for instructions on installing the
required Python packages.

### Private server data

These files are created locally and must never be committed or shared publicly:

- `guild_data.sqlite3` – per-server XP and tags, including Discord member IDs.
- `custom_commands.local.json` – per-server admin-defined commands.
- `tags.legacy-*.local.json` – retained copies of old, globally scoped tags.
- `nickname_effects.sqlite3` – reversible temporary nickname and role effects.
- `judge_cases.sqlite3` – private pending cases and participant statements.
- `durable_events.sqlite3` – scheduled reminders and Starboard repost state.
- `moderation_warnings.sqlite3` – server-specific moderation warning history.
- `gift_schedule.sqlite3` – restart-safe gift and daily curse schedules.

SQLite write-ahead logs, shared-memory files, and journals are private too.
Never commit or upload them. Keep the original ignored `curse_effects.json`
when upgrading: it contains existing undo records that may be needed to
restore a member's name. Public source updates do not publish new song
content; supply any authorized local text assets separately.

Back up these files with the bot stopped if you are moving installations.
Public source updates do not replace them.

**Upgrading from the old tracked JSON files:** Before pulling, privately back
up any non-empty `config/tags.json` or `config/custom_commands.json`. The
old empty repository placeholders have been removed. If Git refuses to update
because one is locally changed, keep a verified private copy outside the
checkout before resolving it; restore the backup to its original filename
after updating, while bots are stopped. Curse copies an existing legacy
custom-command map into the ignored `custom_commands.local.json` if no
private copy exists. Existing guild-specific commands remain available. Old
global tags have no reliable server ownership. Their original bytes are
archived locally (with the original file left intact if present), and they
are **not** automatically shared with any server. Review the archive privately
and recreate each tag in its intended guild using `?tag save`. Previously
in-memory XP had no persistent state to migrate; new XP persists separately
for every server.
