# Music Setup

Bloom and the resident DJ use FFmpeg for local Opus playback. The installer pins discord.py 2.7.1 with PyNaCl and davey for Discord’s encrypted DAVE voice protocol. FFmpeg and its diagnostic companion FFprobe are external tools and are optional for text-only play. Install them separately using an appropriate package manager:

```bash
# Windows (PowerShell; installs both executables)
winget install --id Gyan.FFmpeg -e

# Debian/Ubuntu
sudo apt-get install ffmpeg

# macOS (Homebrew)
brew install ffmpeg
```

Check both with `ffmpeg -version` and `ffprobe -version`, or run `python install.py --doctor`. If recently installed, reopen the terminal to refresh PATH. The normal local DJ does not require a Lavalink server. The legacy media helper imports the Lavalink Python client, which is included in the runtime manifest.

Place audio you are authorized to share in [`localtracks/dj`](../localtracks/dj). Use `*play <exact title or library-relative path>` or `*dj start rotate` in Bot Playground. Both the full squad and standalone Bloom use her `*` prefix. For a nested library path use forward slashes, e.g. `folder/example.wav`. Queue controls require the same voice channel when the bot is connected. The resident DJ shows a single updated now-playing panel with Like, Dislike, Skip and Stop buttons. Listeners can vote once for each track; Skip and Stop require Manage Server plus membership in the active voice channel. Old buttons expire and cannot change a newer track. Typed `*dj like`, `*dj dislike`, `*dj skip`, and `*dj stop` remain available.

Only regular authorized local audio is accepted; symlinks, hard links, junctions, external URLs, playlists and directory traversal are rejected. A queue independently stores checked path identity and verified open-file identity, rechecks both at playback, then passes a held local file stream to an encoder restricted to audio formats and stdin protocols. Windows uses the native file change time for the held handle, so valid files with differing path and descriptor timestamps play normally while modifications still fail verification, including same-size edits with a restored modification timestamp. Replaced, changed or unavailable queued files are skipped, not opened by their new filename. Scans are bounded (up to 5,000 entries, 1,000 tracks, 12 path components, 512 MiB per file), and a manual queue has at most 40 tracks. Some containers that require random-access decoding (especially some M4A files) may not work with protected streaming input; use compatible local WAV, FLAC, MP3, OGG/Opus or AAC you are authorized to share. Keep FFmpeg current.

Listening preferences keep aggregate per-server counts and a five-track recent list, never listener IDs or recordings, with at most 2,000 new track/title keys per server. Existing preference counts are retained. The player does not fetch external music URLs. Spotify lookup offers links for listening in your own Spotify client. BloomBot looks for authorized local text in `localtracks/epic_lyrics` when you use `*drama`. Text gameplay and chat continue even without FFmpeg or a configured voice channel.


## Spotify Listen Along (no local music library)

Use `*spotify <song or artist>`, `*spotify playlist <mood>`,
`*spotify recommend <mood>`, or share an official Spotify link. The commands
work without developer credentials by linking to Spotify search. If configured,
the optional Spotify Web API gives track metadata; failure falls back to search.
Run `*listenalong` for official Discord connection and invitation instructions.
Participating friends need Spotify Premium and play on their own devices.
No Spotify audio is downloaded, cached, or forwarded to Discord voice.
