# New Here squad label picker

An administrator can preview and apply server setup using
`~setupserver preview existing` followed by its exact apply token in private
Bot Logs. Existing setup remains additive. The preview describes the optional
welcome menu: Goon (male), Goonet (female), or Neither/remove. Users may select
their preferred label, switch, or clear their choice; no gender is inferred.

The menu is posted once and reused on subsequent setup runs. Buttons persist
after Goon restarts. If the message was deleted, rerunning setup replaces it.
The greeting from the character responsible for automatic Member assignment
links to the menu only if its saved message can be verified. Other character
greetings are unchanged. Startup announcements are confined to Bot Playground.

The Goons and Goonets roles must have **zero guild permissions**, no channel
permission overrides, be unmanaged and non-mentionable, and sit strictly below
Member and Staff (if Staff exists), as well as below Goon's bot role. This avoids
elevating the hierarchy of an ordinary member or bypassing access boundaries.
For an existing server where those two roles are above Member or Staff, the
additive setup still creates other missing roles but skips the picker until the
owner manually puts both labels below Member and Staff. It never silently
reorders existing labels or modifies existing role permissions.

Selection is self-only and mutually exclusive; it never assigns or removes
Member, Staff or unrelated roles. Staff assignment remains manual. Discord
role and member hierarchy still applies, and all choice responses are private
to the person clicking the button.
