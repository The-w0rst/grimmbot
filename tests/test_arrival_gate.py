import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from cogs.server_setup_cog import ServerSetupCog
from cogs.reaction_roles_cog import PROTECTED_NAMES, member_visible
from cogs import welcome_cog
from src import arrival_gate as ag, onboarding_picker as picker, server_layout as layout
from src.member_channels import member_readable, ordinary_roles, pending_arrival


class Role:
    def __init__(self, guild, id_, name, position, perms=None):
        self.guild, self.id, self.name, self.position = guild, id_, name, position
        self.permissions = perms or discord.Permissions.none()
        self.managed = False
        self.mentionable = False

    def __ge__(self, other):
        return self.position >= other.position

    def is_default(self):
        return self.id == self.guild.id


class Member:
    def __init__(self, guild, id_, roles, admin=False, bot=False):
        self.guild, self.id, self.roles, self.bot = guild, id_, list(roles), bot
        self.display_name = f"user-{id_}"
        self.guild_permissions = discord.Permissions.all() if admin else discord.Permissions.none()
        self.events = []
        self.add_roles = AsyncMock(side_effect=self._add)
        self.remove_roles = AsyncMock(side_effect=self._remove)

    @property
    def top_role(self):
        return max(self.roles, default=self.guild.default_role, key=lambda role: role.position)

    async def _add(self, role, **kwargs):
        self.events.append(("add", role.name))
        if role not in self.roles:
            self.roles.append(role)

    async def _remove(self, role, **kwargs):
        self.events.append(("remove", role.name))
        if role in self.roles:
            self.roles.remove(role)


class Channel:
    def __init__(self, guild, id_, name, category, *, kind=discord.ChannelType.text, overwrites=None):
        self.guild, self.id, self.name, self.category, self.type = guild, id_, name, category, kind
        self.category_id = category.id if category else None
        self.overwrites = overwrites or {}
        self.messages = {}
        self.next_id = 300
        self.send = AsyncMock(side_effect=self._send)
        self.fetch_message = AsyncMock(side_effect=self._fetch)
        self.set_permissions = AsyncMock(side_effect=self._set_permissions)

    def overwrites_for(self, target):
        old = self.overwrites.get(target, discord.PermissionOverwrite())
        return discord.PermissionOverwrite.from_pair(*old.pair())

    def permissions_for(self, obj):
        guild = self.guild
        if isinstance(obj, Member) and (obj.id == guild.owner_id or obj.guild_permissions.administrator):
            return discord.Permissions.all()
        roles = [obj] if isinstance(obj, Role) else obj.roles
        default = guild.default_role
        base = discord.Permissions(default.permissions.value)
        for role in roles:
            base.value |= role.permissions.value
        if base.administrator:
            return discord.Permissions.all()
        allow, deny = self.overwrites_for(default).pair()
        base.handle_overwrite(allow.value, deny.value)
        allowed = denied = 0
        for role in roles:
            if role != default:
                a, d = self.overwrites_for(role).pair()
                allowed |= a.value
                denied |= d.value
        base.handle_overwrite(allowed, denied)
        if isinstance(obj, Member):
            allow, deny = self.overwrites_for(obj).pair()
            base.handle_overwrite(allow.value, deny.value)
        return base

    async def _set_permissions(self, role, *, overwrite, reason):
        self.overwrites[role] = overwrite

    async def _send(self, content, *, view=None, **kwargs):
        if view is None:
            return NS()
        id_ = self.next_id
        self.next_id += 1
        message = NS(id=id_, author=NS(id=self.guild.me.id), content=content,
                     components=[NS(children=[NS(custom_id=button.custom_id) for button in view.children])],
                     jump_url=f"https://discord.com/channels/{self.guild.id}/{self.id}/{id_}", delete=AsyncMock())

        async def edit(*, content, view, **kwargs):
            message.content = content
            message.components = [NS(children=[NS(custom_id=button.custom_id) for button in view.children])]
            return message

        message.edit = AsyncMock(side_effect=edit)
        self.messages[id_] = message
        return message

    async def _fetch(self, id_):
        if id_ not in self.messages:
            raise discord.NotFound(NS(status=404, reason="missing"), "missing")
        return self.messages[id_]

    async def history(self, limit=None):
        for message in self.messages.values():
            yield message


