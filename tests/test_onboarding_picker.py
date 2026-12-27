from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from cogs.server_setup_cog import ServerSetupCog
from cogs import welcome_cog
from src import onboarding_picker as picker, server_layout as layout


class Role:
    def __init__(self, guild, id_, name, position):
        self.guild, self.id, self.name, self.position = guild, id_, name, position
        self.permissions = discord.Permissions.none()
        self.managed = False
        self.mentionable = False

    def __ge__(self, other):
        return self.position >= other.position

    def is_default(self):
        return self.id == self.guild.id


def gone():
    return discord.NotFound(NS(status=404, reason="not found"), "absent")


class Channel:
    def __init__(self, guild, id_, name, category):
        self.guild, self.id, self.name, self.category = guild, id_, name, category
        self.category_id = category.id
        self.type = discord.ChannelType.text
        self.messages = {}
        self.overwrites = {}
        self.ordinary_perms = discord.Permissions(view_channel=True, read_message_history=True)
        self.send = AsyncMock(side_effect=self._send)
        self.fetch_message = AsyncMock(side_effect=self._fetch)
        self.next_id = 300

    async def _send(self, content, *, view=None, **kwargs):
        if view is None:
            return NS()
        id_ = self.next_id
        self.next_id += 1
        components = [NS(children=[NS(custom_id=button.custom_id) for button in view.children])]
        message = NS(id=id_, author=NS(id=self.guild.me.id), content=content, components=components,
                     jump_url=f"https://discord.com/channels/{self.guild.id}/{self.id}/{id_}",
                     delete=AsyncMock())
        self.messages[id_] = message
        return message

    async def _fetch(self, id_):
        if id_ not in self.messages:
            raise gone()
        return self.messages[id_]

    async def history(self, limit=None):
        for message in self.messages.values():
            yield message

    def permissions_for(self, target):
        return discord.Permissions.all() if target is self.guild.me else self.ordinary_perms

    def overwrites_for(self, role):
        return self.overwrites.get(role.id, discord.PermissionOverwrite())


@pytest.fixture
def world(tmp_path, monkeypatch):
    guild = NS(id=100, owner_id=101, name="Goon Squad", voice_channels=[], emojis=[])
    everyone = Role(guild, 100, "@everyone", 0)
    goons = Role(guild, 102, "Goons", 1)
    goonets = Role(guild, 103, "Goonets", 2)
    member_role = Role(guild, 104, "Member", 3)
    unrelated = Role(guild, 105, "Other label", 4)
    staff = Role(guild, 106, "Staff", 5)
    bot_top = Role(guild, 107, "Bot role", 10)
    guild.me = NS(id=108, top_role=bot_top, guild_permissions=discord.Permissions.all())
    guild.default_role = everyone
    guild.roles = [everyone, goons, goonets, member_role, unrelated, staff, bot_top]
    member = NS(id=109, guild=guild, bot=False, display_name="Tester", roles=[member_role, unrelated])
    events = []

    async def add(role, **kwargs):
        events.append(("add", role.id))
        member.roles.append(role)

    async def remove(role, **kwargs):
        events.append(("remove", role.id))
        member.roles.remove(role)

    member.add_roles = AsyncMock(side_effect=add)
    member.remove_roles = AsyncMock(side_effect=remove)
    guild.fetch_member = AsyncMock(return_value=member)
    guild.fetch_roles = AsyncMock(side_effect=lambda: list(guild.roles))
    intake = NS(id=201, name="Intake", position=0)
    side = NS(id=202, name="Side Quests", position=1)
    guild.categories = [intake, side]
    welcome = Channel(guild, 210, "new-here", intake)
    playground = Channel(guild, 211, "bot-playground", side)
    guild.text_channels = [welcome, playground]
    guild.fetch_channels = AsyncMock(side_effect=lambda: list(guild.text_channels))
    guild.get_channel = lambda id_: next((channel for channel in guild.text_channels if channel.id == id_), None)

    async def fetch_channel(id_):
        result = guild.get_channel(id_)
        if result is None:
            raise gone()
        return result

    guild.fetch_channel = AsyncMock(side_effect=fetch_channel)
    guild.create_role = AsyncMock()
    bot = NS(add_view=Mock())
    store = picker.PickerStore(tmp_path / "onboarding_picker.sqlite3")
    monkeypatch.setattr(picker, "DB_PATH", store.path)
    monkeypatch.setattr(layout, "STATE_PATH", tmp_path / "guild_layouts.json")
    template = {"server_name": "Goon Squad", "roles": ["Member", "Goons", "Goonets", "Staff"],
                "categories": {"Intake": [{"key": "welcome", "name": "new-here", "type": "text"}],
                               "Side Quests": [{"key": "bot-playground", "name": "bot-playground", "type": "text"}]}}
    monkeypatch.setattr(layout, "read_template", lambda: template)
    mapping = layout.capture_layout(guild, template)
    service = picker.PickerService(bot, store)
    cog = ServerSetupCog(bot, service)
    context = NS(guild=guild, author=NS(id=guild.owner_id), prefix="~", send=AsyncMock())
    return NS(guild=guild, member=member, goons=goons, goonets=goonets, member_role=member_role, unrelated=unrelated,
              staff=staff, welcome=welcome, playground=playground, bot=bot, store=store, service=service, mapping=mapping,
              cog=cog, ctx=context, events=events)


