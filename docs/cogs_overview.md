# Cogs Overview

Curse here again. Here's a quick summary of each cog bundled with Grimmbot and
what mischief they add. Modules are versioned individually; the profiles in `src/command_routing.py` determine what is actually loaded. The [command reference](../command.txt) and in-game help reflect current registrations. Developers can regenerate it offline with `python tools/generate_command_reference.py`; CI checks it for drift.

| Cog | Purpose |
| --- | ------- |
| `admin_cog.py` | Commands for loading, unloading and reloading other cogs at runtime. Owner only. |
| `announcement_cog.py` | Sends periodic announcements and exposes a `serverinfo` command describing the configured server layout. |
| `bloom_cog.py` | Implements the cheerful Bloom personality with `*play` music commands and an EPIC musical trigger. |
| `curse_cog.py` | Implements the mischievous Curse personality. |
| `grimm_cog.py` | Implements the grumpy Grimm personality. |
| `grimm_extra_cog.py` | Extra utilities for Grimm: gloom meter, laments and bonks. |
| `fun_cog.py` | Provides quick games like dice rolls, coin flips and an 8‑ball. |
| `trivia_cog.py` | Simple trivia mini‑game. |
| `music_cog.py` | Queue authorized local audio tracks, with optional Spotify catalog links. |
| `moderation_cog.py` | Basic moderation commands (`kick`, `ban`, `clear`). |
| `gpt_cog.py` | Optional AI chat and mention replies; requires configured API credentials. Core command features remain API-free. |
| `character_bond_cog.py` | Optional API-free relationship trees, activities, keepsakes and badges for the three personalities. |
| `local_events_cog.py` | Opt-in daily social challenges in Bot Playground, with durable per-server pacing. |
| `cyberpunk_campaign_cog.py` | Persistent offline-first Neon Goon City campaign with optional AI narration, equipment, boss progression, trades, bonded favors, side encounters, and private owner-only cheat controls. See [gameplay-README.md](gameplay-README.md). |
| `help_cog.py` | Provides `help` commands for each bot and a `helpall` summary. |
| `health_cog.py` | Shows the squad’s unified health menu; Goon’s detailed runtime status stays in Bot Logs. |
| `goon_cog.py` | The whole squad chiming in together. |
| `judge_cog.py` | Persistent private judgement cases, requiring both parties’ replies without a public timeout. |
| `custom_commands_cog.py` | Admin-defined text responses triggered by keywords. |
| `tag_cog.py` | Save and retrieve short notes or taglines. |
| `utility_cog.py` | General server and user info commands. |
| `role_management_cog.py` | Create roles and assign them to members. |
| `image_cog.py` | Basic image captioning and effects. |
| `api_integration_cog.py` | Fetch data from external APIs. |
| `sentiment_cog.py` | Simple vibe check sentiment analysis. |

Newer feature modules include `collection_cog.py`, `character_bond_cog.py`, `local_events_cog.py`, `server_setup_cog.py`, `server_cleanup_cog.py`, `owner_gift_cog.py`, `permissions_cog.py`, `nickname_cleanup_cog.py`, and `welcome_cog.py`. See the links in README and the current command reference. Goon loads only its administrator modules; individual characters load their own profiles.
For music playback details see [`music_setup.md`](music_setup.md).
Happy gooning, - Curse
