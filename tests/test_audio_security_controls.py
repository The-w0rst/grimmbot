"""Private local audio identity, queue races and contextual DJ controls."""
import os
import math
import shutil
import struct
import time
import wave
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import pytest

from cogs.dj_cog import DJCog, Session, NowPlayingView
from cogs.music_cog import MusicCog
from src import dj_preferences as prefs, local_audio


@pytest.fixture
def library(tmp_path, monkeypatch):
    root = tmp_path / "library"
    root.mkdir()
    monkeypatch.setattr(prefs, "LIBRARY", root)
    monkeypatch.setattr(prefs, "STATE", tmp_path / "prefs.json")
    path = root / "synthetic.wav"
    # Test metadata bytes only, never protected or actual song content.
    path.write_bytes(b"synthetic data for decoder spy")
    return root, path


def test_replaced_or_modified_queued_file_fails_closed(library):
    root, path = library
    ticket = prefs.track_ticket(path)
    other = root / "replacement.wav"
    other.write_bytes(b"different identity")
    os.replace(other, path)
    with pytest.raises(ValueError, match="changed"):
        prefs.open_track(ticket)
    latest = prefs.track_ticket(path)
    path.write_bytes(b"modified")
    with pytest.raises(ValueError, match="changed"):
        prefs.open_track(latest)


def _overwrite_with_same_mtime(path):
    original = path.stat()
    content = path.read_bytes()
    time.sleep(0.05)
    path.write_bytes(bytes(value ^ 0xFF for value in content))
    os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns))
    assert path.stat().st_size == original.st_size
    assert path.stat().st_mtime_ns == original.st_mtime_ns


def test_same_size_restored_mtime_changes_invalidate_queue_and_held_stream(library):
    _, path = library
    # A real cross-platform filesystem regression, not only a mocked ticket.
    ticket = prefs.track_ticket(path)
    _overwrite_with_same_mtime(path)
    with pytest.raises(ValueError, match="changed"):
        prefs.open_track(ticket)
    fresh = prefs.track_ticket(path)
    held = local_audio._HeldFile(prefs.open_track(fresh), fresh.identity)
    try:
        assert held.read(1)
        _overwrite_with_same_mtime(path)
        assert held.read(1) == b""
    finally:
        held.close()


def test_windows_path_descriptor_timestamp_divergence_fails_only_on_actual_changes(library, monkeypatch):
    _, path = library
    checked = prefs._checked_path
    birth = 123
    change = 456

    # Simulate Python 3.13 Windows: path's ctime means creation; fstat's
    # ctime means metadata change. The birthtime field agrees in both.
    def fake_info(info, path_timestamp):
        return NS(st_mode=info.st_mode, st_nlink=info.st_nlink, st_size=info.st_size,
                  st_dev=info.st_dev, st_ino=info.st_ino, st_mtime_ns=info.st_mtime_ns,
                  st_ctime_ns=birth if path_timestamp else change, st_birthtime_ns=birth)

    def fake_checked(candidate, root=None):
        result, info = checked(candidate, root)
        return result, fake_info(info, True)

    monkeypatch.setattr(prefs, "_WINDOWS", True)
    monkeypatch.setattr(prefs, "_checked_path", fake_checked)
    monkeypatch.setattr(prefs, "_descriptor_info", lambda fd: fake_info(os.fstat(fd), False))
    monkeypatch.setattr(prefs, "_windows_change_time", lambda fd: change)
    ticket = prefs.track_ticket(path)
    assert ticket.path_identity[4] != ticket.identity[4]
    with prefs.open_track(ticket) as stream:
        assert stream.read() == b"synthetic data for decoder spy"
    _overwrite_with_same_mtime(path)
    change += 1
    assert prefs._identity(fake_checked(path)[1]) == ticket.path_identity
    with pytest.raises(ValueError, match="changed"):
        prefs.open_track(ticket)
    fresh = prefs.track_ticket(path)
    real_info = prefs._descriptor_info

    def wrong_file(fd):
        info = real_info(fd)
        info.st_ino += 1
        return info

    monkeypatch.setattr(prefs, "_descriptor_info", wrong_file)
    with pytest.raises(ValueError, match="changed"):
        prefs.open_track(fresh)


