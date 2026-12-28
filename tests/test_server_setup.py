from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from src import server_layout as sl


TEMPLATE = {
    "server_name": "Goon Squad",
    "roles": ["Member"],
    "categories": {
        "Gen pop": [{"key": "general", "name": "general", "type": "text"}],
        "Yapping": [{"key": "voice", "name": "hangout", "type": "voice"}],
    },
}


def fake_guild():
    return NS(
        name="Blank server", roles=[], categories=[], text_channels=[], voice_channels=[],
        me=NS(guild_permissions=NS(manage_roles=True, manage_channels=True, manage_guild=True)),
        create_role=AsyncMock(return_value=NS(id=11, name="Member")),
        create_category=AsyncMock(side_effect=[NS(id=12, name="Gen pop"), NS(id=13, name="Yapping")]),
        create_text_channel=AsyncMock(return_value=NS(id=14, name="general")),
        create_voice_channel=AsyncMock(return_value=NS(id=15, name="hangout")),
        edit=AsyncMock(),
    )


def test_existing_preview_is_additive():
    guild = fake_guild()
    guild.roles.append(NS(name="Member", id=1))
    guild.text_channels.append(NS(name="general", id=2))
    guild.categories.append(NS(name="Gen pop", id=3))
    plan = sl.plan_layout(guild, TEMPLATE, "existing")
    assert [step.kind for step in plan] == ["category", "voice"]
    with pytest.raises(ValueError):
        sl.plan_layout(guild, TEMPLATE, "existing", "Rename me")
    guild.edit.assert_not_called()


def test_fresh_plan_renames_only_after_explicit_mode():
    guild = fake_guild()
    plan = sl.plan_layout(guild, TEMPLATE, "fresh", "New Goons")
    assert plan[-1] == sl.Change("rename", "New Goons", previous="Blank server")
    assert sl.missing_permissions(guild, plan) == []
    guild.me.guild_permissions.manage_guild = False
    assert sl.missing_permissions(guild, plan) == ["manage_guild"]


@pytest.mark.asyncio
async def test_apply_records_returned_ids_without_gateway_cache():
    guild = fake_guild()
    plan = sl.plan_layout(guild, TEMPLATE, "fresh")
    completed = []
    created = await sl.apply_layout(guild, plan, "Approved setup", completed)
    assert len(completed) == len(plan)
    assert sl.capture_layout(guild, TEMPLATE, created) == {
        "roles": {"Member": 11}, "channels": {"general": 14, "voice": 15}
    }
    assert guild.create_role.call_args.kwargs["permissions"].value == 0
    assert guild.edit.call_args.kwargs["name"] == "Goon Squad"
    # An already configured server has no operations to repeat.
    guild.roles = [created[("role", "Member")]]
    guild.categories = [NS(name="Gen pop"), NS(name="Yapping")]
    guild.text_channels = [created[("text", "general")]]
    guild.voice_channels = [created[("voice", "hangout")]]
    guild.name = "Goon Squad"
    assert sl.plan_layout(guild, TEMPLATE, "fresh") == []


def test_duplicate_existing_channel_stops_preview():
    guild = fake_guild()
    guild.text_channels = [NS(name="general"), NS(name="general")]
    with pytest.raises(ValueError, match="Multiple objects"):
        sl.plan_layout(guild, TEMPLATE)


def test_mapping_separates_guilds(tmp_path, monkeypatch):
    monkeypatch.setattr(sl, "STATE_PATH", tmp_path / "guild_layouts.json")
    sl.save_state(1, {"channels": {"general": 101}})
    sl.save_state(2, {"channels": {"general": 202}})
    assert sl.read_state() == {
        "1": {"channels": {"general": 101}}, "2": {"channels": {"general": 202}},
    }
    assert sl.STATE_PATH.with_suffix(".json.bak").exists()