@pytest.fixture
def world(tmp_path, monkeypatch):
    guild = NS(id=10, owner_id=11, name="Test")
    default = Role(guild, 10, "@everyone", 0, discord.Permissions(view_channel=True, read_message_history=True, send_messages=True))
    newcomer = Role(guild, 12, "Newcomer", 1)
    goons, goonets = Role(guild, 13, "Goons", 2), Role(guild, 14, "Goonets", 3)
    member_role, staff, royalty = Role(guild, 15, "Member", 4), Role(guild, 16, "Staff", 6), Role(guild, 17, "Royalty", 5)
    top = Role(guild, 18, "Goon bot", 10)
    guild.default_role = default
    guild.roles = [default, goons, goonets, member_role, staff, royalty, top]  # Newcomer will be created via setup.
    guild.me = Member(guild, 19, [top], admin=True, bot=True)
    owner = Member(guild, 11, [staff], admin=True)
    established = Member(guild, 20, [member_role])
    royal = Member(guild, 21, [royalty, member_role])
    pending = Member(guild, 22, [])
    guild.members = [guild.me, owner, established, royal]
    guild.member_count = len(guild.members)
    guild.chunked = True
    history = {member.id: member for member in [*guild.members, pending]}
    guild.fetch_member = AsyncMock(side_effect=lambda id_: history[id_])
    guild.fetch_roles = AsyncMock(side_effect=lambda: list(guild.roles))
    intake = NS(id=30, name="Intake", position=0)
    gen = NS(id=31, name="Gen pop", position=1)
    royalcat = NS(id=32, name="Royalty", position=2)
    logs_cat = NS(id=33, name="Bot management", position=3)
    guild.categories = [intake, gen, royalcat, logs_cat]
    welcome = Channel(guild, 40, "new-here", intake, overwrites={
        default: discord.PermissionOverwrite(view_channel=True, read_message_history=True, send_messages=False),
        staff: discord.PermissionOverwrite(view_channel=True, send_messages=True),
    })
    general = Channel(guild, 41, "non-gooning", gen, overwrites={
        default: discord.PermissionOverwrite(view_channel=False),
        member_role: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        staff: discord.PermissionOverwrite(view_channel=True),
    })
    # This non-template channel is initially public but has independent role-level
    # allows for every existing non-owner, providing proof that a deny preserves access.
    custom = Channel(guild, 42, "custom-forum", gen, kind=discord.ChannelType.forum, overwrites={
        member_role: discord.PermissionOverwrite(view_channel=True), staff: discord.PermissionOverwrite(view_channel=True),
    })
    private = Channel(guild, 43, "royalty-chat", royalcat, overwrites={
        default: discord.PermissionOverwrite(view_channel=False),
        royalty: discord.PermissionOverwrite(view_channel=True),
        staff: discord.PermissionOverwrite(view_channel=True),
    })
    logs = Channel(guild, 44, "bot-logs", logs_cat, overwrites={
        default: discord.PermissionOverwrite(view_channel=False), staff: discord.PermissionOverwrite(view_channel=True),
    })
    guild.channels = [welcome, general, custom, private, logs]
    guild.text_channels = [welcome, general, private, logs]
    guild.voice_channels = []
    guild.fetch_channels = AsyncMock(side_effect=lambda: list(guild.channels))
    guild.get_channel = lambda id_: next((channel for channel in guild.channels if channel.id == id_), None)
    guild.system_channel = welcome
    guild.create_role = AsyncMock(side_effect=lambda **kwargs: (guild.roles.append(newcomer) or newcomer))
    guild.edit = AsyncMock()

    template = {"server_name": "Test", "roles": ["Member", "Goons", "Goonets", "Royalty", "Staff", "Newcomer"],
                "categories": {"Intake": [{"key": "welcome", "name": "new-here", "type": "text", "access": "welcome"}],
                               "Gen pop": [{"key": "non-gooning", "name": "non-gooning", "type": "text", "access": "members"}],
                               "Royalty": [{"key": "royalty-chat", "name": "royalty-chat", "type": "text", "access": "royalty"}],
                               "Bot management": [{"key": "bot-logs", "name": "bot-logs", "type": "text", "access": "staff"}]}}
    monkeypatch.setattr(layout, "STATE_PATH", tmp_path / "guild_layouts.json")
    monkeypatch.setattr(layout, "ACCESS_BACKUP_PATH", tmp_path / "access-backups.json")
    monkeypatch.setattr(layout, "read_template", lambda: template)
    monkeypatch.setattr(ag, "audit_action", Mock(return_value=True))
    monkeypatch.setattr(picker, "DB_PATH", tmp_path / "picker.sqlite3")
    store = picker.PickerStore()
    bot = NS(add_view=Mock())
    service = picker.PickerService(bot, store)
    cog = ServerSetupCog(bot, service)
    ctx = NS(guild=guild, author=owner, prefix="~", send=AsyncMock())
    return NS(guild=guild, newcomer=newcomer, member_role=member_role, goons=goons, goonets=goonets, staff=staff,
              royalty=royalty, owner=owner, established=established, royal=royal, pending=pending, welcome=welcome,
              general=general, custom=custom, private=private, logs=logs, cog=cog, ctx=ctx, bot=bot, store=store,
              service=service, template=template, default=default)


