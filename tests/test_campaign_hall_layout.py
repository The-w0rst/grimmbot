from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import discord
import pytest
from src import server_layout as sl
from test_arrival_gate import Channel, Role, Member


@pytest.fixture
def world(monkeypatch):
    guild = NS(id=1, owner_id=2, name="Goon Squad")
    everyone = Role(guild, 1, "@everyone", 0, discord.Permissions(view_channel=True, read_message_history=True, send_messages=True))
    newcomer = Role(guild, 3, "Newcomer", 1)
    goons = Role(guild, 4, "Goons", 2)
    goonets = Role(guild, 5, "Goonets", 3)
    member = Role(guild, 6, "Member", 4)
    staff = Role(guild, 7, "Staff", 6)
    top = Role(guild, 8, "Goon bot", 8)
    curse_role = Role(guild, 9, "Curse bot", 7)
    guild.roles = [everyone, newcomer, goons, goonets, member, staff, top, curse_role]
    guild.default_role = everyone
    guild.me = Member(guild, 100, [top], admin=True, bot=True)
    curse = Member(guild, 101, [curse_role], bot=True)
    guild.get_member = lambda id_: curse if id_ == curse.id else None
    monkeypatch.setenv("CURSE_APPLICATION_ID", str(curse.id))
    sidequests = Channel(guild, 20, "Side Quests", None, kind=discord.ChannelType.category)
    sidequests.position = 0
    guild.categories = [sidequests]
    source = Channel(guild, 21, sl.CAMPAIGN_CHANNEL, sidequests,
                     overwrites=sl.access_overwrites(guild, "members", "text", arrival=True))
    source.position = 0
    playground = Channel(guild, 22, "bot-playground", sidequests)
    playground.position = 1
    guild.channels = [sidequests, source, playground]
    guild.text_channels = [source, playground]
    guild.voice_channels = []
    guild.fetch_channels = AsyncMock(side_effect=lambda: list(guild.channels))
    guild.get_channel = lambda id_: next((channel for channel in guild.channels if channel.id == id_), None)
    template = {"server_name": guild.name, "roles": ["Staff", "Member", "Goons", "Goonets", "Newcomer"],
                "categories": {"Side Quests": [
                    {"key": "campaign-log", "name": sl.CAMPAIGN_LOG, "type": "text", "access": "campaign-log"},
                    {"key": "campaign", "name": sl.CAMPAIGN_CHANNEL, "type": "text", "access": "members"}]}}

    async def create(name, *, category, overwrites, **kwargs):
        hall = Channel(guild, 23, name, category, overwrites=overwrites)
        hall.position = len(guild.text_channels)
        guild.text_channels.append(hall)
        guild.channels.append(hall)

        async def move(*, before, reason):
            ordered = sorted(guild.text_channels, key=lambda item: item.position)
            ordered.remove(hall)
            ordered.insert(ordered.index(before), hall)
            for pos, item in enumerate(ordered):
                item.position = pos
        hall.move = AsyncMock(side_effect=move)
        return hall
    guild.create_text_channel = AsyncMock(side_effect=create)
    return NS(guild=guild, source=source, playground=playground, member=member, goons=goons, goonets=goonets,
              staff=staff, newcomer=newcomer, everyone=everyone, curse=curse, template=template, category=sidequests)


@pytest.mark.asyncio
async def test_additive_layout_creates_read_only_hall_then_places_above_existing_campaign(world):
    guild = world.guild
    plan = sl.plan_layout(guild, world.template, "existing")
    assert [step.kind for step in plan] == ["text", "campaign-log-position"]
    guild.create_text_channel.assert_not_awaited()
    completed = []
    created = await sl.apply_layout(guild, plan, "approved", completed)
    hall = created[("text", sl.CAMPAIGN_LOG)]
    assert hall.position + 1 == world.source.position
    assert world.source.position < world.playground.position
    assert sl.capture_layout(guild, world.template, created)["channels"]["campaign-log"] == hall.id
    for role in (world.member, world.goons, world.goonets, world.staff):
        perms = hall.permissions_for(role)
        assert perms.view_channel and perms.read_message_history
        assert not any(getattr(perms, flag) for flag in (
            "send_messages", "send_messages_in_threads", "create_public_threads", "create_private_threads"))
    assert not hall.permissions_for(world.everyone).view_channel
    assert not hall.permissions_for(world.newcomer).view_channel
    from src.member_channels import same_read_audience
    assert same_read_audience(world.source, hall)
    assert hall.permissions_for(world.curse).send_messages
    assert sl.plan_layout(guild, world.template, "existing") == []
    guild.create_text_channel.assert_awaited_once()


def test_private_or_custom_campaign_permissions_fail_before_creation(world):
    world.source.overwrites[world.member] = discord.PermissionOverwrite(view_channel=False, read_message_history=False)
    with pytest.raises(ValueError, match="custom access restrictions"):
        sl.plan_layout(world.guild, world.template, "existing")
    world.guild.create_text_channel.assert_not_awaited()
    world.source.overwrites[world.member] = discord.PermissionOverwrite(view_channel=True, read_message_history=True)
    excluded = Member(world.guild, 500, [world.member])
    world.source.overwrites[excluded] = discord.PermissionOverwrite(view_channel=False)
    with pytest.raises(ValueError, match="custom role/member visibility"):
        sl.plan_layout(world.guild, world.template, "existing")


@pytest.mark.asyncio
async def test_existing_unverified_hall_is_not_opened_or_replaced(world):
    await sl.apply_layout(world.guild, sl.plan_layout(world.guild, world.template, "existing"), "approved", [])
    hall = world.guild.get_channel(23)
    hall.overwrites[world.member] = discord.PermissionOverwrite(view_channel=True, send_messages=True)
    with pytest.raises(ValueError, match="unverified access"):
        sl.plan_layout(world.guild, world.template, "existing")
    world.guild.create_text_channel.assert_awaited_once()
