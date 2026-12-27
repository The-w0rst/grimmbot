from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs.grimm_extra_cog import GrimmExtraCog


@pytest.mark.asyncio
async def test_bonk_uses_varied_character_responses():
    cog = GrimmExtraCog(NS())
    ctx = NS(author=NS(display_name="Test Member"), send=AsyncMock())
    for _ in range(8):
        await cog.bonk.callback(cog, ctx)
    replies = [call.args[0] for call in ctx.send.await_args_list]
    assert len(set(replies[:4])) == len(set(replies[4:])) == 4
    assert all(a != b for a, b in zip(replies, replies[1:]))
    assert all("Test Member" in reply for reply in replies)
