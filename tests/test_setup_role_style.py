from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock
import discord
import pytest

from cogs.server_setup_cog import ServerSetupCog
from src import setup_role_style as style, server_layout as sl


class Role:
    def __init__(self, guild, id_, name, pos, *, colour=0, managed=False, bot_id=None, perms=None):
        self.guild, self.id, self.name, self.position = guild, id_, name, pos
        self.colour = discord.Colour(colour)
        self.managed = managed
        self.tags = NS(bot_id=bot_id)
        self.permissions = perms or discord.Permissions.none()
        self.edit = AsyncMock(side_effect=self._edit)

    async def _edit(self, *, colour, reason):
        self.colour = colour

    def is_default(self):
        return self.id == self.guild.id

    def __lt__(self, other):
        return self.position < other.position

    def __ge__(self, other):
        return self.position >= other.position


@pytest.fixture
def world(monkeypatch):
    guild = NS(id=1, owner_id=2)
    default = Role(guild, 1, "@everyone", 0)
    staff = Role(guild, 3, "Staff", 3, perms=discord.Permissions(manage_messages=True))
    royalty = Role(guild, 4, "Royalty", 2, colour=0x123456)
    booster = Role(guild, 5, "Server booster", 1, managed=True)
    grimm_role = Role(guild, 10, "Grimm", 4, managed=True, bot_id=100)
    bloom_role = Role(guild, 11, "Bloom", 5, managed=True, bot_id=101)
    curse_role = Role(guild, 12, "Curse", 6, managed=True, bot_id=102)
    goon_role = Role(guild, 13, "Goon", 10, managed=True, bot_id=103, perms=discord.Permissions(administrator=True))
    guild.roles = [default, staff, royalty, booster, grimm_role, bloom_role, curse_role, goon_role]
    guild.fetch_roles = AsyncMock(side_effect=lambda: list(guild.roles))
    guild.fetch_channels = AsyncMock(return_value=[])
    owner = NS(id=2, guild=guild)
    members = {}
    for name, role in zip(("Grimm", "Bloom", "Curse", "Goon"), (grimm_role, bloom_role, curse_role, goon_role)):
        bot = NS(id=role.tags.bot_id, bot=True, guild=guild, roles=[default, role])

        async def add(target, *, reason, bot=bot):
            bot.roles.append(target)
        bot.add_roles = AsyncMock(side_effect=add)
        members[bot.id] = bot
        monkeypatch.setenv(f"{name.upper()}_APPLICATION_ID", str(bot.id))
    guild.me = members[103]
    guild.fetch_member = AsyncMock(side_effect=lambda id_: members[id_])
    monkeypatch.setattr(sl, "read_state", lambda: {"1": {"roles": {"Staff": staff.id}}})
    monkeypatch.setattr(style, "audit_action", Mock(return_value=True))
    return NS(guild=guild, owner=owner, staff=staff, royalty=royalty, booster=booster,
              grimm=members[100], bloom=members[101], curse=members[102], goon=members[103],
              grimm_role=grimm_role, bloom_role=bloom_role, curse_role=curse_role, goon_role=goon_role)


@pytest.mark.asyncio
async def test_preview_and_colour_apply_only_verified_editable_roles(world):
    plan = await style.plan(world.guild, world.owner)
    expected = {"Staff": style.GOLD, "Grimm": 0x151515, "Bloom": 0xE67E22, "Curse": 0xFFFFFF}
    assert {step.label: step.new for step in plan.changes} == expected
    assert any("custom colour" in line for line in plan.notices)
    assert any("Goon: owner" in line for line in plan.notices)
    assert all(role.colour.value == 0 for role in (world.staff, world.grimm_role, world.bloom_role, world.curse_role))
    completed = []
    await style.apply(world.guild, world.owner, plan, completed)
    assert world.royalty.colour.value == 0x123456
    assert world.booster.colour.value == world.goon_role.colour.value == 0
    assert len(completed) == 4
    assert world.staff.colour.value == style.GOLD
    assert world.grimm_role.colour.value == 0x151515
    assert world.bloom_role.colour.value == 0xE67E22
    assert world.curse_role.colour.value == 0xFFFFFF
    assert not (await style.plan(world.guild, world.owner)).changes