async def configure(world):
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    preview = world.cog.pending[world.guild.id]
    await world.cog.apply.callback(world.cog, world.ctx, preview.token)
    assert str(world.guild.id) in layout.read_state(), [call.args[0] for call in world.ctx.send.await_args_list]
    state = layout.read_state()[str(world.guild.id)]
    assert state["arrival_gate"]["version"] == ag.VERSION
    return world.store.get(world.guild.id)


def interaction(world, member, binding):
    return NS(guild=world.guild, user=member, channel_id=world.welcome.id,
              message=world.welcome.messages[binding.message_id],
              response=NS(defer=AsyncMock()), followup=NS(send=AsyncMock()))


@pytest.mark.asyncio
async def test_actual_setup_previews_exact_overwrites_preserves_existing_access_and_audits(world):
    before = {(member.id, channel.id): channel.permissions_for(member).view_channel
              for member in (world.established, world.royal) for channel in world.guild.channels}
    binding = await configure(world)
    assert binding is not None and layout.ACCESS_BACKUP_PATH.exists()
    output = " ".join(call.args[0] for call in world.ctx.send.await_args_list)
    assert "Arrival access #custom-forum" in output and "@everyone View Channel deny" in output
    assert "Arrival access #new-here" in output and "Newcomer read-only" in output
    assert "Arrival gate verified" in output
    assert all(channel.permissions_for(member).view_channel == before[member.id, channel.id]
               for member in (world.established, world.royal) for channel in world.guild.channels)
    assert not world.private.permissions_for(world.member_role).view_channel
    assert world.private.permissions_for(world.royalty).view_channel
    assert world.logs.permissions_for(world.staff).view_channel
    for channel in world.guild.channels:
        expected = channel is world.welcome
        assert channel.permissions_for(world.default).view_channel is expected
        assert channel.permissions_for(world.newcomer).view_channel is expected
    assert not world.welcome.permissions_for(world.newcomer).send_messages
    assert world.established.events == world.royal.events == world.pending.events == []
    assert any(call.args[0] == "arrival_everyone_overwrite" for call in ag.audit_action.call_args_list)
    assert world.welcome.messages[binding.message_id].content == picker.ARRIVAL_MENU_TEXT
    first = world.store.get(world.guild.id)
    assert await configure(world) == first
    world.welcome.send.assert_awaited_once()


@pytest.mark.asyncio
async def test_setup_blocks_if_existing_human_would_lose_access(world):
    # A human who relied on @everyone in an old public channel cannot be silently gated.
    stranger = Member(world.guild, 25, [])
    world.guild.members.append(stranger)
    world.guild.member_count += 1
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    assert world.guild.id not in world.cog.pending
    output = " ".join(call.args[0] for call in world.ctx.send.await_args_list)
    assert "#custom-forum would hide from" in output and "Nothing will change" in output
    world.guild.create_role.assert_not_awaited()
    for channel in world.guild.channels:
        channel.set_permissions.assert_not_awaited()


