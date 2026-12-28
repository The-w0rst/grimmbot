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

   Open `config/setup.env` and fill in only the Discord tokens for the selected
   bots. Protect the file from other users (owner-only permissions where
   supported). Local play needs no AI key: the example uses `AI_KEY_MODE=off`
   and disabled persona GPT switches. For optional AI, set `AI_KEY_MODE=shared`,
   enter one restricted `OPENAI_API_KEY`, and enable only the desired
   `*_GPT_ENABLED` switches. `legacy` supports separate keys. A Socket.IO
   endpoint and Spotify metadata lookup are optional.

3. For automated environments you can generate the file from existing shell
   variables:

   ```bash
   python generate_env.py
   ```

   Explicitly provided template variables override existing values. If a
   variable is absent, the existing value or fresh template default is retained;
   unknown existing settings are also preserved. The helper writes atomically,
   masks credentials by never displaying them, and uses owner-only POSIX file
   permissions. It never launches bots or changes Discord. For a new generated
   setup, explicitly supply `AI_KEY_MODE` and persona GPT flags if enabling AI.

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
| `AI_KEY_MODE` | `off` (new-install default), `shared` (one OpenAI key), or `legacy` (separate credentials) |
| `OPENAI_API_KEY` | Shared OpenAI key, only used in an enabled key mode |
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
- `character_bonds.sqlite3` – explicitly opted-in local relationship progression, branch IDs and scene completion flags.
- `runtime-*.lock`, `runtime-*.local.json` and temporary snapshot files – local process locks and aggregate, recent health samples; no user content or credentials.
- `local_events.sqlite3` – optional API-free event schedule and scores.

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

### Rolling recovery and size

The campaign database retains one full recovery snapshot per campaign channel, plus compact lifecycle/ranking metadata. See [storage policy](../docs/storage-policy.md). The setup-access backup keeps the latest pre-change record per server. Use `python install.py --storage` for a read-only size and integrity report; no credentials or save contents are printed.
