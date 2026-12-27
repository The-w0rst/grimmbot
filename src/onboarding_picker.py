"""Persistent, self-only cosmetic onboarding role picker for the welcome channel."""
import asyncio
from contextlib import closing
from dataclasses import dataclass
import logging
import os
from pathlib import Path
import sqlite3
from weakref import WeakValueDictionary

import discord

from src import server_layout, arrival_gate

DB_PATH = Path(__file__).resolve().parents[1] / "config" / "onboarding_picker.sqlite3"
ROLE_NAMES = ("Goons", "Goonets")
MENU_TITLE = "**Choose your squad role (optional)**"
MENU_TEXT = (
    MENU_TITLE + "\nChoose Goon (male), Goonet (female), or Neither below. "
    "Pick the label you prefer; you can change your choice or remove both at any time. "
    "These are cosmetic roles only, and do not change your Member access."
)
ARRIVAL_MENU_TEXT = (
    MENU_TITLE + "\nChoose Goon (male) or Goonet (female) to unlock member channels directly and leave arrival-only New Here. "
    "Pick the label you prefer; no gender is inferred. Neither keeps new arrivals here, or keeps your current role "
    "and access for established members. You can change your choice later."
)
CUSTOM_IDS = {"goon-squad:onboard:goon", "goon-squad:onboard:goonet", "goon-squad:onboard:neither"}
logger = logging.getLogger(__name__)


class PickerError(RuntimeError):
    """A safe explanation of why the optional picker could not be configured."""


@dataclass(frozen=True)
class Binding:
    guild_id: int
    channel_id: int
    message_id: int
    bot_id: int
    goons_id: int
    goonets_id: int


class PickerStore:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else DB_PATH

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path)
        if os.name != "nt":
            self.path.chmod(0o600)
        db.execute("""
            CREATE TABLE IF NOT EXISTS onboarding_picker (
                guild_id INTEGER PRIMARY KEY,
                channel_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                bot_id INTEGER NOT NULL,
                goons_id INTEGER NOT NULL,
                goonets_id INTEGER NOT NULL
            )
        """)
        return db

    def _read(self):
        return sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)

    def get(self, guild_id):
        if not self.path.exists():
            return None
        with closing(self._read()) as db:
            row = db.execute("SELECT * FROM onboarding_picker WHERE guild_id = ?", (guild_id,)).fetchone()
            return Binding(*row) if row else None

    def all(self):
        if not self.path.exists():
            return []
        with closing(self._read()) as db:
            return [Binding(*row) for row in db.execute("SELECT * FROM onboarding_picker")]

    def put(self, binding):
        with closing(self._connect()) as db, db:
            db.execute("""
                INSERT INTO onboarding_picker VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET
                  channel_id = excluded.channel_id, message_id = excluded.message_id,
                  bot_id = excluded.bot_id, goons_id = excluded.goons_id, goonets_id = excluded.goonets_id
            """, (binding.guild_id, binding.channel_id, binding.message_id, binding.bot_id,
                  binding.goons_id, binding.goonets_id))

    def forget(self, guild_id, channel_id, message_id):
        if not self.path.exists():
            return
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM onboarding_picker WHERE guild_id = ? AND channel_id = ? AND message_id = ?",
                       (guild_id, channel_id, message_id))


@dataclass(frozen=True)
class PickerPlan:
    channel_name: str
    channel_id: int
    existing: Binding | None
    hierarchy_notice: bool = False

    def display(self):
        notice = (" Current labels are above a moderation boundary; setup will leave them unchanged and skip the "
                  "picker if unsafe after layout. Move them below Member and Staff manually." if self.hierarchy_notice else "")
        return (
            f"Welcome role menu in #{self.channel_name}: verify/reuse the one existing menu, or post one "
            "if absent; no duplicate if an old menu is still in another channel. Buttons: Goon (male), "
            "Goonet (female), Neither / keep current. Legacy Member access stays until a confirmed choice; Staff remains manual." + notice
        )


