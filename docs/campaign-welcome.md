# Neon Goon City welcome card

After a successful server setup, Curse automatically posts and pins a short, copyable campaign guide in the configured campaign channel (normally #neon-goon-city). It explains the game, solo play and the six-active-player limit, difficulty/length, how to create a character and where to find gameplay help.

Curse checks the saved, approved channel mapping when online and then every minute. Re-running setup or restarting the bots reuses the current post. After a committed campaign finale, Curse posts and pins one fresh welcome hub at the bottom of chat, then unpins its superseded hub without deleting it. An owner-confirmed campaign cleanup/reset likewise creates one fresh hub for that reset. If a card goes missing, Curse restores it; if it is unpinned, Curse pins that same message again. A completed save remains intact until an owner or server manager explicitly uses `?cybernew medium medium CONFIRM` to archive it and start another adventure. The previous chat is not erased. This does not create, reset or change campaign saves, characters, loot, roles or channel permissions.

Curse needs View Channel, Read Message History, Send Messages and permission to pin messages (Manage Messages on the supported Discord.py version). If those permissions are absent, it skips the automatic post until access is restored; other setup steps can still finish normally.

The guide is maintained by Curse's actual bot account, not posted by Goon or a webhook. Its local binding database is ignored by Git and contains only Discord guild/channel/message IDs, a retry nonce, and private completion/reset identities. No player information or credentials are stored there.

The explicit owner-confirmed hard-reset mode also protects the persisted
campaign welcome-card message ID even if temporarily unpinned; New Here and
all its history are left untouched. Curse can retire superseded welcome pins
according to the existing campaign lifecycle.
