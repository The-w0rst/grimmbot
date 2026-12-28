# Curse’s quick-start guide

Hey, mortals. Get the squad running without handing your keys to the underworld.

1. Install Git and Python 3.10 or newer.
2. Clone the repository, then run `python install.py` (Windows: `py -3 install.py` if needed). Use `python install.py --preview` for a no-change walkthrough.
3. Choose full squad or individual characters. Discord bot tokens are required for selected bots; No AI is the default for fresh installs; AI and Spotify catalog keys are optional. Enter tokens only in the local masked prompt. Read [INSTALL.md](INSTALL.md) for Developer Portal intents, permissions, and the five invitation choices.
4. Launch the chosen profile. For the full squad, Goon supervises Grimm, Bloom and Curse. Goon's administration goes only in Bot Logs.
5. Create and invite the bots to your Discord server. Preview `~setupserver preview fresh Goon Squad` for a new server or `~setupserver preview existing` for an existing one. Inspect the exact preview and confirm `~setupserver apply <code>` only when ready. The preview includes safe access-role position and supported @everyone permission corrections, with backups before the confirmed apply; no routine hand-reordering needed. Elevated or unmanageable roles and unsafe access changes block setup. Private channels are not widened and the installer itself does not modify the server. Setup creates channel topics, fills only blank existing topics, previews the 18+ Gooning flag, and restores the welcome and read-only Hall of Heroes. Newcomers can read only New Here until choosing Goons or Goonets, which grant regular access directly (no Member role for new arrivals). Legacy Member holders keep access until a verified replacement choice; Neither preserves existing access or keeps an arrival waiting. Staff is manually trusted; Grimm Staff access has a separate owner-only opt-in preview.
6. Use `!help`, `*help`, or `?help` in Bot Playground, and `~help` privately in Bot Logs for the current command menu. See [command.txt](command.txt) for the shipped list, [the player handbook](docs/gameplay-README.md) for Neon Goon City, and [the admin guide](docs/admin_commands.md) for explicitly confirmed cleanup. Startup greetings stay in Bot Playground.
7. Try the three local relationship trees with `!bond`, `*bond` or `?bond`. Opt into each separately; the menus show branches, activities and keepsakes. The [relationship guide](docs/character_bonds.md) explains progression. In Neon Goon City, `?cyberevent catalog` offers optional encounters, and `?cyberfavor` explains normal and trusted-bond favors. None require paid AI.

**Updating:** Stop all running bots with Ctrl+C and wait for their processes to exit. Review with `python install.py --update-preview`; optionally use `python install.py --update --backup-before-update` to replace a single verified local recovery bundle while updating, or use plain `--update`. Run `python install.py --repair` once when upgrading from an older installer, then explicitly restart after dependency verification succeeds. Updating isn't a server reset or a permission change. See [INSTALL.md](INSTALL.md) for full instructions. Keep the private configuration and saves out of Git.

Enjoy the chaos. — Curse

Storage: use `python install.py --storage` for a local read-only size and integrity check. One rolling campaign recovery snapshot per channel replaces the previous one; earned collectibles and relationship progress remain.

Dependencies: the installer automatically verifies the canonical runtime manifest, including Discord voice and Socket.IO client support. Use `python install.py --repair` to repair dependencies without launching bots, or `python install.py --doctor` to check them and optional FFmpeg/FFprobe.

New tools: `~intents` and `~serverwarnings` in private Bot Logs; `!trivia categories` in Bot Playground; relationship scenes and `?cyberstatus` offer optional short-lived buttons. Bloom’s local DJ uses DAVE-compatible voice and a now-playing control panel. See [validation checklist](docs/release-validation.md) and [local recovery](docs/recovery.md).