async def setup_picker(world):
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    token = world.cog.pending[world.guild.id].token
    assert "welcome role menu" in " ".join(call.args[0] for call in world.ctx.send.await_args_list).lower()
    await world.cog.apply.callback(world.cog, world.ctx, token)
    return world.store.get(world.guild.id)


def interaction(world, binding, **overrides):
    data = dict(guild=world.guild, user=world.member, channel_id=binding.channel_id,
                message=world.welcome.messages[binding.message_id],
                response=NS(defer=AsyncMock()), followup=NS(send=AsyncMock()))
    data.update(overrides)
    return NS(**data)


@pytest.mark.asyncio
async def test_setup_rerun_reuses_menu_and_view_survives_restart(world):
    binding = await setup_picker(world)
    assert binding.channel_id == world.welcome.id
    world.welcome.send.assert_awaited_once()
    assert world.welcome.send.await_args.args[0] == picker.MENU_TEXT
    assert world.welcome.send.await_args.kwargs["allowed_mentions"].everyone is False
    view = world.welcome.send.await_args.kwargs["view"]
    assert view.is_persistent() and view.timeout is None
    assert {button.custom_id for button in view.children} == picker.CUSTOM_IDS
    world.guild.create_role.assert_not_awaited()
    original = binding
    assert await setup_picker(world) == original
    world.welcome.send.assert_awaited_once()
    assert world.bot.add_view.call_count == 1
    world.service.stop()
    restarted = picker.PickerService(world.bot, picker.PickerStore(world.store.path))
    await restarted.restore()
    new_view = world.bot.add_view.call_args.args[0]
    assert world.bot.add_view.call_args.kwargs["message_id"] == binding.message_id
    assert new_view.is_persistent()
    click = interaction(world, binding)
    button = next(button for button in new_view.children if button.custom_id.endswith(":goon"))
    await button.callback(click)
    world.member.add_roles.assert_awaited_once()
    assert world.member.add_roles.await_args.args == (world.goons,)
    click.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    assert click.followup.send.await_args.kwargs["ephemeral"]
    restarted.stop()


@pytest.mark.asyncio
async def test_choice_switch_clear_and_replay_modify_only_self_cosmetic_roles(world):
    binding = await setup_picker(world)
    await world.service.choose(interaction(world, binding), world.guild.id, "goon")
    await world.service.choose(interaction(world, binding), world.guild.id, "goon")
    await world.service.choose(interaction(world, binding), world.guild.id, "goonet")
    assert world.events == [("add", world.goons.id), ("remove", world.goons.id), ("add", world.goonets.id)]
    assert world.member.roles == [world.member_role, world.unrelated, world.goonets]
    await world.service.choose(interaction(world, binding), world.guild.id, "neither")
    await world.service.choose(interaction(world, binding), world.guild.id, "neither")
    assert world.events[-1] == ("remove", world.goonets.id)
    assert len(world.events) == 4
    assert world.member.roles == [world.member_role, world.unrelated]
    assert all(call.args == (world.member.id,) for call in world.guild.fetch_member.await_args_list)


@pytest.mark.asyncio
@pytest.mark.parametrize("wrong", ["other_guild", "channel", "message", "configured", "bot", "owner", "higher", "no_member"])
async def test_forged_or_protected_interactions_fail_closed(world, wrong):
    binding = await setup_picker(world)
    click = interaction(world, binding)
    if wrong == "other_guild":
        click.guild = NS(id=999)
    elif wrong == "channel":
        click.channel_id = world.playground.id
    elif wrong == "message":
        click.message = NS(id=999)
    elif wrong == "configured":
        layout.save_state(world.guild.id, {"channels": {"welcome": world.playground.id}})
    elif wrong == "bot":
        click.user = NS(id=500, bot=True)
    elif wrong == "owner":
        click.user = NS(id=world.guild.owner_id, bot=False)
    elif wrong == "higher":
        world.member.roles.append(world.guild.me.top_role)
    elif wrong == "no_member":
        world.member.roles = []
    await world.service.choose(click, world.guild.id, "goon")
    world.member.add_roles.assert_not_awaited()
    world.member.remove_roles.assert_not_awaited()
    assert click.followup.send.await_args.kwargs["ephemeral"]


