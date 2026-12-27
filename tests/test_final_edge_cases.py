from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from cogs.music_cog import MusicCog
from cogs.trivia_cog import TriviaCog
from cogs.utility_cog import UtilityCog
from src.guild_data import GuildData


@pytest.mark.asyncio
async def test_custom_trivia_survives_reload_and_is_guild_scoped(tmp_path):
    path = tmp_path / "guild.sqlite3"
    cog = TriviaCog(None, GuildData(path))
    ctx = NS(guild=NS(id=1), send=AsyncMock())
    await cog.add_trivia.callback(cog, ctx, qa="Test question | yes ; yep")
    fresh = TriviaCog(None, GuildData(path))
    assert fresh.data.trivia_questions(1) == [{"question": "Test question", "answers": ["yes", "yep"]}]
    assert not fresh.data.trivia_questions(2)


@pytest.mark.asyncio
async def test_guild_only_messages_when_in_dm():
    bot = NS(get_cog=lambda _: None)
    ctx = NS(guild=None, send=AsyncMock())
    music, utility = MusicCog(bot), UtilityCog(bot)
    for cog, cmd in ((music, music.queue_list), (music, music.next_song),
                     (music, music.stop), (utility, utility.userinfo), (utility, utility.serverinfo)):
        await cmd.callback(cog, ctx)
        assert "server" in ctx.send.await_args.args[0]


@pytest.mark.asyncio
async def test_full_music_queue_is_paginated():
    music = MusicCog(None)
    music.queues[1] = [{"title": "x" * 100} for _ in range(40)]
    ctx = NS(guild=NS(id=1), send=AsyncMock())
    await music.queue_list.callback(music, ctx)
    pages = [call.args[0] for call in ctx.send.await_args_list]
    assert len(pages) > 1 and all(len(page) <= 1900 for page in pages)
    assert "40." in pages[-1]