def _menu_marker(message, bot_id):
    return message.author.id == bot_id and message.content.startswith(MENU_TITLE)


def valid_menu(message, bot_id):
    if not _menu_marker(message, bot_id):
        return False
    components = [button.custom_id for row in message.components for button in getattr(row, "children", ())
                  if getattr(button, "custom_id", None) is not None]
    return set(components) == CUSTOM_IDS and len(components) == len(CUSTOM_IDS)


def _role_snapshot(guild, roles, channels, role_ids, promotion=False):
    if guild.me is None or not guild.me.guild_permissions.manage_roles:
        raise PickerError("Goon needs Manage Roles for the cosmetic picker.")
    top = next((role for role in roles if role.id == guild.me.top_role.id), None)
    members = [role for role in roles if role.name.casefold() == "member"]
    staff = [role for role in roles if role.name.casefold() == "staff"]
    if len(members) != 1 or len(staff) > 1:
        raise PickerError("An unambiguous Member role and, if present, Staff role are required for safe hierarchy.")
    boundaries = members + staff
    selected = []
    for name, expected_id in zip(ROLE_NAMES, role_ids):
        matches = [role for role in roles if role.name.casefold() == name.casefold()]
        if len(matches) != 1 or matches[0].id != expected_id:
            raise PickerError(f"Exactly one unchanged {name} role is required.")
        role = matches[0]
        if (role.guild.id != guild.id or role.managed or role.is_default() or role.mentionable
                or role.permissions.value != 0 or top is None or role >= top):
            raise PickerError(f"{name} must be permissionless, non-mentionable, unmanaged and below Goon's role.")
        if any(role >= boundary for boundary in boundaries):
            raise PickerError("Move both Goons and Goonets below Member and Staff (if present) manually before enabling the picker.")
        for channel in channels:
            allow, deny = channel.overwrites_for(role).pair()
            if not promotion and (allow.value or deny.value):
                raise PickerError(f"{name} must not have any channel permission overrides.")
        selected.append(role)
    return tuple(selected), top


def _welcome_channel(guild, channels, channel_id):
    channel = next((item for item in channels if item.id == channel_id), None)
    if channel is None or channel.guild.id != guild.id or channel.type not in (
            discord.ChannelType.text, discord.ChannelType.news):
        raise PickerError("The configured welcome text channel is unavailable.")
    ordinary = channel.permissions_for(guild.default_role)
    bot_perms = channel.permissions_for(guild.me)
    if not (ordinary.view_channel and ordinary.read_message_history
            and bot_perms.view_channel and bot_perms.read_message_history and bot_perms.send_messages):
        raise PickerError("Newcomers must be able to read the welcome channel, and Goon must be able to post there.")
    return channel


def _member_role_ids(member):
    # Discord.py 2.5.2 Member.roles resolves through the gateway role cache.
    # Raw membership snowflakes from the freshly fetched member also cover a
    # role added moments before the cache observed it.
    raw = getattr(member, "_roles", None)
    ids = set(raw) if raw is not None else {role.id for role in member.roles}
    return ids | {member.guild.id}


class PickerView(discord.ui.View):
    def __init__(self, service, guild_id):
        super().__init__(timeout=None)
        self.service, self.guild_id = service, guild_id

    @discord.ui.button(label="Goon (male)", style=discord.ButtonStyle.primary, custom_id="goon-squad:onboard:goon")
    async def goon(self, interaction, button):
        await self.service.choose(interaction, self.guild_id, "goon")

    @discord.ui.button(label="Goonet (female)", style=discord.ButtonStyle.success, custom_id="goon-squad:onboard:goonet")
    async def goonet(self, interaction, button):
        await self.service.choose(interaction, self.guild_id, "goonet")

    @discord.ui.button(label="Neither / keep current", style=discord.ButtonStyle.secondary, custom_id="goon-squad:onboard:neither")
    async def neither(self, interaction, button):
        await self.service.choose(interaction, self.guild_id, "neither")