@pytest.mark.asyncio
async def test_colour_refusal_and_stale_custom_override_are_safe(world):
    plan = await style.plan(world.guild, world.owner)
    world.grimm_role.colour = discord.Colour(0x123456)
    with pytest.raises(ValueError):
        await style.apply(world.guild, world.owner, plan, [])
    plan = await style.plan(world.guild, world.owner)
    world.bloom_role.edit.side_effect = discord.Forbidden(NS(status=403, reason="denied"), "denied")
    completed = []
    await style.apply(world.guild, world.owner, plan, completed)
    assert any("Discord refused" in line and "Bloom" in line for line in completed)
    assert world.grimm_role.colour.value == 0x123456
    assert world.bloom_role.colour.value == 0


@pytest.mark.asyncio
async def test_optional_grimm_staff_owner_preview_apply_and_replay(world):
    cog = ServerSetupCog(NS())
    ctx = NS(guild=world.guild, author=world.owner, send=AsyncMock(), prefix="~")
    await cog.grimm_staff.callback(cog, ctx, "preview")
    token = cog.staff_pending[world.guild.id][2]
    world.grimm.add_roles.assert_not_awaited()
    await cog.grimm_staff.callback(cog, ctx, "apply", token)
    world.grimm.add_roles.assert_awaited_once()
    assert world.grimm.roles[-1] == world.staff
    await cog.grimm_staff.callback(cog, ctx, "apply", token)
    await cog.grimm_staff.callback(cog, ctx, "preview")
    world.grimm.add_roles.assert_awaited_once()
    assert "already" in ctx.send.await_args.args[0]


@pytest.mark.asyncio
async def test_grimm_staff_cannot_be_granted_by_other_admin_or_unsafe_role(world):
    cog = ServerSetupCog(NS())
    ctx = NS(guild=world.guild, author=NS(id=99), send=AsyncMock(), prefix="~")
    await cog.grimm_staff.callback(cog, ctx, "preview")
    assert not cog.staff_pending
    ctx.author = world.owner
    await cog.grimm_staff.callback(cog, ctx, "preview")
    token = cog.staff_pending[world.guild.id][2]
    world.staff.permissions.administrator = True
    await cog.grimm_staff.callback(cog, ctx, "apply", token)
    world.grimm.add_roles.assert_not_awaited()
    world.staff.permissions.administrator = False
    world.grimm_role.position = world.goon_role.position + 1
    await cog.grimm_staff.callback(cog, ctx, "preview")
    assert not cog.staff_pending
    world.grimm.add_roles.assert_not_awaited()


@pytest.mark.asyncio
async def test_new_gold_roles_created_without_elevating_default_permissions(world):
    world.guild.create_role = AsyncMock()
    completed = []
    await sl.apply_layout(world.guild, [sl.Change("role", name) for name in style.GOLD_NAMES], "approved", completed)
    calls = world.guild.create_role.await_args_list
    assert len(calls) == 3
    assert all(call.kwargs["colour"].value == style.GOLD for call in calls)
    assert all(call.kwargs["permissions"].value == 0 for call in calls)


@pytest.mark.asyncio
async def test_staff_channel_override_and_bot_identity_block(world):
    channel = NS(id=123, name="private",
                 overwrites_for=lambda role: discord.PermissionOverwrite(manage_roles=True))
    world.guild.fetch_channels.return_value = [channel]
    with pytest.raises(ValueError, match="additional channel privileges"):
        await style.plan_staff(world.guild, world.owner)
    world.guild.fetch_channels.return_value = []
    world.grimm_role.tags.bot_id = 99
    with pytest.raises(ValueError, match="identity"):
        await style.plan_staff(world.guild, world.owner)


@pytest.mark.asyncio
async def test_manual_booster_can_be_gold_without_touching_managed_booster(world):
    manual = Role(world.guild, 200, "Server booster", 1)
    world.guild.roles.append(manual)
    preview = await style.plan(world.guild, world.owner)
    assert any(step.role_id == manual.id and step.new == style.GOLD for step in preview.changes)
    await style.apply(world.guild, world.owner, preview, [])
    assert manual.colour.value == style.GOLD
    world.booster.edit.assert_not_awaited()