@pytest.mark.asyncio
@pytest.mark.parametrize("unsafe", ["admin", "benign", "managed", "mentionable", "allow", "deny", "above_member", "above_staff", "duplicate"])
async def test_unsafe_role_blocks_setup_and_later_click(world, unsafe):
    binding = await setup_picker(world)
    role = world.goons
    if unsafe == "admin":
        role.permissions.administrator = True
    elif unsafe == "benign":
        role.permissions.send_messages = True
    elif unsafe == "managed":
        role.managed = True
    elif unsafe == "mentionable":
        role.mentionable = True
    elif unsafe == "allow":
        world.welcome.overwrites[role.id] = discord.PermissionOverwrite(send_messages=True)
    elif unsafe == "deny":
        world.welcome.overwrites[role.id] = discord.PermissionOverwrite(view_channel=False)
    elif unsafe == "above_member":
        role.position = world.member_role.position + 1
    elif unsafe == "above_staff":
        role.position = world.staff.position + 1
    elif unsafe == "duplicate":
        world.guild.roles.append(Role(world.guild, 550, "GOONS", 2))
    click = interaction(world, binding)
    await world.service.choose(click, world.guild.id, "goon")
    world.member.add_roles.assert_not_awaited()
    world.member.remove_roles.assert_not_awaited()
    with pytest.raises(picker.PickerError):
        await world.service.ensure(world.guild, world.mapping)
    world.welcome.send.assert_awaited_once()


@pytest.mark.asyncio
async def test_switch_failure_does_not_add_both_or_modify_member_role(world):
    binding = await setup_picker(world)
    world.member.roles.append(world.goons)
    world.member.add_roles.side_effect = discord.Forbidden(NS(status=403, reason="denied"), "denied")
    click = interaction(world, binding)
    await world.service.choose(click, world.guild.id, "goonet")
    assert world.member.roles == [world.member_role, world.unrelated]
    assert "could not finish" in click.followup.send.await_args.args[0]
    assert click.followup.send.await_args.kwargs["ephemeral"]
    world.welcome.send.assert_awaited_once()


@pytest.mark.asyncio
async def test_missing_store_recovers_existing_menu_and_deleted_message_replaced_once(world):
    first = await setup_picker(world)
    world.service.stop()
    world.store.forget(first.guild_id, first.channel_id, first.message_id)
    replacement_service = picker.PickerService(world.bot, world.store)
    await replacement_service.ensure(world.guild, world.mapping)
    assert world.store.get(world.guild.id) == first
    world.welcome.send.assert_awaited_once()
    world.welcome.messages.pop(first.message_id)
    await replacement_service.ensure(world.guild, world.mapping)
    second = world.store.get(world.guild.id)
    assert second.message_id != first.message_id
    assert world.welcome.send.await_count == 2 and len(world.welcome.messages) == 1
    await replacement_service.ensure(world.guild, world.mapping)
    assert world.welcome.send.await_count == 2


@pytest.mark.asyncio
async def test_changed_welcome_channel_does_not_duplicate_prior_menu(world):
    await setup_picker(world)
    mapping = {"roles": world.mapping["roles"], "channels": {"welcome": world.playground.id}}
    with pytest.raises(picker.PickerError, match="another channel"):
        await world.service.ensure(world.guild, mapping)
    world.playground.send.assert_not_awaited()
    world.welcome.send.assert_awaited_once()


