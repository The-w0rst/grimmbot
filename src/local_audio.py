"""Playback of a held, previously authorized regular file. No network inputs."""
import asyncio
import shutil
from weakref import WeakValueDictionary

import discord

from src import dj_preferences as prefs

# Force only compiled-in local demuxers and stdin protocols. Recent FFmpeg
# interprets "-" as fd:0, older versions as pipe:0. A playlist or
# remote reference disguised as an audio extension cannot trigger another open.
INPUT_OPTIONS = "-protocol_whitelist pipe,fd -format_whitelist wav,mp3,flac,ogg,mov,aac -vn -sn -dn"


class _HeldFile:
    def __init__(self, stream, identity):
        self.stream = stream
        self.identity = identity
        self.remaining = identity[2]

    def read(self, size):
        try:
            if self.remaining <= 0 or prefs._descriptor_identity(self.stream.fileno()) != self.identity:
                return b""
            data = self.stream.read(min(size, self.remaining))
            if prefs._descriptor_identity(self.stream.fileno()) != self.identity:
                return b""
            self.remaining -= len(data)
            return data
        except (OSError, ValueError):
            return b""

    def close(self):
        self.stream.close()


class OwnedAudioSource(discord.AudioSource):
    """discord.py owns the encoder; we explicitly own and release the input FD."""
    def __init__(self, source, held):
        self.source = source
        self.held = held
        self._saw_packet = False
        self._decode_error = None

    def read(self):
        packet = self.source.read()
        if packet:
            self._saw_packet = True
        elif not self._saw_packet:
            self._decode_error = RuntimeError("Local file produced no playable audio")
        return packet

    def is_opus(self):
        return self.source.is_opus()

    @property
    def _current_error(self):
        return self._decode_error or getattr(self.source, "_current_error", None)

    def cleanup(self):
        try:
            self.source.cleanup()
        finally:
            self.held.close()


def create_source(ticket):
    """Revalidate identity, hold the file and pipe it to an Opus encoder."""
    executable = shutil.which("ffmpeg")
    if not executable:
        raise RuntimeError("Local FFmpeg audio encoder is unavailable")
    held = _HeldFile(prefs.open_track(ticket), ticket.identity)
    try:
        source = discord.FFmpegOpusAudio(held, executable=executable, pipe=True, before_options=INPUT_OPTIONS)
    except BaseException:
        held.close()
        raise
    return OwnedAudioSource(source, held)


def voice_lock(bot, guild_id, fallback):
    """Manual and resident queues must not start concurrently in one guild."""
    if bot is None:
        locks = fallback
    else:
        locks = getattr(bot, "_local_audio_locks", None)
        if locks is None:
            locks = WeakValueDictionary()
            bot._local_audio_locks = locks
    lock = locks.get(guild_id)
    if lock is None:
        lock = asyncio.Lock()
        locks[guild_id] = lock
    return lock
