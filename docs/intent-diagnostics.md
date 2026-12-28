# Privileged Gateway intent diagnostics

These settings are independent of Discord OAuth invitation permissions.
Administrator does not enable Gateway intents, and enabling an intent does not
grant channel or role access.

- Message Content must be enabled for each selected application because the
  bots use prefix commands. No profile silently grants Administrator.
- Members is separately requested per bot, with existing choices retained.
  It defaults off for new installations. Goon needs it to verify a complete
  roster for gated setup. Bloom, the default arrival bot, needs it for member
  join events and must also have the necessary roles and permissions.
- Grimm, Bloom and Curse can greet members, react to departures and choose
  roster-based gifts with Members enabled. Without it, cached roster results
  may be limited. Explicit member commands still require safe member lookup.
- Only Curse has an optional Presence capability, for scenes that select
  online members. `CURSE_PRESENCES_INTENT=true` requests it **only** when
  `CURSE_MEMBERS_INTENT=true` as well. Older installs without the Presence
  setting now leave it off; no permission is implicitly broadened. Existing
  explicit choices are preserved when reconfiguring, unless changed. Without
  these intents, affected scenes use generic roleplay instead of asserting
  anyone is online. With the option enabled, only up to three known eligible online nonbot members who can read the exact output channel may be selected; mentions are suppressed. No presence history is recorded.
- Scripted campaign play, shop, chat commands, bonds, games and help require
  no AI credentials. Audio and other optional integrations have separate
  prerequisites in addition to intent checks.

## Check an installation

1. `python install.py --doctor` lists the local feature capability plan for the
   configured profile. It does not verify the Developer Portal.
2. `python install.py --doctor --online` makes read-only Discord REST requests
   to confirm each selected bot's identity, application ID and application
   flags. The interactive wizard performs the same check when enabled.
   No credentials are printed. A missing/malformed flag response or denied
   requested intent is not a successful preflight.
3. In private Bot Logs, `~permissions` checks Goon's current server/channel
   permission prerequisites and `~intents` lists feature-by-feature intent
   prerequisites. Only Goon's own connected Gateway is observed there; the
   other bots' local requests are not evidence that those gateways connected.

A local request, a confirmed application flag, and a healthy connected
Gateway session are separate facts. Even when all applicable intent
prerequisites are met, role hierarchy, channel permissions, Discord member
cache completeness, local dependencies and persistence need separate checks.

If a selected bot requests a denied intent, configure that intent for its own
application in the Developer Portal or rerun setup with the optional local
request disabled. Message Content cannot be disabled with the current prefix
command design. The installer does not change application flags for you.

Discord reference: [Privileged intents](https://docs.discord.com/developers/events/gateway#privileged-intents)
and [Application flags](https://docs.discord.com/developers/resources/application#application-object-application-flags).
