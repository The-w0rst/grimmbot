# Cosmetic character titles and newcomer role picker

Use Goon's existing server setup preview/apply to create missing template roles.
The optional Newcomer gate is separate from the thirty character titles.
New ordinary roles have zero server permission bits; the confirmed channel
overwrites determine regular access. Existing channel changes are explicitly
previewed and allowed only when a complete roster proves no existing readable
human loses access. Unsafe migration is blocked and private Staff/Royalty
channels are never widened. The automatically managed Discord Server Booster
role is reused by setup and isn't manually assigned. Staff is assigned manually
to trusted people.

If existing ordinary access roles need normalization, Goon explicitly
previews manageable, permissionless Goons/Goonets position corrections below
Goon, Staff and any legacy Member role and above Newcomer. The relative order
of unrelated roles stays unchanged. It can preview removing Create Guild
Expressions, Mention Everyone and Create Events from the @everyone baseline,
while preserving all other permission bits. Goon backs up existing role and
access state before confirmed apply. Unsafe elevated or unmanageable roles
and other conflicts block setup; no unreviewed custom privilege cleanup is
performed.

The persistent welcome picker lets people choose **Goons** or **Goonets** as
their ordinary access role, or **Neither**. It does not infer gender from names
or avatars. Goons and Goonets are **not cosmetic titles**: they directly unlock
ordinary member channels in the confirmed layout. New arrivals receive
Newcomer and may read only New Here until they choose. The picker verifies
that the selected access role was granted before removing Newcomer, the
other access role or legacy Member. No separate Member role is granted to a
new arrival. Existing legacy Member holders keep access until they choose
Goons/Goonets. Neither preserves existing access, or keeps an arrival-only
newcomer waiting. Setup never mass-resets existing users' roles. See the
[onboarding guide](onboarding_picker.md) for role and channel requirements.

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
