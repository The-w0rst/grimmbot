import random
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock

import pytest

from src import dj_preferences as dj
from cogs.dj_cog import DJCog
from cogs.music_cog import MusicCog


@pytest.fixture
def library(tmp_path, monkeypatch):
    monkeypatch.setattr(dj, "STATE", tmp_path / "preferences.json")
    root = tmp_path / "audio"
    root.mkdir()
    monkeypatch.setattr(dj, "LIBRARY", root)
    for title in ("Alpha", "Beta", "Gamma"):
        (root / f"{title}.wav").touch()
    return root


def test_local_library_excludes_links_and_unknown_extensions(library, tmp_path):
    (library / "link.txt").write_text("https://example.com/audio")
    outside = tmp_path / "outside.wav"
    outside.touch()
    assert [p.name for p in dj.tracks()] == ["Alpha.wav", "Beta.wav", "Gamma.wav"]
    with pytest.raises(ValueError):
        dj.track_key(outside)


def test_local_library_excludes_real_symlinks(library, tmp_path):
    outside = tmp_path / "outside.wav"
    outside.touch()
    try:
        (library / "outside.wav").symlink_to(outside)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows account lacks the symlink creation privilege")
        raise
    assert [p.name for p in dj.tracks()] == ["Alpha.wav", "Beta.wav", "Gamma.wav"]
    with pytest.raises(ValueError):
        dj.track_key(library / "outside.wav")


def test_preferences_persist_per_guild_and_recent_tracks_rotate(library):
    dj.record(1, "Alpha.wav", "likes")
    dj.record(1, "Alpha.wav", "plays")
    dj.record(1, "Beta.wav", "plays")
    dj.record_title(2, "Gamma")
    assert dj.preferences(2)["tracks"] == {}
    assert dj.preferences(2)["titles"]["gamma"] == 1
    assert dj.weight("Alpha.wav", dj.preferences(1)) > dj.weight("Gamma.wav", dj.preferences(1))
    assert dj.recommend(dj.tracks(), dj.preferences(1), rng=random.Random(1)).name == "Gamma.wav"
    assert dj.recommend([library / "Alpha.wav"], dj.preferences(1)).name == "Alpha.wav"


@pytest.mark.asyncio
async def test_single_vote_per_listener_per_track(library):
    cog = DJCog(None)
    channel = object()
    session = NS(voice=NS(channel=channel), current="Alpha.wav", voted=set())
    cog.sessions[1] = session
    ctx = NS(guild=NS(id=1), author=NS(id=7, voice=NS(channel=channel)), send=AsyncMock())
    await cog.vote(ctx, "likes")
    await cog.vote(ctx, "likes")
    assert dj.preferences(1)["tracks"]["Alpha.wav"]["likes"] == 1
    assert "7" not in dj.STATE.read_text()


@pytest.mark.asyncio
async def test_dj_does_not_connect_without_local_library(monkeypatch, tmp_path):
    monkeypatch.setattr(dj, "LIBRARY", tmp_path / "nonexistent")
    cog = DJCog(None)
    voice = NS(channel=NS(connect=AsyncMock()))
    ctx = NS(author=NS(voice=voice), send=AsyncMock())
    await cog.start.callback(cog, ctx)
    voice.channel.connect.assert_not_awaited()


@pytest.mark.asyncio
async def test_spotify_optional_link_does_not_call_web(monkeypatch):
    cog = MusicCog(None)
    mock_get = MagicMock(side_effect=AssertionError("network call"))
    monkeypatch.setattr("cogs.music_cog.requests.get", mock_get)
    ctx = NS(send=AsyncMock())
    await cog.spotify.callback(cog, ctx, query="https://open.spotify.com/track/example")
    assert "Spotify client" in ctx.send.call_args.args[0]
    mock_get.assert_not_called()


def test_no_external_music_candidates(library):
    assert dj.recommend([], dj.preferences(1)) is None
    assert all(isinstance(path, Path) for path in dj.tracks())


@pytest.mark.asyncio
async def test_spotify_search_without_credentials(monkeypatch):
    monkeypatch.delenv("SPOTIFY_CLIENT_ID", raising=False)
    monkeypatch.delenv("SPOTIFY_CLIENT_SECRET", raising=False)
    cog = MusicCog(None)
    ctx = NS(send=AsyncMock())
    await cog.spotify.callback(cog, ctx, query="lofi & jazz")
    assert "https://open.spotify.com/search/lofi%20%26%20jazz" in ctx.send.call_args.args[0]
    await cog.spotify.callback(cog, ctx, query="playlist rainy day")
    assert "rainy%20day%20playlist" in ctx.send.call_args.args[0]
    await cog.spotify.callback(cog, ctx, query="recommend synthwave")
    assert "synthwave%20playlist" in ctx.send.call_args.args[0]


@pytest.mark.asyncio
async def test_spotify_listenalong_instructions():
    cog = MusicCog(None)
    ctx = NS(send=AsyncMock())
    await cog.listenalong.callback(cog, ctx)
    message = ctx.send.call_args.args[0]
    assert "Premium" in message and "own Spotify client" in message
    assert "support.discord.com" in message
