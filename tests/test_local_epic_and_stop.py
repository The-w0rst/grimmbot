"""Catalog and music-stop behavior tested without song content or network access."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

import bloom_bot
from cogs.music_cog import MusicCog


@pytest.fixture
def library(tmp_path, monkeypatch):
    monkeypatch.setattr(bloom_bot, "EPIC_LYRICS_DIR", tmp_path)
    monkeypatch.setattr(bloom_bot, "epic_songs", {
        "QA Saga": ["Ready", "Missing Song", "Empty", "Unreadable"]
    })
    monkeypatch.setattr(bloom_bot, "epic_lyrics", {})
    monkeypatch.setattr(bloom_bot.asyncio, "sleep", AsyncMock())
    # Synthetic non-musical text only, not lyrics from a protected work.
    (tmp_path / "ready.txt").write_text("QA test line one\nQA test line two\n", encoding="utf-8")
    (tmp_path / "empty.txt").write_text(" \n", encoding="utf-8")
    (tmp_path / "unreadable.txt").write_bytes(b"\xff")
    return tmp_path


@pytest.mark.asyncio
async def test_epic_catalog_and_missing_selection(library):
    ctx = NS(send=AsyncMock())
    bot = NS(wait_for=AsyncMock())
    await bloom_bot.perform_drama(bot, ctx, "list")
    response = "\n".join(c.args[0] for c in ctx.send.await_args_list)
    assert "✅ Ready" in response
    for title in ("Missing Song", "Empty", "Unreadable"):
        assert f"❌ {title}" in response
    assert all(len(c.args[0]) < 2000 for c in ctx.send.await_args_list)
    ctx.send.reset_mock()
    await bloom_bot.perform_drama(bot, ctx, "Missing Song")
    assert "Local lyrics for **Missing Song** are missing" in ctx.send.call_args.args[0]
    ctx.send.assert_awaited_once()
    bot.wait_for.assert_not_awaited()


@pytest.mark.asyncio
async def test_epic_random_uses_only_ready_local_content(library):
    ctx = NS(send=AsyncMock(), author=object(), channel=object())
    bot = NS(wait_for=AsyncMock(return_value=NS(content="full")))
    await bloom_bot.perform_drama(bot, ctx)
    messages = [c.args[0] for c in ctx.send.await_args_list]
    assert "**Ready**" in messages[0]
    assert messages[-2:] == ["QA test line one", "QA test line two"]
    (library / "ready.txt").unlink()
    ctx.send.reset_mock()
    bot.wait_for.reset_mock()
    await bloom_bot.perform_drama(bot, ctx)
    assert "No EPIC lyrics are available locally" in ctx.send.call_args.args[0]
    bot.wait_for.assert_not_awaited()


@pytest.mark.asyncio
async def test_music_stop_messages_disconnected_and_connected():
    bot = NS(get_cog=lambda name: None)
    cog = MusicCog(bot)
    ctx = NS(voice_client=None, guild=NS(id=1), author=NS(voice=None), send=AsyncMock())
    await cog.stop.callback(cog, ctx)
    assert "nothing to stop" in ctx.send.call_args.args[0]
    cog.queues[1] = ["QA pending"]
    await cog.stop.callback(cog, ctx)
    assert "Queue cleared" in ctx.send.call_args.args[0]
    assert 1 not in cog.queues
    await bloom_bot.stop.callback(ctx)
    assert "nothing to stop" in ctx.send.call_args.args[0]
    channel = object()
    ctx.voice_client = NS(is_connected=lambda: True, channel=channel, disconnect=AsyncMock())
    await cog.stop.callback(cog, ctx)
    ctx.voice_client.disconnect.assert_not_awaited()
    ctx.author.voice = NS(channel=channel)
    await cog.stop.callback(cog, ctx)
    ctx.voice_client.disconnect.assert_awaited_once()
    assert ctx.send.call_args.args[0] == "Disconnected."


def test_complete_official_epic_catalog():
    assert [len(tracks) for tracks in bloom_bot.epic_songs.values()] == [5, 4, 4, 4, 3, 5, 5, 5, 5]
    all_titles = [title for tracks in bloom_bot.epic_songs.values() for title in tracks]
    assert len({bloom_bot.epic_song_slug(title) for title in all_titles}) == 40
    assert all_titles[0] == "The Horse and the Infant"
    assert all_titles[-1] == "Would You Fall in Love with Me Again"


@pytest.mark.asyncio
async def test_available_missing_views_and_live_file_discovery(library):
    ctx = NS(send=AsyncMock())
    bot = NS(wait_for=AsyncMock())
    await bloom_bot.perform_drama(bot, ctx, "available")
    text = "\n".join(call.args[0] for call in ctx.send.await_args_list)
    assert "1/4" in text and "✅ Ready" in text and "❌ Missing" not in text
    ctx.send.reset_mock()
    await bloom_bot.perform_drama(bot, ctx, "missing")
    text = "\n".join(call.args[0] for call in ctx.send.await_args_list)
    assert "1/4" in text and "❌ Missing Song (`missing_song.txt`)" in text and "✅ Ready" not in text
    (library / "missing_song.txt").write_text("Synthetic authorized test content", encoding="utf-8")
    ctx.send.reset_mock()
    await bloom_bot.perform_drama(bot, ctx, "available")
    text = "\n".join(call.args[0] for call in ctx.send.await_args_list)
    assert "2/4" in text and "✅ Missing Song" in text
    bot.wait_for.assert_not_awaited()


@pytest.mark.asyncio
async def test_epic_title_matching_normalizes_apostrophes_and_underscores(library, monkeypatch):
    monkeypatch.setattr(bloom_bot, "epic_songs", {"QA": ["We’ll Be Fine"]})
    ctx = NS(send=AsyncMock())
    bot = NS(wait_for=AsyncMock())
    for title in ("WE'LL BE FINE", "we’ll be fine", "well_be_fine"):
        ctx.send.reset_mock()
        await bloom_bot.perform_drama(bot, ctx, title)
        assert "well_be_fine.txt" in ctx.send.call_args.args[0]
    bot.wait_for.assert_not_awaited()