def test_genuine_wav_can_be_read_by_real_encoder_if_available(library):
    _, path = library
    # Original diagnostic signal, not any existing song; exercises the
    # exact protected local source entrypoint used by both Bloom queues.
    rate = 48_000
    frames = [int(1200 * math.sin(2 * math.pi * 440 * n / rate)) for n in range(rate // 5)]
    with wave.open(str(path), "wb") as target:
        target.setparams((1, 2, rate, len(frames), "NONE", "not compressed"))
        target.writeframes(struct.pack("<" + "h" * len(frames), *frames))
    ticket = prefs.track_ticket(path)
    with prefs.open_track(ticket) as stream, wave.open(stream, "rb") as probe:
        assert probe.getframerate() == rate
        assert probe.getnframes() == len(frames)
        assert len(probe.readframes(len(frames))) == len(frames) * 2
    if not shutil.which("ffmpeg"):
        return  # The real file/open verification still ran; encoder is optional.
    source = local_audio.create_source(ticket)
    try:
        assert source.is_opus()
        packet_count = 0
        while source.read():
            packet_count += 1
        assert packet_count > 0, "FFmpeg produced no packets for a valid PCM WAV"
        assert source._current_error is None
    finally:
        source.cleanup()


def test_hardlinks_and_nested_links_are_not_authorized(library, tmp_path):
    root, path = library
    link = root / "linked.wav"
    try:
        os.link(path, link)
    except OSError:
        pytest.skip("File system does not permit hard links")
    assert prefs.tracks() == []
    with pytest.raises(ValueError):
        prefs.track_ticket(link)
    link.unlink()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "external.wav").touch()
    try:
        (root / "linked-folder").symlink_to(outside, target_is_directory=True)
    except OSError:
        return  # hard-link checks still ran; creation permission is platform-dependent
    assert prefs.tracks() == [path]
    with pytest.raises(ValueError):
        prefs.track_ticket(root / "linked-folder" / "external.wav")


def test_library_scan_and_size_are_bounded(library, monkeypatch):
    root, path = library
    for index in range(10):
        (root / f"extra-{index}.wav").touch()
    monkeypatch.setattr(prefs, "MAX_TRACKS", 3)
    assert len(prefs.tracks()) == 3
    monkeypatch.setattr(prefs, "MAX_SCAN_ENTRIES", 1)
    assert len(prefs.tracks()) <= 1
    monkeypatch.setattr(prefs, "MAX_TRACK_BYTES", 1)
    with pytest.raises(ValueError):
        prefs.track_ticket(path)
    for query in ("https://example.test/a.wav", "../x.wav", "C:\\x.wav", "//server/share.wav", "file:a.wav"):
        assert prefs.resolve_track(query) is None


def test_encoder_receives_held_file_and_no_network_protocols(library, monkeypatch):
    _, path = library
    ticket = prefs.track_ticket(path)
    decoder = NS(read=Mock(return_value=b""), is_opus=Mock(return_value=True), cleanup=Mock())
    spy = Mock(return_value=decoder)
    monkeypatch.setattr(local_audio.discord, "FFmpegOpusAudio", spy)
    monkeypatch.setattr(local_audio.shutil, "which", lambda _: "ffmpeg")
    source = local_audio.create_source(ticket)
    held = spy.call_args.args[0]
    assert not isinstance(held, str)
    assert spy.call_args.kwargs["pipe"] is True
    assert "-protocol_whitelist pipe" in spy.call_args.kwargs["before_options"]
    assert "-format_whitelist" in spy.call_args.kwargs["before_options"]
    assert held.read(4096) == b"synthetic data for decoder spy"
    assert held.read(4096) == b""
    source.cleanup()
    assert held.stream.closed
    decoder.cleanup.assert_called_once()


@pytest.mark.asyncio
async def test_manual_queue_revalidates_and_advances_after_bad_file(library, monkeypatch):
    root, path = library
    stale = prefs.track_ticket(path)
    path.write_bytes(b"new content")
    valid = prefs.track_ticket(path)
    bot = NS(get_cog=lambda _: None)
    cog = MusicCog(bot)
    voice = NS(is_connected=lambda: True, is_playing=lambda: False, is_paused=lambda: False, play=Mock())
    ctx = NS(guild=NS(id=1), voice_client=voice, send=AsyncMock())
    cog.queues[1] = [{"ticket": stale, "title": "old"}, {"ticket": valid, "title": "valid"}]
    decoder = NS(read=Mock(return_value=b""), is_opus=Mock(return_value=True), cleanup=Mock())
    spy = Mock(return_value=decoder)
    monkeypatch.setattr(local_audio.discord, "FFmpegOpusAudio", spy)
    monkeypatch.setattr(local_audio.shutil, "which", lambda _: "ffmpeg")
    await cog.play_next(ctx)
    spy.assert_called_once()
    voice.play.assert_called_once()
    assert "Skipped" in ctx.send.await_args_list[0].args[0]
    assert "Now playing: valid" in ctx.send.await_args_list[-1].args[0]
    voice.play.call_args.args[0].cleanup()


@pytest.mark.asyncio
async def test_buttons_are_track_and_voice_bound_and_match_typed_permissions(library):
    cog = DJCog(None)
    channel = object()
    voice = NS(channel=channel, is_connected=lambda: True, is_playing=lambda: True, is_paused=lambda: False,
               stop=Mock(), disconnect=AsyncMock())
    session = Session(voice, object(), current="synthetic.wav", generation=object())
    cog.sessions[1] = session
    user = NS(id=44, voice=NS(channel=channel), guild_permissions=NS(manage_guild=False))
    interaction = NS(guild_id=1, user=user)
    assert "expired" in await cog.button_action(interaction, 1, session, object(), "likes")
    interaction.guild_id = 2
    assert "expired" in await cog.button_action(interaction, 1, session, session.generation, "likes")
    interaction.guild_id = 1
    user.voice.channel = object()
    assert "Join" in await cog.button_action(interaction, 1, session, session.generation, "likes")
    user.voice.channel = channel
    assert "Preference saved" in await cog.button_action(interaction, 1, session, session.generation, "likes")
    typed = NS(guild=NS(id=1), author=user, send=AsyncMock())
    await cog.vote(typed, "dislikes")
    assert "already voted" in typed.send.call_args.args[0]
    assert "Manage Server" in await cog.button_action(interaction, 1, session, session.generation, "skips")
    voice.stop.assert_not_called()
    user.guild_permissions.manage_guild = True
    assert "Skipped" in await cog.button_action(interaction, 1, session, session.generation, "skips")
    voice.stop.assert_called_once()
    assert "expired" in await cog.button_action(interaction, 1, session, session.generation, "skips")
    view = NowPlayingView(cog, 1, session, session.generation)
    assert len(view.children) == 4
    view.stop()


@pytest.mark.asyncio
async def test_same_lock_protects_manual_and_resident_interleaving():
    bot = NS()
    manual = MusicCog(bot)
    dj = DJCog(bot)
    a = local_audio.voice_lock(bot, 7, manual.locks)
    b = local_audio.voice_lock(bot, 7, dj.locks)
    assert a is b
    assert a is not local_audio.voice_lock(bot, 8, dj.locks)
    async with a:
        assert b.locked()


def test_voice_runtime_dependencies_are_present_in_manifest_and_diagnostics():
    import importlib.metadata as metadata
    import install
    manifest = Path(install.REQUIREMENTS).read_text()
    assert "discord.py[voice]==2.7.1" in manifest
    assert "davey" in install.EXTRA_DISTRIBUTIONS and "davey" in install.RUNTIME_IMPORTS
    # This test runs in the fully resolved project environment in CI.
    assert metadata.version("discord.py") == "2.7.1"
    assert metadata.version("davey") and metadata.version("PyNaCl")


def test_local_preferences_cap_new_keys_without_erasing_existing(library, monkeypatch):
    monkeypatch.setattr(prefs, "MAX_PREFERENCE_KEYS", 1)
    assert prefs.record(1, "synthetic.wav", "likes")
    assert not prefs.record(1, "another.wav", "likes")
    assert prefs.record(1, "synthetic.wav", "likes")
    assert prefs.preferences(1)["tracks"] == {"synthetic.wav": {"likes": 2}}
    prefs.record_title(1, "first")
    prefs.record_title(1, "second")
    assert prefs.preferences(1)["titles"] == {"first": 1}


def test_empty_decoder_reports_error_even_before_ffmpeg_exits(library, monkeypatch):
    _, path = library
    decoder = NS(read=lambda: b"", is_opus=lambda: True, cleanup=Mock())
    monkeypatch.setattr(local_audio.discord, "FFmpegOpusAudio", Mock(return_value=decoder))
    monkeypatch.setattr(local_audio.shutil, "which", lambda _: "ffmpeg")
    source = local_audio.create_source(prefs.track_ticket(path))
    assert source.read() == b"" and source._current_error
    source.cleanup()