@pytest.mark.asyncio
async def test_setup_blocks_if_roster_unverifiable_or_private_member_leak(world):
    world.guild.chunked = False

    async def unavailable(*args, **kwargs):
        raise discord.ClientException("intent unavailable")
        yield None  # pragma: no cover

    world.guild.fetch_members = unavailable
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    assert world.guild.id not in world.cog.pending
    assert "Cannot verify existing members" in world.ctx.send.await_args.args[0]
    world.guild.chunked = True
    world.private.overwrites[world.member_role] = discord.PermissionOverwrite(view_channel=True)
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    assert world.guild.id not in world.cog.pending
    assert "Member role can view private" in world.ctx.send.await_args.args[0]


@pytest.mark.asyncio
async def test_default_role_with_elevated_permissions_blocks_gate(world):
    world.default.permissions.manage_roles = True
    plan = await ag.plan(world.guild, world.template, layout.plan_layout(world.guild, world.template, "existing"), "existing")
    assert any("@everyone has elevated permissions" in blocker for blocker in plan.blockers)
    for channel in world.guild.channels:
        channel.set_permissions.assert_not_awaited()


@pytest.mark.asyncio
async def test_join_then_picker_promotes_only_after_choice_and_replay_clear_preserve_member(world):
    binding = await configure(world)
    await ag.assign_newcomer(world.pending)
    assert world.pending.events == [("add", "Newcomer")]
    await ag.assign_newcomer(world.established)
    await ag.assign_newcomer(world.royal)
    assert world.established.events == world.royal.events == []
    click = interaction(world, world.pending, binding)
    await world.service.choose(click, world.guild.id, "neither")
    assert world.pending.events == [("add", "Newcomer")] and "stays in New Here" in click.followup.send.await_args.args[0]
    await world.service.choose(interaction(world, world.pending, binding), world.guild.id, "goon")
    assert world.pending.events == [("add", "Newcomer"), ("add", "Goons"), ("remove", "Newcomer")]
    assert world.general.permissions_for(world.pending).view_channel
    assert not world.private.permissions_for(world.pending).view_channel
    await world.service.choose(interaction(world, world.pending, binding), world.guild.id, "goon")
    assert len(world.pending.events) == 3
    await world.service.choose(interaction(world, world.pending, binding), world.guild.id, "goonet")
    await world.service.choose(interaction(world, world.pending, binding), world.guild.id, "neither")
    assert world.pending.roles == [world.goonets]
    assert world.pending.events[-2:] == [("add", "Goonets"), ("remove", "Goons")]
    await world.service.choose(interaction(world, world.royal, binding), world.guild.id, "goonet")
    assert world.royal.roles == [world.royalty, world.goonets]


@pytest.mark.asyncio
async def test_failed_join_assignment_is_still_gated_and_restart_picker_can_recover(world):
    binding = await configure(world)
    world.pending.add_roles.side_effect = discord.Forbidden(NS(status=403, reason="denied"), "denied")
    await ag.assign_newcomer(world.pending)
    assert world.pending.roles == [] and not world.general.permissions_for(world.pending).view_channel
    world.pending.add_roles.side_effect = world.pending._add
    world.service.stop()
    restarted = picker.PickerService(world.bot, picker.PickerStore(world.store.path))
    await restarted.restore()
    view = world.bot.add_view.call_args.args[0]
    button = next(button for button in view.children if button.custom_id.endswith(":goon"))
    click = interaction(world, world.pending, binding)
    await button.callback(click)
    assert world.pending.roles == [world.goons]
    assert click.followup.send.await_args.kwargs["ephemeral"]
    restarted.stop()


@pytest.mark.asyncio
async def test_partial_promotion_retries_without_leaking_member_access(world):
    binding = await configure(world)
    await ag.assign_newcomer(world.pending)

    async def fail_member(role, **kwargs):
        if role == world.goonets:
            raise discord.Forbidden(NS(status=403, reason="denied"), "denied")
        await world.pending._add(role, **kwargs)

    world.pending.add_roles.side_effect = fail_member
    await world.service.choose(interaction(world, world.pending, binding), world.guild.id, "goonet")
    assert world.pending.roles == [world.newcomer]
    assert not world.general.permissions_for(world.pending).view_channel
    world.pending.add_roles.side_effect = world.pending._add
    await world.service.choose(interaction(world, world.pending, binding), world.guild.id, "goonet")
    assert world.pending.roles == [world.goonets]


