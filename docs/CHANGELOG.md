# Changelog

## Current development release — installer v2.4
- Fix Windows local-audio verification by binding checked path and native file-handle change-time identities; valid WAV playback no longer fails on differing path/descriptor timestamps. Retain tampering and unsafe-input protection.
- Record earned server-owner Neon Champion awards as unassigned (Discord cannot auto-grant the role to the owner), so completed campaigns roll over without sacrificing rewards or relaxing role permissions.
- Bundle the reviewed 46 expression PNGs, four bot portraits, level-specific icons, invite splash and two approved banners; keep private local overrides separate. Visual setup checks Create Expressions, Manage Server, boost slots and changing previews before applying.
- Correct Windows virtual-environment launcher health reporting, retaining exact process identity and per-launch freshness checks.
- Hard reset previews the complete eligible history and runs every internal batch under one confirmation; ordinary cleanup retains its caps. Incomplete hard-reset previews issue no confirmation code.
- Add an explicit hard-reset preview for the test server: eligible normal chat, Hall and Bot Logs are included, New Here is preserved, campaign state resets only on complete success; leave a fresh report with elapsed time and throughput. No automatic deletion.
- Upgrade Discord.py to 2.7.1 with DAVE-compatible voice; local audio validates queued file identity, holds an authorized stream, blocks external media references and bounds library/queue size. Bloom's DJ has generation-scoped now-playing controls.
- Graceful visible Ctrl+C child shutdown, bounded escalation, early-login and recovery lock handling. No unrelated processes are adopted or stopped.
- Add a read-only upstream update preview, one optional verified local installation recovery bundle, explicit restore preview/confirmation and interrupted restore recovery; no media, credentials, automatic Git rollback or live Discord reset.
- Add feature-level intent diagnostics with separate per-bot choices; Curse Presence is optional and defaults off. Cosmetic member scenes respect the output channel audience and avoid pinging or flooding members.
- Add private server-wide warning summaries and cross-server/hierarchy regression checks.
- Add short-lived player-bound campaign and relationship controls, private inventory viewing and 100 original offline trivia questions. Typed commands remain available.

## Previous local-first expansion — installer v2.3
- Unified runtime requirements, including Discord voice and Socket.IO client extras; installer verifies dependency imports and transitive requirements. Windows x64 and Linux x64 CI run the same checks.
- Retain one rolling campaign recovery snapshot per channel, compact latest-finale metadata, bounded local delivery/audit receipts, and one setup backup per server. Added read-only installer storage reporting.
- Bot Logs uses the same fail-closed reader permissions for event logging; cleanup uses transient exact-ID receipts to avoid duplicate log messages.
- Saved installation profiles and permission presets default on reconfiguration; launch choices honor the selected profile. Known failed preflight requires a save-only decision, and updates run the freshly downloaded repair logic.
- Expanded the optional no-AI character relationship system into three selectable trees per bot, with scripted social scenes, keepsakes and earned branch titles. Existing affinity and badge milestones remain intact.
- Added optional Neon Goon City side encounters and explicit relationship-linked upgrades to existing companion favors and ordinary health-item trading; normal campaign access and rewards do not depend on social affinity.
- Rotating daily Bot Playground events now use an expanded API-free catalog and persist the actual event identity across updates.
- Initial setup provisions channel topics, preserves existing custom descriptions, restores the Hall and pinned welcome, and previews age-restricted Gooning. Voice room descriptions appear in related text topics.
- Owner-confirmed cleanup verifies exact approved IDs with batched history reads and an edited progress display, preserving protected records and current saves unless a separately confirmed reset succeeds.
- Private owner campaign controls use CHEAT MODE wording. Public gameplay and Hall records omit the label.
- Added a per-persona runtime lock, private aggregate squad health observations, bounded crash recovery, and coordinated ambient pacing.
- Added an offline command-reference generator and CI drift check to keep help, command registrations, and repository literature aligned.
- Added persistent campaign and collectible inventories, class gear, tactical initiative, trading, difficulty/length choices, bonded legendary items and Neon Champion.
- Added owner-only campaign test controls via private Curse DM with explicit target and activation, one-encounter difficulty, gear, HP/shield, XP and credits. Ordinary awards remain functional.
- Setup provisions 30 temporary character cosmetic roles, Newcomer onboarding and a persistent self-pick menu; Goons/Goonets directly grant ordinary access, with legacy Member retained until a confirmed replacement. Safe previews preserve existing access and automatically apply approved baseline-permission and access-role ordering corrections.
- Startup notices go to Bot Playground; separate owner-confirmed cleanup can archive and reset campaign data.
- Added opt-in private story whispers with restart-safe, one-attempt-per-chapter delivery.
- Added Managed Text invitation preset, transparent installer and updated complete command and gameplay references.

## v1.6
- Initial public release of the Goon Squad bots.
- Added installer with token prompts and diagnostics script.

## v1.7
- Improved error handling and startup diagnostics.
- Added health command and runtime checks for missing tokens.
- Updated installer with color-coded prompts.

## v1.8
- Added colorized console logging via `src/logger.py`.

## v1.9
- Bots send messages using color-coded embeds.
- Bloom delivers scheduled compliments twice a day.

## v2.0.0
- Official release with a complete command reference.
- All code reviewed for flake8 compliance.

## v2.0.1
- Added `ApiKeyCycle` utility for rotating OpenAI keys.
- Formatted entire codebase with Black and removed E203 ignore from flake8.

## v2.0.2
- Updated all documentation for the v2.0.2 release.
- Bumped the package version in `setup.py`.

## v2.0.3
- Added global error handling with log files and admin notifications.
- Implemented command permission checks and cooldown configuration.
- New `status` command to check overall bot health.
- Activity logging and `audit` command for moderators.
- Installer color prompts realigned and token validation improved.