@pytest.mark.asyncio
async def test_apply_requires_same_admin_and_matching_preview(monkeypatch):
    from cogs.server_setup_cog import ServerSetupCog

    guild = fake_guild()
    guild.id = 123
    guild.fetch_roles = AsyncMock(side_effect=lambda: guild.roles)
    cog = ServerSetupCog(None)
    monkeypatch.setattr(sl, "read_template", lambda: TEMPLATE)
    monkeypatch.setattr(sl, "save_state", lambda *args: None)
    admin = NS(guild=guild, author=NS(id=1), prefix="!", send=AsyncMock())
    other = NS(guild=guild, author=NS(id=2), prefix="!", send=AsyncMock())
    await cog.preview.callback(cog, admin, "fresh")
    token = cog.pending[guild.id].token
    await cog.apply.callback(cog, other, token)
    guild.edit.assert_not_awaited()
    guild.create_role.assert_not_awaited()
    # An intervening change invalidates the original preview.
    guild.roles.append(NS(name="Member", id=999))
    await cog.apply.callback(cog, admin, token)
    guild.edit.assert_not_awaited()
    guild.create_role.assert_not_awaited()
    assert "Preview again" in admin.send.call_args.args[0]


@pytest.mark.asyncio
async def test_champion_setup_role_is_additive_and_has_no_permissions():
    guild = fake_guild()
    template = {"server_name": "Goon Squad", "roles": ["Neon Champion"], "categories": {}}
    assert "Neon Champion" in sl.read_template()["roles"]
    plan = sl.plan_layout(guild, template, "existing")
    assert [(step.kind, step.name) for step in plan] == [("role", "Neon Champion")]
    guild.create_role.return_value = NS(id=15, name="Neon Champion")
    created = await sl.apply_layout(guild, plan, "Approved setup", [])
    kwargs = guild.create_role.call_args.kwargs
    assert kwargs["permissions"].value == 0 and kwargs["mentionable"] is False
    assert sl.capture_layout(guild, template, created)["roles"] == {"Neon Champion": 15}
    guild.roles.append(created[("role", "Neon Champion")])
    assert sl.plan_layout(guild, template, "existing") == []


@pytest.mark.asyncio
async def test_topic_defaults_on_create_existing_and_rerun():
    import discord
    from copy import deepcopy

    template = deepcopy(TEMPLATE)
    template["categories"]["Gen pop"][0]["topic"] = "General chat"
    template["categories"]["Gen pop"][0]["nsfw"] = True
    guild = fake_guild()
    plan = sl.plan_layout(guild, template, "fresh")
    guild.create_text_channel.return_value = NS(id=14, name="general", topic="General chat", nsfw=True)
    created = await sl.apply_layout(guild, plan, "approved", [])
    assert guild.create_text_channel.call_args.kwargs["topic"] == "General chat"
    assert guild.create_text_channel.call_args.kwargs["nsfw"] is True
    assert "topic" not in guild.create_voice_channel.call_args.kwargs
    guild.name = template["server_name"]
    guild.roles = [created[("role", "Member")]]
    guild.categories = [NS(name="Gen pop"), NS(name="Yapping")]
    guild.voice_channels = [created[("voice", "hangout")]]
    channel = NS(id=14, name="general", type=discord.ChannelType.text, topic=None, nsfw=False)
    guild.text_channels = [channel]
    guild.fetch_channel = AsyncMock(return_value=channel)

    async def edit(**kwargs):
        for key in ("topic", "nsfw"):
            if key in kwargs:
                setattr(channel, key, kwargs[key])
        return channel
    channel.edit = AsyncMock(side_effect=edit)
    plan = sl.plan_layout(guild, template, "existing")
    assert [step.kind for step in plan] == ["topic", "age-restriction"]
    assert "General chat" in plan[0].display()
    await sl.apply_layout(guild, plan, "approved", [])
    assert channel.topic == "General chat" and channel.nsfw
    assert sl.plan_layout(guild, template, "existing") == []
    channel.topic = "My custom topic"
    assert sl.plan_layout(guild, template, "existing") == []
    channel.topic = None
    plan = sl.plan_layout(guild, template, "existing")
    channel.topic = "New custom topic"
    channel.edit.reset_mock()
    with pytest.raises(ValueError, match="changed after preview"):
        await sl.apply_layout(guild, plan, "approved", [])
    channel.edit.assert_not_awaited()


def test_complete_default_topic_coverage():
    specs = [spec for channels in sl.read_template()["categories"].values() for spec in channels]
    assert all(spec.get("topic") for spec in specs if spec["type"] == "text" and spec["key"] != "bot-logs")
    assert all("topic" not in spec for spec in specs if spec["type"] == "voice" or spec["key"] == "bot-logs")
    text = " ".join(spec.get("topic", "") for spec in specs)
    assert all(name in text for name in ("Yapper's Anonymous", "Party Chat", "Baby Yap"))
