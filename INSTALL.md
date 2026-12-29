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
2. **Dependencies:** Install the canonical `requirements/base.txt` (also referenced by `requirements.txt`). Verify package versions, voice and Socket.IO client extras, the transitive dependency graph, and genuine imports in the project environment before proceeding. No credentials, bots or paid APIs are needed for this check.
3. **Configure:** Choose the full squad or one personality. Create separate
   bot applications at [Discord Developer Portal](https://discord.com/developers/applications).
   Enable Message Content Intent. If your bot uses member events, enable
   Server Members Intent as well. Enter only the Discord tokens required
   for the selected profile. **No AI** is the default for a new installation:
   local interactions and campaign play do not require an OpenAI or Spotify key.
   Existing credential modes are retained as the default on reconfiguration;
   enable OpenAI or Spotify catalog lookup only if you want those features.
4. **Review:** Verify the masked configuration and confirm before saving.
   A failed online check cannot be silently bypassed to launch from the
   wizard; you may explicitly save for later or correct the reported problem.
   Keys are never printed, and existing settings are retained until save.
5. **Launch:** Choose Grimm, Bloom, Curse, or the full squad. GoonBot launches
   the three personality processes automatically. Exit to start later.

Use `--configure-only` to save and exit without launching. Use `--no-color`
for plain terminal output. The legacy `configure.py` helper now delegates to
this same masked configuration-only wizard; `setup.sh` opens the same wizard.
Neither helper bypasses review or automatically launches a bot. Reopening
setup defaults to your saved profile and permission preset, not a broader
preset. Choosing a single persona retains other saved tokens but only
offers that persona in its launch menu. Configuration-only mode does not
apply optional artwork; use `asset_setup.py` separately when ready. The bundled
Goon Squad pack is included on GitHub (46 expressions, four avatars, icons,
splash and Level 2/3 banners). Choose the optional Goon visual-setup invite
with Create Expressions; Goon also needs Manage Server for server artwork.
A preview and typed APPLY are required, and local custom artwork remains
separate. See [visual setup](assets/README.md).

## Local-first play (no paid AI key)

Discord bot tokens, an internet connection to Discord, and appropriate channel
permissions are still required. Neither OpenAI nor Spotify credentials are
needed for the following local systems:

- Grimm, Bloom and Curse have scripted personalities, mini-games, collectible
  gifts/trades and optional character bonds (nine branches, 27 scripted scenes). Each bond is opt-in and scoped to
  that member, server and character; progress is persistent. Use `!bond`,
  `*bond` or `?bond` on the corresponding running persona. See
  [character bonds](docs/character_bonds.md) for relationship options and privacy.
- Opt-in local server events and explicit `!squadchat` scenes are scripted and
  rate-limited. See [local server events](docs/local-server-events.md) and
  [scheduled gifts and collectibles](docs/scheduled-gifts.md).
- Curse's Neon Goon City campaign runs on local rules and scripted narration,
  including companion interactions, trusted-bond favors, shop/trading, 15 optional side encounters and combat; `?cyberhelp`
  lists its commands. Private clues require opt-in. Read the
  [player handbook](docs/gameplay-README.md) before starting a campaign.
- `?cybercheat` is a private Curse DM menu for the actual server owner. It is
  separate from ordinary player commands; private CHEAT MODE markers and audit
  details are not printed to public channels or Hall of Heroes.

Single-persona installations expose only the chosen bot's commands. Full-squad
setup additionally supplies shared management in Goon; a basic invite does not
request channel/role management or voice. No AI key is needed by Goon's local
health, permission, layout or cleanup controls.

## Optional server layout and newcomer onboarding

Create a test server yourself and invite the configured bots. Choose Managed
(Text Only) for a text-only squad or Managed with Voice for the DJ. Normal
setup does **not** require the bot's Administrator permission. The person
issuing setup must be a server administrator in private Bot Logs; before
that channel exists, only setup can bootstrap it.

For a new server, start Goon and run
`~setupserver preview fresh Goon Squad` to see the starter channels, ordinary
roles and gated onboarding layout. For an existing server,
`~setupserver preview existing` adds missing elements and explicitly previews
safe Newcomer gate access changes. Existing public channels receive a previewed
@everyone view denial only if complete roster verification proves no existing
readable human loses view via independent role or member access. Unsafe changes
are blocked and listed; private Staff/Royalty channels are not widened. Use
`~setupserver preview managed <current server name>` if you also intentionally
want the full managed layout while retaining the existing server's name. Read all
proposed changes and blockers before applying. Confirm exactly the displayed
`~setupserver apply <code>` within five minutes. The installer never applies
a Discord server layout merely by saving config or updating its code.

The existing-server preview also plans safe normalization automatically rather
than making you manually reorder ordinary access roles. It previews manageable,
permissionless Goons/Goonets moved below Goon, Staff and any legacy Member
role, and above Newcomer, when necessary. Unrelated roles retain their relative
order. It can preview removing only the supported unsafe @everyone baseline
bits: Create Guild Expressions (`create_guild_expressions`), Mention Everyone
(`mention_everyone`) and Create Events (`create_events`). Other permission
bits remain unchanged. Apply only the exact reviewed corrections; before making
them, Goon backs up the existing role positions, permissions and affected
access information in the ignored local `config/guild_access_backups.json`.
Elevated or unmanageable roles and other unsafe access conflicts block the
preview/apply rather than silently changing custom security settings.

When confirmed onboarding can safely enforce gated access, new arrivals
receive a low-access **Newcomer** role and see only **New Here**. Selecting
**Goons** or **Goonets** in that channel directly grants the chosen ordinary
access role. These are regular access roles, not cosmetic titles or privileged
permissions. New arrivals do not receive a separate Member role. The picker
verifies that the chosen role was granted before removing Newcomer, the other
access role or a legacy Member role. Existing legacy Member holders keep
ordinary access until they choose a replacement; no one is mass-reset to
Newcomer, and only the explicitly previewed access-role position corrections
are applied. **Neither** leaves a not-yet-onboarded
user arrival-only and preserves the existing access of an established member.
No gender is inferred. Review any proposed channel overwrites for existing
users' access; existing private Staff/Royalty access is not widened. If the
gate cannot be safely enforced, resolve the reported blocker instead of
assuming that it is active.

- The responsible bots need **Server Members Intent** for member-triggered
  onboarding, **Manage Roles** for granting/removing ordinary roles, and a bot
  role above the manageable roles. Setup requires **Manage Channels** and
  **Manage Roles**; renaming the server or configuring the welcome channel
  additionally requires **Manage Server**. Subject to the exact plan, creation
  of the optional Staff role requires its specific moderation permissions too.
- The setup creates thirty themed, non-privileged cosmetic role choices (ten
  per character), plus the other template roles. It does not hand out Staff:
  administrators grant trusted staff access manually. The server owner can
  explicitly opt in to Grimm Staff with `~setupserver grimmstaff preview` and
  its separate confirmed token. Role colors use safe palette defaults while
  preserving already customized colors.
- The preview lists default text topics and the age-restricted (18+) Gooning
  channel flag if needed. New text channels receive their topics; blanks on
  existing channels are filled only after confirmation and fresh verification.
  Nonblank custom topics are never overwritten. Bot Logs intentionally has no
  default topic. Discord voice channels do not have permanent topics; their
  purposes are explained in related text-channel topics.
- Setup creates the read-only Neon Hall of Heroes directly above Neon Goon City
  with the same approved player readers. Curse restores a pinned campaign
  welcome after setup, a finale, or a confirmed reset. Pinning requires the
  bot's Discord message permissions.
- Startup posts from the character bots go only to configured Bot Playground;
  actual newcomer welcomes go to New Here. Missing channel permissions may
  prevent a post, but there is no arbitrary public fallback.
- If using Basic or Voice, server layout and automatic role management lack
  requested permissions. Manage the server yourself or explicitly choose a
  managed preset and approve the needed Discord access.

### Separately confirmed cleanup (not part of setup or updating)

Only the actual server owner in private Bot Logs can request the destructive
cleanup command. Ordinary setup and upgrades never run it.

- `~cleanupserver preview` lists eligible text-message counts without deletion.
- `~cleanupserver preview campaign` also previews a campaign test-save reset
  (each old save replaces its previous rolling recovery snapshot privately).
- `~cleanupserver preview campaign-only` targets only the configured completed
  Neon Goon City campaign and its eligible chat, preserving all other channels.
- `~cleanupserver preview hard-reset` includes eligible test history, Hall of Heroes
  and Bot Logs, preserving all of New Here. It resets campaign saves only after
  a complete successful pass and leaves the fresh report in Bot Logs.
- Only if intended, issue the exact `~cleanupserver apply <code>` within five
  minutes. Message deletion is permanent. Bot Logs and Neon Hall of Heroes
  are excluded unless hard-reset is explicitly selected; active chooser/signups
  and other protected posts are always excluded. Roles, members, channels,
  artwork, earned collectibles, ordinary XP and private audits are not reset. One updated progress message in Bot Logs shows
  deleted, skipped, failed and remaining counts, followed by the separate final
  report. Recent approved messages are checked in fresh history pages of up to
  100; older messages are individually checked. An incomplete, failed or stale
  pass never resets campaign saves. See [admin commands](docs/admin_commands.md)
  for exact bounds, protections and archive behavior.

## Voice and resident DJ

Install FFmpeg and FFprobe separately if you want voice playback. The installer
includes the DAVE-compatible discord.py 2.7.1 voice stack and verifies its Python imports. Place audio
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

| Feature | 1 Basic | 2 Voice | 3 Managed | 4 Administrator | 5 Managed Text |
| --- | --- | --- | --- | --- | --- |
| Chat, embeds, games | Yes | Yes | Yes | Yes | Yes |
| Voice / resident DJ | No | Yes | Yes | Yes | No |
| Server setup / rename | No | No | Yes | Yes | Yes |
| Role management / moderation | No | No | Yes | Yes | Yes |
| Newcomer onboarding / access picker | No | No | Yes* | Yes* | Yes* |
| Owner-confirmed cleanup | No | No | Yes* | Yes* | Yes* |
| Bypass channel overwrites | No | No | No | Yes | No |

*Requires the separate authorized setup or cleanup workflow; onboarding
also needs Server Members Intent and manageable role hierarchy.* These are
invitation-request permissions, not a guarantee of effective access. Managed
with voice (3) remains the default and Managed Text (5) requests no voice
capabilities. Administrator (4) is optional and requires explicit confirmation;
it bypasses Discord channel boundaries and is unnecessary for normal setup.
Channel overwrites, role hierarchy, the requesting person's own permissions,
privileged intents, FFmpeg and API credentials govern what actually works.
Run `~permissions` in private Bot Logs after inviting Goon to see its actual
granted permissions, intents and limitations; check the character bots' own
permissions as well.

### Discord connection checklist

1. Create your Discord test server. Open the [Developer Portal](https://discord.com/developers/applications)
   in your own browser, and create one application per selected bot (four for
   the full squad).
2. In each application, open **Bot** and enable **Message Content Intent**.
   Enable **Server Members Intent** if you want member joins, departures and
   member-driven features; choose the matching per-bot setting in the installer.
   Curse's optional Presence Intent is separate and defaults off. See
   [intent diagnostics](docs/intent-diagnostics.md).
3. Under **Bot**, copy the private token (or reset it if you need a new one).
   Enter it only into the matching hidden installer prompt. Under **General
   Information**, copy the public Application ID for the invite-link prompt.
4. Confirm the permission preset and masked configuration. Open each printed
   URL yourself, select your test server and review the requested permissions.
5. Launch the full squad. Place each bot above the ordinary roles it manages,
   below unrelated protected roles. Goon needs sufficient hierarchy for any
   Staff-role creation/movement explicitly included in a managed preview.
   Check `~permissions`, then preview the optional server layout and gated
   onboarding as described above. Apply only the exact approved plan.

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

Choose **No AI** for local-first play (new-install default). If you want AI,
choose **one shared OpenAI project key** (recommended for enabled AI). It can
serve Grimm, Bloom, Curse and Goon; the shared budget still applies to all
requests. Choose separate keys only for a deliberate advanced setup. Existing
explicit and legacy credential modes are preserved as the reconfiguration
default; you may turn AI off without removing previously saved credentials. Discord tokens remain separate for each Discord application.
The installer can perform an optional read-only verification with Discord
before saving and launching: it checks that each credential is a bot token,
matches the supplied public application ID, and that the requested privileged
intent flags are present when Discord exposes them. No actual Discord login
or API-model test is performed. Missing checks are explicitly reported.

Use these maintenance commands from the checkout:
- `python install.py --doctor`: dependency integrity/imports, FFmpeg/FFprobe, local configuration and feature-level intent checks.
- `python install.py --doctor --online`: optionally verify tokens and Discord intents.
- `python install.py --repair`: install/repair dependency versions and verify transitive dependencies/imports without launching.
- `python install.py --update-preview`: review incoming commits, compatibility and dependency changes without changing the checkout.
- `python install.py --backup`: explicitly replace the one verified local runtime recovery bundle.
- `python install.py --restore-preview`: verify and review stored state and files. `--restore` requires explicit typed confirmation with all bots stopped; `--restore-recover` resolves an interrupted restore. See [local recovery](docs/recovery.md).
- `python install.py --update --backup-before-update`: optionally verify/replace the rolling bundle before a Git fast-forward.
- `python install.py --update`: fast-forward a clean Git checkout and run the
  freshly downloaded installer in dependency-repair mode. When upgrading
  from an installer older than this version, run `python install.py --repair`
  explicitly after the pull, before restarting the squad.
  `bash update.sh` invokes this same safe updater, preferring the existing `.venv`.
  This refuses dirty or divergent checkouts instead of overwriting changes.
  Back up local configuration separately and keep credentials private; the optional
  verified runtime bundle excludes them. Stop all bots before repair, backup,
  restore, and update; the updater refuses active runtime locks.
  These files must never be committed. Stop the bots
  before updating and explicitly restart them afterward. The updater does not
  run Discord setup, change permissions, mass-assign roles, delete messages,
  or reset saves. To opt in to newer layout/access features, use a fresh
  preview after restart and review all changes before confirming.

A single supervisor manages Grimm, Bloom and Curse, attempts up to three bounded
backoff restarts when a child exits unexpectedly, and stops retrying if repeated
failures continue. It never restarts a child that exits successfully.
OS-backed per-persona locks prevent duplicate launches in the same installation. Use `~health` or `~allhealth` in private Bot Logs for process status, readiness, recent latency, aggregate errors and resource use.

The standalone bots own their own familiar commands (`!`, `*`, and `?`).
Shared commands such as `!permissions` or `!setupserver` go to Goon.
Use the `~` prefix to address Goon directly if a command also exists on a persona.
`!squadchat` in Bot Playground requests one of six short, scripted three-persona scenes at most once per minute in the same server. Each turn waits for successful delivery of the previous turn; the scene expires after 30 seconds. Automatic ambient chatter shares a durable two-minute cooldown across the three bots; explicit commands remain responsive. No AI calls, user dialogue retention, or autonomous bot-to-bot conversation are needed.

To edit the personalities without changing code, use
`python personality_editor.py bloom --show`, or run the editor without
`--show` to change the AI prompt and add a quip. Overrides are stored locally
in ignored `config/personalities.local.json`; restart the relevant bot to
load updated quips. The bots remain text-based for conversation (no voice
listening, recording, or speech generation in this launch).

### Local storage and recovery

Run `python install.py --storage` for a read-only local size and campaign integrity report.
See [storage policy](docs/storage-policy.md) for rolling backups, bounded records and preserved collectibles.

See [visible startup and shutdown](docs/shutdown.md) and [release smoke checklist](docs/release-validation.md) for safe live verification.