@pytest.mark.asyncio
async def test_concurrent_join_recovery_and_clicks_cannot_leave_arrival_role(world):
    binding = await configure(world)
    started, release = asyncio.Event(), asyncio.Event()

    async def delayed(role, **kwargs):
        if role == world.newcomer:
            started.set()
            await release.wait()
        await world.pending._add(role, **kwargs)

    world.pending.add_roles.side_effect = delayed
    joined = asyncio.create_task(ag.assign_newcomer(world.pending))
    await asyncio.wait_for(started.wait(), 2)
    await asyncio.gather(
        world.service.choose(interaction(world, world.pending, binding), world.guild.id, "goon"),
        world.service.choose(interaction(world, world.pending, binding), world.guild.id, "goonet"),
    )
    release.set()
    await asyncio.wait_for(joined, 2)
    assert world.pending.roles == [world.goonets]
    assert len([event for event in world.pending.events if event == ("add", "Member")]) == 0


@pytest.mark.asyncio
async def test_unsafe_gate_or_missing_picker_never_auto_grants_member(world):
    await ag.assign_newcomer(world.pending)
    assert not world.pending.events
    binding = await configure(world)
    # A newly public channel after setup invalidates the verified gate.
    world.general.overwrites.pop(world.default)
    await ag.assign_newcomer(world.pending)
    await world.service.choose(interaction(world, world.pending, binding), world.guild.id, "goon")
    assert not world.pending.events
    world.general.overwrites[world.default] = discord.PermissionOverwrite(view_channel=False)
    world.welcome.messages.pop(binding.message_id)
    await ag.assign_newcomer(world.pending)
    assert world.pending.roles == [world.newcomer]
    assert await picker.welcome_menu_link(world.guild, world.welcome, store=world.store) is None


@pytest.mark.asyncio
async def test_verified_arrival_greeting_and_public_member_role_predicates(world, monkeypatch):
    binding = await configure(world)
    monkeypatch.setenv("INSTALL_PROFILE", "Full squad")
    await welcome_cog.WelcomeCog(NS(squad_persona="bloom")).on_member_join(world.pending)
    assert world.pending.roles == [world.newcomer]
    assert "unlock member channels" in world.welcome.send.await_args.args[0]
    assert world.welcome.messages[binding.message_id].jump_url in world.welcome.send.await_args.args[0]
    assert ordinary_roles(world.guild) == [world.member_role, world.goons, world.goonets]
    assert pending_arrival(world.guild, world.pending)
    assert not pending_arrival(world.guild, world.established)
    assert not member_readable(world.guild, world.welcome)
    assert not member_visible(world.guild, world.welcome)
    assert "newcomer" in PROTECTED_NAMES


@pytest.mark.asyncio
async def test_fresh_setup_creates_roles_and_channels_gated_at_creation(world):
    guild = world.guild
    # A fresh server has an owner/bot and one default legacy public text channel.
    legacy = world.custom
    legacy.overwrites = {}
    guild.roles = [world.default, guild.me.top_role]
    guild.channels = [legacy]
    guild.text_channels = []
    guild.categories = []
    guild.members = [world.owner, guild.me]
    guild.member_count = 2
    guild.system_channel = None
    guild.default_role.permissions.update(create_expressions=True, mention_everyone=True, create_events=True)

    async def default_edit(*, permissions, **kwargs):
        guild.default_role.permissions = permissions
    guild.default_role.edit = AsyncMock(side_effect=default_edit)
    guild.get_member = lambda id_: next((member for member in guild.members if member.id == id_), None)
    next_id = 500

    async def create_role(*, name, permissions, **kwargs):
        nonlocal next_id
        for role in guild.roles:
            if not role.is_default():
                role.position += 1
        role = Role(guild, next_id, name, 1, permissions)
        next_id += 1
        guild.roles.append(role)
        return role

    async def create_category(name, **kwargs):
        nonlocal next_id
        channel = Channel(guild, next_id, name, None, kind=discord.ChannelType.category)
        channel.position = len(guild.categories)
        next_id += 1
        guild.categories.append(channel)
        guild.channels.append(channel)
        return channel

    async def create_text(name, *, category, overwrites, **kwargs):
        nonlocal next_id
        channel = Channel(guild, next_id, name, category, overwrites=overwrites)
        next_id += 1
        guild.channels.append(channel)
        guild.text_channels.append(channel)
        return channel

    async def edit(**kwargs):
        if "system_channel" in kwargs:
            guild.system_channel = kwargs["system_channel"]

    guild.create_role = AsyncMock(side_effect=create_role)
    guild.create_category = AsyncMock(side_effect=create_category)
    guild.create_text_channel = AsyncMock(side_effect=create_text)
    guild.edit = AsyncMock(side_effect=edit)
    await world.cog.preview.callback(world.cog, world.ctx, "fresh")
    preview = world.cog.pending[guild.id]
    assert not preview.gate_plan.blockers
    assert all(step.access and step.arrival for step in preview.plan if step.kind == "text")
    await world.cog.apply.callback(world.cog, world.ctx, preview.token)
    state = layout.read_state()[str(guild.id)]
    assert state["arrival_gate"]["version"] == ag.VERSION
    assert not any(getattr(guild.default_role.permissions, flag) for flag in ag.REPAIRABLE_BASELINE)
    welcome = next(channel for channel in guild.text_channels if channel.name == "new-here")
    assert guild.system_channel == welcome and welcome.permissions_for(guild.default_role).view_channel
    assert all(not channel.permissions_for(guild.default_role).view_channel
               for channel in ag._content_channels(guild.channels) if channel is not welcome)
    assert world.store.get(guild.id).channel_id == welcome.id
    names = [call.kwargs["name"] for call in guild.create_role.await_args_list]
    assert names.index("Staff") < names.index("Member") < names.index("Goons") < names.index("Newcomer")