class PickerService:
    def __init__(self, bot, store=None):
        self.bot = bot
        self.store = store if store is not None else PickerStore()
        self._views = {}
        self._member_locks = WeakValueDictionary()
        self._setup_locks = WeakValueDictionary()

    async def plan(self, guild, template, mode):
        if not set(ROLE_NAMES).issubset(template["roles"]):
            return None
        specs = [(category, spec) for category, entries in template["categories"].items() for spec in entries
                 if spec.get("key") == "welcome" and spec.get("type") == "text"]
        if not specs:
            return None
        if len(specs) != 1:
            raise PickerError("The template has multiple welcome text channels.")
        category, spec = specs[0]
        name = spec["name"]
        channel = (server_layout.scoped_channel(guild, "text", name, category) if mode in server_layout.MANAGED_MODES
                   else server_layout.unique_named(guild.text_channels, name))
        existing = await asyncio.to_thread(self.store.get, guild.id)
        labels = [role for role in guild.roles if role.name.casefold() in {"goons", "goonets"}]
        boundaries = [role for role in guild.roles if role.name.casefold() in {"member", "staff"}]
        hierarchy_notice = any(label >= boundary for label in labels for boundary in boundaries)
        return PickerPlan(name, channel.id if channel else 0, existing, hierarchy_notice)

    def _register(self, binding, view=None):
        old = self._views.get(binding.guild_id)
        if old and old[0] == binding.message_id and not old[1].is_finished():
            if view is None or view is old[1]:
                return
        if old:
            old[1].stop()
        view = view or PickerView(self, binding.guild_id)
        self.bot.add_view(view, message_id=binding.message_id)
        self._views[binding.guild_id] = (binding.message_id, view)

    async def restore(self):
        try:
            for binding in await asyncio.to_thread(self.store.all):
                self._register(binding)
        except (OSError, sqlite3.Error):
            logger.warning("Welcome role picker storage unavailable; run setup to recover it.")

    def stop(self):
        for _, view in self._views.values():
            view.stop()
        self._views.clear()

    async def ensure(self, guild, layout):
        """Run only after an approved setup and its configured channel mapping."""
        lock = self._setup_locks.setdefault(guild.id, asyncio.Lock())
        async with lock:
            return await self._ensure(guild, layout)

    async def _ensure(self, guild, layout):
        try:
            channel_id = layout["channels"]["welcome"]
            role_ids = tuple(layout["roles"][name] for name in ROLE_NAMES)
            roles, channels = await guild.fetch_roles(), await guild.fetch_channels()
            gate = layout.get("arrival_gate", {})
            promotion = gate.get("version") == arrival_gate.VERSION
            _role_snapshot(guild, roles, channels, role_ids, promotion=promotion)
            if arrival_gate.NAME in layout["roles"] and not promotion:
                raise PickerError("Arrival access is not verified. Run setup again before enabling the welcome picker.")
            if promotion:
                arrival_gate.validate(guild, roles, channels, gate, layout["channels"], require_system_channel=False)
            menu_text = ARRIVAL_MENU_TEXT if promotion else MENU_TEXT
            channel = _welcome_channel(guild, channels, channel_id)
            previous = await asyncio.to_thread(self.store.get, guild.id)
            message = None
            if previous:
                old_channel = next((item for item in channels if item.id == previous.channel_id), None)
                if old_channel is None:
                    try:
                        old_channel = await guild.fetch_channel(previous.channel_id)
                    except discord.NotFound:
                        pass
                if old_channel:
                    try:
                        message = await old_channel.fetch_message(previous.message_id)
                    except discord.NotFound:
                        pass
                    if message is not None:
                        if previous.channel_id != channel.id:
                            raise PickerError("An onboarding menu still exists in another channel. Remove it before posting a replacement.")
                        if not valid_menu(message, guild.me.id):
                            raise PickerError("The saved onboarding message is not a valid Goon menu; ask staff to review it.")
            if message is None:
                # Recover an unrecorded bot menu, e.g. after an interruption between
                # posting and storing its message ID. Only compare bot-owned markers.
                found = [item async for item in channel.history(limit=None) if _menu_marker(item, guild.me.id)]
                if len(found) > 1 or (found and not valid_menu(found[0], guild.me.id)):
                    raise PickerError("Conflicting onboarding menus exist. Ask staff to review them before creating another.")
                message = found[0] if found else None
            view = None
            posted = message is None
            if posted:
                view = PickerView(self, guild.id)
                message = await channel.send(menu_text, view=view, allowed_mentions=discord.AllowedMentions.none())
            elif message.content != menu_text:
                # Explicit approved setup may refresh the existing bot-owned
                # message in place; never post a second chooser just to update text.
                replacement = PickerView(self, guild.id)
                message = await message.edit(content=menu_text, view=replacement,
                                             allowed_mentions=discord.AllowedMentions.none())
                view = replacement
            binding = Binding(guild.id, channel.id, message.id, guild.me.id, *role_ids)
            try:
                await asyncio.to_thread(self.store.put, binding)
            except (OSError, sqlite3.Error):
                if view is not None:
                    view.stop()
                if posted:
                    try:
                        await message.delete()
                    except discord.HTTPException:
                        pass  # Next setup can recover the bot-owned marker instead of duplicating it.
                raise PickerError("The welcome menu mapping could not be saved. Re-run setup to recover it.") from None
            self._register(binding, view)
            return f"Welcome role menu {'posted' if posted else 'reused'} in #{channel.name}."
        except (KeyError, OSError, arrival_gate.GateError, sqlite3.Error, discord.HTTPException) as exc:
            raise PickerError("The welcome menu could not be verified or configured. Check channel permissions and rerun setup.") from exc

    async def forget_messages(self, guild_id, channel_id, message_ids):
        if guild_id is None:
            return
        try:
            binding = await asyncio.to_thread(self.store.get, guild_id)
            if binding is None or binding.channel_id != channel_id or binding.message_id not in message_ids:
                return
            await asyncio.to_thread(self.store.forget, guild_id, channel_id, binding.message_id)
            old = self._views.get(guild_id)
            if old and old[0] == binding.message_id:
                old[1].stop()
                self._views.pop(guild_id, None)
        except (OSError, sqlite3.Error):
            logger.warning("Could not forget deleted welcome menu")

    async def choose(self, interaction, guild_id, choice):
        try:
            await interaction.response.defer(ephemeral=True, thinking=True)
        except discord.HTTPException:
            return
        guild = interaction.guild
        user = interaction.user
        if guild is None or guild.id != guild_id or user.bot:
            result = "This role picker is only for your own server membership."
        else:
            key = (guild_id, user.id)
            lock = self._member_locks.setdefault(key, asyncio.Lock())
            async with lock:
                try:
                    result = await self._choose(interaction, choice)
                except (PickerError, arrival_gate.GateError) as exc:
                    result = str(exc)
                except (OSError, ValueError, sqlite3.Error, discord.HTTPException):
                    result = "Discord could not finish the choice. Your selection can be retried safely; ask staff if access is still pending."
        try:
            await interaction.followup.send(result, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            pass

    async def _choose(self, interaction, choice):
        guild, user = interaction.guild, interaction.user
        binding = await asyncio.to_thread(self.store.get, guild.id)
        state = server_layout.read_state().get(str(guild.id), {})
        configured = state.get("channels", {}).get("welcome")
        if (binding is None or guild.me is None or interaction.message is None
                or binding.bot_id != guild.me.id or binding.channel_id != interaction.channel_id
                or binding.channel_id != configured or binding.message_id != interaction.message.id
                or not valid_menu(interaction.message, binding.bot_id)):
            raise PickerError("This menu is no longer active. Ask staff to run the welcome setup.")
        if choice not in {"goon", "goonet", "neither"} or user.id in {guild.owner_id, guild.me.id}:
            raise PickerError("Goon cannot safely manage these roles for your account. Ask the server owner to assign them manually.")
        member = await guild.fetch_member(user.id)
        if member.id != user.id or member.guild.id != guild.id or member.bot:
            raise PickerError("This role picker is only for your own server membership.")
        roles, channels = await guild.fetch_roles(), await guild.fetch_channels()
        gate = state.get("arrival_gate", {})
        promotion = gate.get("version") == arrival_gate.VERSION
        labels, top = _role_snapshot(guild, roles, channels, (binding.goons_id, binding.goonets_id), promotion=promotion)
        if arrival_gate.NAME in state.get("roles", {}) and not promotion:
            raise PickerError("Arrival setup is not verified; ask staff to run setup again.")
        newcomer = ordinary = None
        if promotion:
            if interaction.message.content != ARRIVAL_MENU_TEXT:
                raise PickerError("This welcome menu needs to be refreshed by setup before it can grant access.")
            newcomer, ordinary, top = arrival_gate.validate(guild, roles, channels, gate, state["channels"])
        channel = _welcome_channel(guild, channels, binding.channel_id)
        if not channel.permissions_for(member).view_channel:
            raise PickerError("You do not have access to this welcome menu.")
        current_ids = _member_role_ids(member)
        fresh_roles = {role.id: role for role in roles}
        if not current_ids.issubset(fresh_roles) or any(fresh_roles[role_id] >= top for role_id in current_ids):
            raise PickerError("Goon cannot safely manage roles above its own role. Ask staff.")
        wanted = None if choice == "neither" else labels[0 if choice == "goon" else 1]
        if not promotion and wanted is not None and wanted.id not in current_ids and not any(
                fresh_roles[role_id] >= wanted for role_id in current_ids):
            raise PickerError("Wait until your Member role is assigned before choosing a cosmetic label, or ask staff.")
        if promotion:
            if wanted is None:
                if current_ids.intersection({ordinary.id, *(role.id for role in labels)}):
                    return "Neither selected; your current role and access are unchanged."
                return "Neither selected; your access stays in New Here. Choose Goon or Goonet whenever you want to join the member channels."
            # Never remove the last access role before the replacement is confirmed.
            if wanted.id not in current_ids:
                await arrival_gate.current_gate(guild)
                await member.add_roles(wanted, reason="Member selected their own squad access role")
            latest = await guild.fetch_member(member.id)
            if wanted.id not in _member_role_ids(latest):
                raise PickerError("Your selected role has not been confirmed yet. Retry your choice.")
            # Revalidate live access before removing legacy/old roles.
            await arrival_gate.current_gate(guild)
            for role in (*labels, ordinary, newcomer):
                if role.id != wanted.id and role.id in _member_role_ids(latest):
                    await latest.remove_roles(role, reason="Member completed squad access selection")
            return f"Your chosen role is {wanted.name}. Member channels are ready."
        # Legacy non-gated custom templates keep cosmetic-only behavior.
        for role in labels:
            if role.id in current_ids and (wanted is None or role.id != wanted.id):
                await member.remove_roles(role, reason="Member chose their own cosmetic squad label")
        if wanted is not None and wanted.id not in current_ids:
            await member.add_roles(wanted, reason="Member chose their own cosmetic squad label")
        return ("Both optional squad labels are cleared. Your existing access is unchanged." if wanted is None
                else f"Your chosen cosmetic role is {wanted.name}. Your existing access is unchanged.")


async def welcome_menu_link(guild, channel, store=None):
    """Only direct a newcomer to a currently verifiable saved picker."""
    if channel is None:
        return None
    store = store if store is not None else PickerStore()
    try:
        binding = await asyncio.to_thread(store.get, guild.id)
        if binding is None or binding.channel_id != channel.id:
            return None
        state = server_layout.read_state().get(str(guild.id), {})
        configured = state.get("channels", {}).get("welcome")
        if configured != binding.channel_id or state.get("arrival_gate", {}).get("version") != arrival_gate.VERSION:
            return None
        message = await channel.fetch_message(binding.message_id)
        return message.jump_url if valid_menu(message, binding.bot_id) and message.content == ARRIVAL_MENU_TEXT else None
    except (OSError, ValueError, sqlite3.Error, discord.HTTPException):
        return None
