# Curse’s quick-start guide

Hey, mortals. Get the squad running without handing your keys to the underworld.

1. Install Git and Python 3.10 or newer.
2. Clone the repository, then run `python install.py` (Windows: `py -3 install.py` if needed). Use `python install.py --preview` for a no-change walkthrough.
3. Choose full squad or individual characters. Discord bot tokens are required for selected bots; AI and Spotify catalog keys are optional. Enter tokens only in the local masked prompt. Read [INSTALL.md](INSTALL.md) for Developer Portal intents, permissions, and the five invitation choices.
4. Launch the chosen profile. For the full squad, Goon supervises Grimm, Bloom and Curse. Goon's administration goes only in Bot Logs.
5. Create and invite the bots to your Discord server. Preview `~setupserver preview fresh Goon Squad` for a new server or `~setupserver preview existing` for an existing one. Inspect the exact preview and confirm `~setupserver apply <code>` only when ready. The preview includes safe access-role position and supported @everyone permission corrections, with backups before the confirmed apply; no routine hand-reordering needed. Elevated or unmanageable roles and unsafe access changes block setup. Private channels are not widened and the installer itself does not modify the server. Newcomers can read only New Here until choosing Goons or Goonets, which grant regular access directly (no Member role for new arrivals). Legacy Member holders keep access until a verified replacement choice; Neither preserves existing access or keeps an arrival waiting. Staff is assigned manually.
6. Use `!help`, `*help`, `?help`, or `~help` in the correct private channel for the current command menu. See [command.txt](command.txt) for the shipped list, [the player handbook](docs/gameplay-README.md) for Neon Goon City, and [the admin guide](docs/admin_commands.md) for explicitly confirmed cleanup. Startup greetings stay in Bot Playground.

**Updating:** Stop the running bots, run `python install.py --update`, then explicitly restart after it succeeds. Updating isn't a server reset or a permission change. See [INSTALL.md](INSTALL.md) for full instructions. Keep the private configuration and saves out of Git.

Enjoy the chaos. — Curse
