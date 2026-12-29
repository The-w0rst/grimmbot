# Goon Squad artwork and optional visual setup

The reviewed default PNG pack ships in `assets/bundled/`: 46 character expressions
(for both emoji and stickers), four bot avatars, the server's existing
base/boost icons and invite splash, and approved Level 2 and Level 3 banners.
The SHA-256 inventory in `bundled/manifest.json` is checked in CI. No private
server IDs, member images, message screenshots, credentials or local music are
in the pack.

Use the installer visual-setup option or run `python asset_setup.py` from the
installed Python environment after inviting the configured bots. Select sticker,
emoji, avatar and server art options independently; a fresh clone needs no
separate image download. Goon requires Create Expressions for uploads and
Manage Server for server artwork; a managed invite has a separate optional
Create Expressions link. Actual permissions and boost capacity are verified
before preview. Global bot avatars require corresponding configured bot tokens
and verified application IDs and affect all their servers. Missing permissions,
slots, or configuration skip their respective features. Existing expression
names are never replaced or deleted.

Defaults use `bundled/stickers/` (numbered PNGs sorted for sticker priority),
`bundled/avatars/{grimm,bloom,curse,goon}.png`, and `bundled/server/` for
`level1-icon.png`, `level1-invite.png`, `level2-icon.png`, `level2-banner.png`,
`level3-icon.png` and `level3-banner.png`. The base server uses the Level 1 icon;
higher unlocked tiers can use the Level 1 invite splash if no exact override is
supplied. No assets are purchased, and boosts never automatically change art.

To keep your own authorized images, place them in `assets/stickers/`,
`assets/avatars/` or `assets/server/`. These local folders remain ignored by
Git and are not overwritten by updates. Choose the explicit local override
option to use matching local names and add custom expressions. Otherwise bundled
defaults are used, including the approved new banners. The preview identifies
all proposed changes; type `APPLY` only if correct. A second fresh scan rejects
changed permissions, artwork, identity, capacity or expression preview before
any upload.

For themed gift messages, name a custom emoji `grimm_gift`, `bloom_gift`,
`curse_gift`, or use the bundled shared `squad_gift`. Each bot prefers its own
emoji, then the shared gift, with a Unicode fallback.
