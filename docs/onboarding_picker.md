# New Here arrival gate and squad label picker

From private Bot Logs, an administrator can use `~setupserver preview existing`
and apply its exact confirmation token. Use the preview again after updates to
enable the arrival gate on an already configured server.

Fresh setup creates Newcomer, Goons, Goonets, legacy Member and the template roles and gates new
channels at creation. Existing setup preserves every unrelated overwrite and
moves existing Goons/Goonets only when a confirmed safe downward hierarchy repair is needed. It explicitly previews needed Newcomer, Goons, Goonets and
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

Newcomer, Goons, Goonets and legacy Member must be permissionless, unmanaged,
non-mentionable roles within the bot's hierarchy. Newcomer must be below the
two chosen access roles, which must be below Member, Staff and Goon. Goons and
Goonets receive the exact ordinary channel overwrites of legacy Member, not
guild privileges. They never unlock Staff/Royalty-only channels. Existing
conflicting role overwrites or newly copied deny bits on existing access roles
are blocked for manual review. Setup previews a safe downward position repair for Goons/Goonets when needed,
preserving the relative order and permissions of other roles. @everyone can
have only Create Expressions, Mention Everyone and Create Events disabled
automatically, as shown in the exact preview. Other elevated baseline or
conflicting access permissions block setup. The original REST positions and
permissions are backed up privately before changes. No unconfirmed role
reordering occurs. If Discord cannot verify the approved result, setup stops
and can be previewed again without repeating completed repairs.
Setup retains legacy Member access for established holders without adding it
to new members.

One character assigns Newcomer on actual join, not Member. If Goon's approved
arrival gate is unavailable or role assignment fails, no access role is
automatically assigned. The baseline deny still protects a configured server.

The persistent chooser in New Here offers Goon (male), Goonet (female), or
Neither / keep current. No gender is inferred. A user explicitly selects the
Goons or Goonets access role. Goon grants it, confirms it against live gate
permissions, then removes the old opposite access role, legacy Member and
Newcomer if held. A failed step can be retried without losing the last access
role; an interrupted swap may temporarily retain both equally privileged
roles. Neither is a no-op, keeping an arrival in New Here and preserving an
established user's current role and access. Staff, Royalty and unrelated
roles are never touched. Older menu text is refreshed by approved setup before
it can grant access.
Button replies are ephemeral.

The menu survives a restart, and rerunning setup reuses or refreshes the one
bot-owned menu without duplicate posts. If the message was deleted, approved
setup replaces it. Genuine newcomer greetings stay in New Here; the character
handling arrival assignment links only to a verified active chooser. Startup
announcements are confined to Bot Playground and never fall back to New Here.

Discord role/channel changes made by an administrator outside setup can alter
the gate. Every join and selection rechecks configured access and stops if the
gate is unsafe; existing unauthorized role grants are not silently removed.


## Role palette and optional Grimm Staff

New Staff, Royalty and manual Server booster roles default to gold `#F1C40F`.
Existing custom colours are preserved, and Discord's managed Server Booster is
never recoloured. Setup previews any safe colour repair on an uncoloured role.
Verified bot-managed roles use Bloom orange `#E67E22`, Curse white `#FFFFFF`,
Goon teal `#0ABAB5` and Grimm near-black `#151515`. If Discord's role hierarchy
or API prevents Goon from editing a bot-managed role (notably its own role),
the owner can use Server Settings > Roles; setup never creates substitute bot
roles. Existing custom bot role colours are also preserved.

Normally setup never grants Staff to anyone. The server owner alone may run
`~setupserver grimmstaff preview` in Bot Logs, review the confirmed Staff and
Grimm IDs and capabilities, then use the supplied
`~setupserver grimmstaff apply TOKEN` confirmation. A preview expires after
five minutes. Staff receives Staff-only channel access and its configured
moderation permissions; extra privileged Staff configurations, changed role
permissions or hierarchy, unresolved bot identity and unmanageable roles block
the grant. It never grants Staff to any other bot or member. Discord displays
the highest coloured assigned role, so Staff may take precedence over Grimm's
bot colour. Repeating the command after success is a no-op.

After successful setup with the campaign channel enabled, Curse creates a pinned
campaign welcome within about a minute; the cleanup flow preserves it.


Side Quests also creates **Neon Hall of Heroes** (`#neon-hall-of-heroes`)
directly above `#neon-goon-city`. It mirrors public campaign history only.
Goons, Goonets, grandfathered Members and Staff can read but cannot post or
create threads; verified squad bots can post, and Discord administrators
and the owner retain their intrinsic access. Newcomer and @everyone cannot
view it. Custom campaign reader restrictions or an existing unverified Hall
channel block setup rather than widening access. Re-run the usual preview
and apply after installing the update; the channel is reused without duplicate
creation, and cleanup preserves its story history.


## Channel descriptions

Both fresh and existing-server setup preview the default text-channel topics. New channels get the topic during creation; existing blank topics are filled only after confirmation and a fresh check. Custom topics are never overwritten. Gooning is previewed as age-restricted (18+). Bot Logs is intentionally left without a default topic. Discord voice channels do not have permanent topics, so Yapper's Anonymous, Party Chat and The Baby Yap are described in the relevant general, campaign and Royalty text-channel topics.