@pytest.mark.asyncio
async def test_welcome_link_only_for_one_character_when_verified_menu_exists(world, monkeypatch):
    binding = await setup_picker(world)
    monkeypatch.setenv("INSTALL_PROFILE", "Full squad")
    monkeypatch.setattr(welcome_cog, "safe_fun_role", lambda *_: False)
    world.welcome.send.reset_mock()
    greeters = [welcome_cog.WelcomeCog(NS(squad_persona=name, guilds=[world.guild])) for name in ("grimm", "bloom", "curse")]
    for greeter in greeters:
        await greeter.on_ready()
        await greeter.on_ready()
        await greeter.on_member_join(world.member)
    assert world.playground.send.await_count == 3 and world.welcome.send.await_count == 3
    greeting_lines = [call.args[0] for call in world.welcome.send.await_args_list]
    assert sum("welcome role menu" in line for line in greeting_lines) == 1
    assert "Bloom" in greeting_lines[1] and "Neither" in greeting_lines[1]
    world.welcome.messages.pop(binding.message_id)
    world.welcome.send.reset_mock()
    await greeters[1].on_member_join(world.member)
    assert "welcome role menu" not in world.welcome.send.await_args.args[0]
    # A missing playground must never fall back to New Here.
    monkeypatch.setattr(welcome_cog, "configured_text_channel", lambda guild, key, fallback: world.welcome if key == "welcome" else None)
    world.welcome.send.reset_mock()
    fresh = welcome_cog.WelcomeCog(NS(squad_persona="grimm", guilds=[world.guild]))
    await fresh.on_ready()
    world.welcome.send.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("partial", [False, True])
async def test_setup_summary_paginated_even_after_many_completed_actions(world, monkeypatch, partial):
    actions = [f"Created cosmetic title {i:03} with no permissions and extra explanatory text" for i in range(80)]

    async def fake_apply(guild, plan, reason, completed):
        completed.extend(actions)
        if partial:
            raise ValueError("Simulated interruption")
        return {}

    monkeypatch.setattr(layout, "apply_layout", fake_apply)
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    token = world.cog.pending[world.guild.id].token
    assert token in " ".join(call.args[0] for call in world.ctx.send.await_args_list)
    world.ctx.send.reset_mock()
    await world.cog.apply.callback(world.cog, world.ctx, token)
    pages = [call.args[0] for call in world.ctx.send.await_args_list]
    assert len(pages) > 1 and all(len(page) < 2000 for page in pages)
    assert all(action in "\n".join(pages) for action in actions)
    assert ("Simulated interruption" if partial else "Setup complete") in pages[0]


@pytest.mark.asyncio
async def test_unsafe_existing_labels_do_not_block_unrelated_additive_role_creation(world, monkeypatch):
    world.goons.position = world.staff.position + 1
    template = layout.read_template()
    template["roles"].append("Cursed")
    created = Role(world.guild, 650, "Cursed", 1)
    world.guild.create_role.return_value = created
    monkeypatch.setattr(layout, "read_template", lambda: template)
    await world.cog.preview.callback(world.cog, world.ctx, "existing")
    assert "above a moderation boundary" in " ".join(call.args[0] for call in world.ctx.send.await_args_list)
    token = world.cog.pending[world.guild.id].token
    world.ctx.send.reset_mock()
    await world.cog.apply.callback(world.cog, world.ctx, token)
    world.guild.create_role.assert_awaited_once()
    assert world.guild.create_role.await_args.kwargs["name"] == "Cursed"
    assert world.guild.create_role.await_args.kwargs["permissions"].value == 0
    output = " ".join(call.args[0] for call in world.ctx.send.await_args_list)
    assert "Create role: Cursed" in output and "Move both Goons and Goonets below Member and Staff" in output
    world.welcome.send.assert_not_awaited()
    assert world.store.get(world.guild.id) is None


@pytest.mark.asyncio
async def test_bulk_deletion_forgets_only_the_saved_menu(world):
    binding = await setup_picker(world)
    await world.cog.on_raw_bulk_message_delete(NS(
        guild_id=world.guild.id, channel_id=world.playground.id, message_ids={binding.message_id, 500}
    ))
    assert world.store.get(world.guild.id) == binding
    await world.cog.on_raw_bulk_message_delete(NS(
        guild_id=world.guild.id, channel_id=binding.channel_id, message_ids={binding.message_id, 500}
    ))
    assert world.store.get(world.guild.id) is None


@pytest.mark.asyncio
async def test_fresh_template_creates_initial_cosmetics_without_permissions_and_labels_last(world):
    world.guild.roles = [world.guild.default_role, world.guild.me.top_role]
    template = {"server_name": "Goon Squad", "roles": ["Goons", "Goonets", "Member", "Cursed", "Grimm's Shield", "Bloom's Blessing"],
                "categories": {}}
    plan = layout.plan_layout(world.guild, template, "existing")
    assert [step.name for step in plan][-2:] == ["Goons", "Goonets"]
    await layout.apply_layout(world.guild, plan, "Test setup", [])
    assert all(call.kwargs["permissions"].value == 0 for call in world.guild.create_role.await_args_list)
    for call in world.guild.create_role.await_args_list:
        if call.kwargs["name"] != "Member":
            assert call.kwargs["mentionable"] is False
