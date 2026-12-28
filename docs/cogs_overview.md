# Cogs overview

Curse here. Modules are separate from bot processes: Goon loads only its allowlisted administration cogs, and each character loads its own approved profile in `src/command_routing.py`. No arbitrary extension is auto-loaded. Some commands are implemented in the character entrypoints rather than these cogs.

The [command reference](../command.txt) and live `help` / `help-admin` menus reflect actual registrations. Developers can regenerate the catalog locally with `python tools/generate_command_reference.py`; GitHub CI verifies it.

| Module | Loaded by | Purpose |
| --- | --- | --- |
| `admin_cog.py` | Goon | Owner-only management of allowlisted cogs; ping. |
| `ai_usage_cog.py` | Goon | Private AI budget status, pause and resume. |
| `announcement_cog.py` | Bloom | Periodic announcements and server layout information. |
| `api_integration_cog.py` | Bloom | Owner-only JSON lookup from explicitly allowed public HTTPS hosts. |
| `audit_cog.py` | Goon | Private recent server audit records. |
| `bloom_cog.py` | Bloom | Bloom dialogue, hugs, singing and scheduled gifts. |
| `campaign_welcome_cog.py` | Curse | Maintains Curse's pinned Neon Goon City welcome. |
| `character_bond_cog.py` | Grimm, Bloom, Curse | Opt-in relationship branches, scenes, achievements and keepsakes. |
| `collection_cog.py` | Grimm, Bloom, Curse | Persistent collectible inventory and private trading. |
| `curse_cog.py` | Curse | Curse dialogue, sushi, reversible cosmetic curses and gifts. |
| `custom_commands_cog.py` | Curse | Server-scoped custom text triggers. |
| `cyberpunk_campaign_cog.py` | Curse | Offline-first campaign with contextual player menus, Hall delivery, clues and private owner cheats. |
| `dj_cog.py` | Bloom | Authorized local music rotation, bounded preferences and DAVE-compatible now-playing controls. |
| `fun_cog.py` | Grimm | Dice, coin flips, eight-ball and quotes. |
| `goon_cog.py` | Curse | Shared group dialogue commands. |
| `gpt_cog.py` | Grimm, Bloom, Curse | Optional budget-limited text AI chat and mention replies. |
| `grimm_cog.py` | Grimm | Grimm personality, protective gestures, roasts and gifts. |
| `grimm_extra_cog.py` | Grimm | Gloom, laments, bonks and inventory. |
| `health_cog.py` | Goon | Private aggregate squad process and gateway health. |
| `help_cog.py` | Grimm | Shared member command menus and help summaries. |
| `image_cog.py` | Grimm | Effects on Discord-hosted image attachments. |
| `jojo_cog.py` | Not routed | Legacy extension; not loaded by any current profile. |
| `judge_cog.py` | Grimm, Bloom, Curse | Persistent private consent-based judgement cases and appeals. |
| `local_events_cog.py` | Grimm | Optional daily scripted Bot Playground challenges. |
| `logging_cog.py` | Goon | Private server event logging; suppresses duplicate cleanup receipts and log-channel edits. |
| `moderation_cog.py` | Goon | Moderation, persistent private warnings and server-wide summaries. |
| `music_cog.py` | Bloom | Authorized local audio queue and Spotify catalog links. |
| `nickname_cleanup_cog.py` | Grimm, Bloom, Curse | Restores expired temporary cosmetic nicknames. |
| `owner_gift_cog.py` | Goon | Owner-restricted collectible grants and collection inspection. |
| `permissions_cog.py` | Goon | Reports Discord permissions and per-feature Gateway intent prerequisites. |
| `polls_cog.py` | Bloom | Reaction polls. |
| `reaction_roles_cog.py` | Goon | Restart-safe, safe-role reaction signups. |
| `reminder_cog.py` | Bloom | Persistent private reminders and cancellation. |
| `role_management_cog.py` | Goon | Permission-aware role management and audit records. |
| `sentiment_cog.py` | Bloom | Simple vibe checks. |
| `server_cleanup_cog.py` | Goon | Exact owner-confirmed cleanup with progress and safeguards. |
| `server_setup_cog.py` | Goon | Preview/apply layout, onboarding, palette and optional Grimm Staff access. |
| `squad_scene_cog.py` | Grimm | Scripted, paced three-character conversations. |
| `starboard_cog.py` | Bloom | Restart-safe work-safe highlights with reader-access checks. |
| `tag_cog.py` | Curse | Server-scoped notes and taglines. |
| `trivia_cog.py` | Grimm | Offline math, 100 curated questions across four themed categories and bounded server custom questions. |
| `utility_cog.py` | Grimm | General user/server info and avatars. |
| `welcome_cog.py` | Grimm, Bloom, Curse | Startup greetings and restricted newcomer access. |
| `xp_cog.py` | Grimm | Persistent server-scoped XP and rankings. |

See [player handbook](gameplay-README.md), [admin guide](admin_commands.md), [character bonds](character_bonds.md), [music setup](music_setup.md) and [creating cogs](creating_cogs.md).