@pytest.mark.asyncio
async def test_member_channel_privilege_and_baseline_channel_privilege_both_block(world):
    world.general.overwrites[world.member_role] = discord.PermissionOverwrite(view_channel=True, manage_messages=True)
    gate = await ag.plan(world.guild, world.template, layout.plan_layout(world.guild, world.template, "existing"), "existing")
    assert any("Member has elevated channel permissions" in blocker for blocker in gate.blockers)
    world.general.overwrites[world.member_role] = discord.PermissionOverwrite(view_channel=True)
    world.welcome.overwrites[world.default] = discord.PermissionOverwrite(view_channel=True, manage_webhooks=True)
    gate = await ag.plan(world.guild, world.template, layout.plan_layout(world.guild, world.template, "existing"), "existing")
    assert any("@everyone has elevated channel permissions" in blocker for blocker in gate.blockers)


@pytest.mark.asyncio
async def test_existing_cosmetic_picker_refreshes_in_place_and_stale_text_cannot_promote(world):
    legacy_layout = layout.capture_layout(world.guild, world.template)
    await world.service.ensure(world.guild, legacy_layout)
    before = world.store.get(world.guild.id)
    assert world.welcome.messages[before.message_id].content == picker.MENU_TEXT
    binding = await configure(world)
    assert binding.message_id == before.message_id
    world.welcome.send.assert_awaited_once()
    message = world.welcome.messages[binding.message_id]
    message.edit.assert_awaited_once()
    assert message.content == picker.ARRIVAL_MENU_TEXT
    message.content = picker.MENU_TEXT  # Simulate stale text after an interrupted refresh.
    click = interaction(world, world.pending, binding)
    await world.service.choose(click, world.guild.id, "goon")
    assert not world.pending.events
    assert "refreshed" in click.followup.send.await_args.args[0]


@pytest.mark.asyncio
async def test_failed_swap_and_legacy_migration_never_remove_last_access(world):
    binding = await configure(world)
    await world.service.choose(interaction(world, world.established, binding), world.guild.id, "neither")
    assert world.established.roles == [world.member_role]
    world.established.add_roles.side_effect = discord.Forbidden(NS(status=403, reason="denied"), "denied")
    await world.service.choose(interaction(world, world.established, binding), world.guild.id, "goon")
    assert world.established.roles == [world.member_role]
    world.established.add_roles.side_effect = world.established._add
    await world.service.choose(interaction(world, world.established, binding), world.guild.id, "goon")
    assert world.established.roles == [world.goons]
    assert world.general.permissions_for(world.established).view_channel
    world.established.remove_roles.side_effect = discord.Forbidden(NS(status=403, reason="denied"), "denied")
    await world.service.choose(interaction(world, world.established, binding), world.guild.id, "goonet")
    assert world.established.roles == [world.goons, world.goonets]
    assert world.general.permissions_for(world.established).view_channel
    world.established.remove_roles.side_effect = world.established._remove
    await world.service.choose(interaction(world, world.established, binding), world.guild.id, "goonet")
    assert world.established.roles == [world.goonets]
    assert not pending_arrival(world.guild, world.established)


