# Optional local artwork

Put authorized PNG images here. Artwork files stay local and are ignored by Git.

- `stickers/01_grimm_sad.png`, etc.: used for stickers and/or emojis. Number prefixes control upload order and are stripped from Discord names.
- `avatars/grimm.png`, `avatars/bloom.png`, `avatars/curse.png`: explicitly selected global bot profile images. Missing images leave profiles alone. Goon is not changed.
- `server/level0-icon.png`, `level1-icon.png`, etc.: current Boost Level server icon; `level1-invite.png` for the invite splash, `level2-banner.png` or `level3-banner.png` for unlocked server banners. PNG only; unsupported or missing assets are skipped. Level-specific art is applied only after a preview and approval, never on boost events automatically.

Invite the configured bots first. Run `python asset_setup.py` from the installed Python environment or opt in during the installer finish step. Select asset types independently and copy the intended server's ID from Discord Developer Mode. Inspect the preview and type `APPLY` only if it is correct. The tool skips existing emoji/sticker names, respects server capacity, and never deletes existing expressions. Server and global avatar replacements are explicit.

For themed gift messages, name a custom emoji `grimm_gift`, `bloom_gift`,
`curse_gift`, or the shared `squad_gift`. Each bot prefers its own emoji,
then the shared gift, and uses 🎁 if no usable custom emoji exists.
