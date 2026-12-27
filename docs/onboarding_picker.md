# New Here arrival gate and squad label picker

From private Bot Logs, an administrator can use `~setupserver preview existing`
and apply its exact confirmation token. Use the preview again after updates to
enable the arrival gate on an already configured server.

Fresh setup creates Newcomer, Member and the template roles and gates new
channels at creation. Existing setup preserves every unrelated overwrite and
does not move existing roles. It explicitly previews only needed Newcomer and
`@everyone` overwrites on each real text, voice, forum or other content channel.
New Here is the system welcome channel, read-only for arrivals. Every other
content channel must deny viewing to `@everyone` and Newcomer, so an arriving
user cannot see member channels even if the join-time role grant fails.
Existing categories are not edited, avoiding accidental propagation into their
synced children. New/changed channels after setup should be reviewed with a new
preview before accepting more arrivals.

Before denying `@everyone` on an existing public channel, Goon must verify
that no established human will lose their existing access. A separate visible
role/member override or administrator access can preserve it. If the roster
cannot be verified (enable Server Members Intent), a human would lose access,
or a non-managed public/private channel cannot be gated safely, setup lists
each blocker and stops before changing anything. Existing private welcome
history is never made public automatically. Existing managed-mode overwrite
replacements that cannot preserve exact prior access are blocked; use
`existing` mode to preserve them. The preview is rechecked at apply; existing
channel overwrites are backed up and successful permission edits are audited.

Newcomer and Member must be permissionless, unmanaged, non-mentionable roles
within the bot's hierarchy; Newcomer below Member, and Member below Staff if
Staff exists. Member must not unlock Staff/Royalty-only channels or grant
channel-level moderation privileges. Goons and Goonets are purely cosmetic,
with zero guild permissions, no channel permission overrides, and positions
below Member, Staff, and Goon. A pre-existing unsafe role is not silently
modified or reordered; resolve the specific preview blocker manually.

One character assigns Newcomer on actual join, not Member. If Goon's approved
arrival gate is unavailable or role assignment fails, there is no automatic
Member fallback. The baseline deny still protects a configured server. Existing
members are never demoted or stripped of pre-existing access by onboarding.

The persistent chooser in New Here offers Goon (male), Goonet (female), or
Neither/remove. Users choose their own label; no gender is inferred. For an
arrival, Goon first applies the chosen cosmetic label, then grants Member, then
removes only Newcomer. A failed or interrupted step can be retried safely: the
user receives no Member access until their own explicit choice. Neither keeps
a newcomer in New Here; established Members may switch or clear either label
without losing Member. Staff/Royalty or other unrelated roles are never touched.
Button replies are ephemeral.

The menu survives a restart, and rerunning setup reuses or refreshes the one
bot-owned menu without duplicate posts. If the message was deleted, approved
setup replaces it. Genuine newcomer greetings stay in New Here; the character
handling arrival assignment links only to a verified active chooser. Startup
announcements are confined to Bot Playground and never fall back to New Here.

Discord role/channel changes made by an administrator outside setup can alter
the gate. Every join and selection rechecks configured access and stops if the
gate is unsafe; existing unauthorized role grants are not silently removed.