@pytest.mark.asyncio
async def test_conflicting_label_override_or_privilege_blocks_migration(world):
    world.private.overwrites[world.goons] = discord.PermissionOverwrite(view_channel=True)
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    assert world.guild.id not in world.cog.pending
    assert "Goons has conflicting access" in world.ctx.send.await_args.args[0]
    world.private.overwrites.pop(world.goons)
    world.goonets.position = world.staff.position + 1
    world.goonets.managed = True
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    assert world.guild.id not in world.cog.pending


@pytest.mark.asyncio
async def test_gate_migration_copies_member_exactly_and_does_not_reapply(world):
    binding = await configure(world)
    for label in (world.goons, world.goonets):
        for channel in world.guild.channels:
            assert channel.overwrites_for(label).pair() == channel.overwrites_for(world.member_role).pair()
            assert channel.permissions_for(label).view_channel == channel.permissions_for(world.member_role).view_channel
    assert await configure(world) == binding
    world.general.overwrites[world.goons] = discord.PermissionOverwrite(view_channel=True, manage_roles=True)
    with pytest.raises(ag.GateError):
        await ag.current_gate(world.guild)


@pytest.mark.asyncio
async def test_expressive_member_deny_not_automatically_applied_to_existing_labels(world):
    world.general.overwrites[world.member_role] = discord.PermissionOverwrite(view_channel=True, send_messages=False)
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    assert world.guild.id not in world.cog.pending
    assert "would acquire existing Member denies" in " ".join(call.args[0] for call in world.ctx.send.await_args_list)


def repair_world(world):
    # Realistic contiguous Discord hierarchy including two labels above Staff.
    ordered = [world.default, world.member_role, world.royalty, world.staff, world.goons, world.goonets,
               world.guild.me.top_role]
    for position, role in enumerate(ordered):
        role.position = position
    world.guild.roles[:] = ordered
    world.default.permissions.update(create_expressions=True, mention_everyone=True, create_events=True,
                                     connect=True, speak=True, send_messages=True)

    async def edit(*, permissions, reason):
        assert layout.ACCESS_BACKUP_PATH.exists()
        world.default.permissions = permissions
    world.default.edit = AsyncMock(side_effect=edit)

    async def move(*, positions, reason):
        assert layout.ACCESS_BACKUP_PATH.exists()
        for role, position in positions.items():
            role.position = position
    world.guild.edit_role_positions = AsyncMock(side_effect=move)

    async def create(**kwargs):
        for role in world.guild.roles:
            if not role.is_default():
                role.position += 1
        world.newcomer.position = 1
        world.guild.roles.append(world.newcomer)
        return world.newcomer
    world.guild.create_role.side_effect = create


@pytest.mark.asyncio
async def test_preview_apply_repairs_safe_baseline_and_only_lowers_access_roles(world):
    repair_world(world)
    old_permissions = world.default.permissions.value
    old_positions = {role.id: role.position for role in world.guild.roles}
    prior_view = {(member.id, channel.id): channel.permissions_for(member).view_channel
                  for member in (world.established, world.royal) for channel in world.guild.channels}
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    preview = world.cog.pending[world.guild.id]
    assert preview.gate_plan.repair.baseline_flags == ag.REPAIRABLE_BASELINE
    assert set(preview.gate_plan.repair.moved) == {world.goons.id, world.goonets.id}
    assert world.default.permissions.value == old_permissions
    assert {role.id: role.position for role in world.guild.roles} == old_positions
    world.default.edit.assert_not_awaited()
    world.guild.edit_role_positions.assert_not_awaited()
    messages = " ".join(call.args[0] for call in world.ctx.send.await_args_list)
    assert "disable create expressions, mention everyone, create events" in messages
    assert "Move Goons" in messages and "Move Goonets" in messages
    await world.cog.apply.callback(world.cog, world.ctx, preview.token)
    assert world.store.get(world.guild.id) is not None
    expected = discord.Permissions(old_permissions)
    expected.update(**dict.fromkeys(ag.REPAIRABLE_BASELINE, False))
    assert world.default.permissions.value == expected.value
    assert world.newcomer.position < world.goons.position < world.member_role.position < world.staff.position
    assert world.newcomer.position < world.goonets.position < world.member_role.position
    assert all(channel.permissions_for(member).view_channel == prior_view[member.id, channel.id]
               for member in (world.established, world.royal) for channel in world.guild.channels)
    assert world.established.events == world.royal.events == []
    import json
    backup = json.loads(layout.ACCESS_BACKUP_PATH.read_text())[str(world.guild.id)][-1]
    assert [row for row in backup["role_snapshot"] if row[0] == world.default.id][0][3] == old_permissions
    assert world.private.permissions_for(world.royalty).view_channel
    assert not world.private.permissions_for(world.goons).view_channel
    assert any(call.args[0] == "arrival_baseline_permissions" for call in ag.audit_action.call_args_list)
    world.default.edit.assert_awaited_once()
    world.guild.edit_role_positions.assert_awaited_once()
    await configure(world)
    world.default.edit.assert_awaited_once()
    world.guild.edit_role_positions.assert_awaited_once()


