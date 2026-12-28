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
   cp -n config/env_template.env config/setup.env
   ```

   Windows PowerShell: `if (-not (Test-Path config/setup.env)) { Copy-Item config/env_template.env config/setup.env }`.
   Do not overwrite an existing configured file.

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
| `ADMIN_USER_ID` | Your Discord account's user ID for authorized alerts (not a server ID) |
| `INSTALL_PROFILE` | The installer saves Full squad, Grimm only, Bloom only, or Curse only; existing credentials remain private |
| `DISCORD_PERMISSION_PRESET` | Saved invitation preset: basic, voice, managed, managed_text, or administrator (separate confirmation) |
| `GRIMM_APPLICATION_ID` | Public Grimm application ID for the invite URL |
| `BLOOM_APPLICATION_ID` | Public Bloom application ID for the invite URL |
| `CURSE_APPLICATION_ID` | Public Curse application ID for the invite URL |
| `GOON_APPLICATION_ID` | Public Goon application ID for the invite URL |
| `GRIMM_MEMBERS_INTENT` | Match Grimm's Developer Portal Server Members Intent |
| `BLOOM_MEMBERS_INTENT` | Match Bloom's Server Members Intent |
| `CURSE_MEMBERS_INTENT` | Match Curse's Server Members Intent |
| `GOON_MEMBERS_INTENT` | Match Goon's Server Members Intent (needed for newcomer roster verification) |
| `CURSE_PRESENCES_INTENT` | Optional online-member scenes; default false; also requires Curse Members Intent |
| `AI_MODEL` | Optional OpenAI text model |
| `AI_DAILY_REQUESTS` | Shared UTC daily request cap (100 by default) |
| `AI_DAILY_TOKENS` | Shared UTC daily token cap (25,000) |
| `AI_GUILD_DAILY_TOKENS` | Per-server daily token cap (15,000) |
| `AI_KEY_DAILY_TOKENS` | Per-key daily token cap (25,000) |
| `AI_USER_MINUTE` | Requests per user per minute (3) |
| `AI_GUILD_MINUTE` | Requests per server per minute (10) |
| `AI_KEY_MINUTE` | Requests per key per minute (10) |
| `AI_MAX_PROMPT_BYTES` | Maximum request text size (12,000 bytes) |
| `AI_MAX_OUTPUT` | Maximum output tokens per AI request (200) |
| `AI_ESTIMATED_DAILY_USD` | Shared estimated daily dollar cap (1.00); 0 disables this estimate only |
| `AI_USD_PER_MILLION_CEILING` | Configured conservative assumed dollars per million tokens (50) |
| `AI_HOURLY_WARNING_TOKENS` | Threshold for local usage warnings (4,000) |
| `ALLOWED_API_HOSTS` | Optional comma-separated exact public HTTPS hostnames for owner-only JSON lookup |

Save the file before launching. Bots load the corresponding configuration;
do not place an organization Admin key or monitor alert token here. The
independent watchdog prompts for those separately.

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
- `campaigns.sqlite3` – active campaign and rolling recovery state.
- `campaign_hall.sqlite3` – bounded Hall delivery state and sanitized pending records.
- `campaign_welcome.sqlite3` – campaign pinned-card bindings.
- `campaign_whispers.sqlite3` – opt-in and repeat-protection state, not DM bodies.
- `onboarding_picker.sqlite3` – persistent role-picker bindings.
- `reaction_roles.sqlite3` – reaction signup mappings.
- `squad_events.sqlite3` – coordinated bot chatter pacing and scenes.
- `ai_usage.sqlite3`, `account_monitor_state.json`, `ai_paused.flag` – private AI limits and status.
- `guild_layouts.json`, `guild_layouts.json.bak`, `guild_access_backups.json` – setup mapping and bounded permission recovery snapshots.
- `dj_preferences.json` – local server playback preferences.
- `recovery-backup.zip` – the one optional private verified runtime bundle; `.recovery-build/` and `.recovery-txn/` are private temporary recovery workspaces.
- `personalities.local.json`, `command-help-*.local.json` – ignored personality overrides and command menus.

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
