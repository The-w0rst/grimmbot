from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from src.cosmetic_roles import COSMETIC_ROLES, COSMETIC_ROLE_NAMES
from src import server_layout
from cogs.reaction_roles_cog import PROTECTED_NAMES


@pytest.mark.asyncio
async def test_all_persona_titles_created_by_additive_setup_without_permissions():
    palette = [role for names in COSMETIC_ROLES.values() for role in names]
    assert len(palette) == len(COSMETIC_ROLE_NAMES) == 30
    assert set(palette + ["Grimm's Shield", "Bloom's Blessing"]).issubset(server_layout.read_template()["roles"])
    assert COSMETIC_ROLE_NAMES.issubset(PROTECTED_NAMES)
    template = {"roles": palette, "categories": {}, "server_name": "Test"}
    guild = NS(name="Test", roles=[], categories=[], text_channels=[], voice_channels=[],
               me=NS(guild_permissions=NS(manage_roles=True)),
               create_role=AsyncMock(side_effect=[NS(id=i + 100, name=n) for i, n in enumerate(palette)]))
    plan = server_layout.plan_layout(guild, template, "existing")
    assert len(plan) == 30 and all(item.kind == "role" for item in plan)
    completed = []
    created = await server_layout.apply_layout(guild, plan, "Authorized testing", completed)
    assert len(completed) == 30
    assert all(call.kwargs["permissions"].value == 0 and not call.kwargs.get("mentionable")
               for call in guild.create_role.await_args_list)
    guild.roles = list(created.values())
    assert server_layout.plan_layout(guild, template, "existing") == []