@pytest.mark.asyncio
async def test_repair_rejects_stale_permissions_and_other_actor(world):
    repair_world(world)
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    token = world.cog.pending[world.guild.id].token
    other = NS(guild=world.guild, author=Member(world.guild, 99, [], admin=True), send=AsyncMock())
    await world.cog.apply.callback(world.cog, other, token)
    world.default.edit.assert_not_awaited()
    world.default.permissions.add_reactions = True
    await world.cog.apply.callback(world.cog, world.ctx, token)
    world.default.edit.assert_not_awaited()
    world.guild.edit_role_positions.assert_not_awaited()
    assert not layout.ACCESS_BACKUP_PATH.exists()


@pytest.mark.asyncio
async def test_repair_recovers_partial_discord_failure(world):
    repair_world(world)
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    token = world.cog.pending[world.guild.id].token
    move = world.guild.edit_role_positions.side_effect
    world.guild.edit_role_positions.side_effect = discord.Forbidden(NS(status=403, reason="denied"), "denied")
    await world.cog.apply.callback(world.cog, world.ctx, token)
    assert layout.ACCESS_BACKUP_PATH.exists()
    assert not world.default.permissions.create_events
    assert world.store.get(world.guild.id) is None
    world.guild.create_role.assert_not_awaited()
    world.guild.edit_role_positions.side_effect = move
    await configure(world)
    world.default.edit.assert_awaited_once()
    assert world.store.get(world.guild.id) is not None


@pytest.mark.asyncio
async def test_repair_blocks_unrelated_elevated_flags_or_unmanageable_labels(world):
    repair_world(world)
    world.default.permissions.manage_roles = True
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    assert world.guild.id not in world.cog.pending
    world.default.permissions.manage_roles = False
    world.goons.managed = True
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    assert world.guild.id not in world.cog.pending
    world.default.edit.assert_not_awaited()
    world.guild.edit_role_positions.assert_not_awaited()


@pytest.mark.asyncio
async def test_hierarchy_repair_preserves_nonlabel_order_with_sparse_and_tied_slots(world):
    repair_world(world)
    world.member_role.position = 2
    world.royalty.position = 4
    world.staff.position = 6
    world.goons.position = world.goonets.position = 8
    world.guild.me.top_role.position = 12
    original = [role.id for role in ag._ordered(world.guild.roles, world.guild.id) if role not in (world.goons, world.goonets)]
    await configure(world)
    after = [role.id for role in ag._ordered(world.guild.roles, world.guild.id)
             if role not in (world.goons, world.goonets, world.newcomer)]
    assert original == after
    assert world.goons.position < world.member_role.position
    assert world.goonets.position < world.member_role.position


@pytest.mark.asyncio
async def test_nonowner_below_label_cannot_approve_repair(world):
    repair_world(world)
    world.ctx.author = Member(world.guild, 99, [world.staff], admin=True)
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    assert world.guild.id not in world.cog.pending
    world.default.edit.assert_not_awaited()
    assert "administrator above both access roles" in " ".join(call.args[0] for call in world.ctx.send.await_args_list)
