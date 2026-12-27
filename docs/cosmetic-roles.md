# Cosmetic character titles and newcomer role picker

Use Goon's existing server setup preview/apply to create any missing template roles.
Existing roles and channel permissions are not edited by the additive mode.
New roles have zero permissions and are non-mentionable; staff access is
separate. The automatically managed Discord Server Booster role is reused by
setup and isn't manually assigned. Staff is assigned manually to trusted
people; normal newcomers still receive Member.

The optional welcome picker lets people identify themselves as **Goon (male)**,
**Goonet (female)**, or **Neither**. It does not infer gender from names or
avatars. Those labels do not affect access to any channel. The authorized
setup creates a single reusable menu in New Here, and newcomers are invited
to use it. A choice replaces only the other self-selected label; both are
removable. Existing role privileges, other roles and member access stay
unchanged.

## Temporary nickname titles

Each character has ten cosmetic titles. The bot selects a matching title when
a temporary character nickname is successfully applied. The title expires or
is undone alongside the nickname, and only a role that the bot actually
granted is removed. Role permissions and role hierarchy are checked; if a role
cannot be applied safely, the nickname or textual fallback can still work.
The role picker never offers these earned or temporary character titles.

| Curse | Bloom | Grimm |
| --- | --- | --- |
| Cursed | Bloom's Favorite | Grimm's Mark |
| Sushi Thief | Bloom's Sunshine | Bone Buddy |
| Chaos Magnet | Petal Pal | Graveyard Regular |
| Yarn Menace | Boba Buddy | Scythe Sidekick |
| Pillow Bandit | Flower Crown | Reaper's Apprentice |
| Catnip Chaos | Encore Star | Shadow Walker |
| Fishbait | Huggable Hero | Doom Enthusiast |
| Pawprint Fugitive | Garden Guardian | Crypt Keeper |
| Hairball Herald | Cheer Captain | Midnight Sentinel |
| Gremlin's Apprentice | Bloom's Sweetheart | Gloom Club |

Grimm's Shield and Bloom's Blessing remain two **separate** gift protections
against the daily curse; they are not nickname titles. Neon Champion remains
an earned final-boss title. All of these roles are purely cosmetic on Discord:
they cannot confer moderator privileges or unlock private channels.

Use the existing nickname commands and undo commands to test the effects on an
eligible consenting member. Discord's role hierarchy still prevents some changes
to high-ranked members or the server owner; an unapplied title is never
represented as having been successfully granted.

Startup/reconnect greetings from Grimm, Bloom and Curse belong in Bot Playground,
not New Here or ordinary general chat. Genuine join/leave greetings and the
persistent newcomer picker stay in New Here; Goon's operational status remains
in private Bot Logs.
