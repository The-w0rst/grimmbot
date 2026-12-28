# Music Setup

BloomBot and the `music_cog.py` rely on FFmpeg and FFprobe for audio playback. Python voice support (PyNaCl) is included in the installer, but these external executables are optional for text-only play. Install them separately using an appropriate package manager:

```bash
# Windows (PowerShell; installs both executables)
winget install --id Gyan.FFmpeg -e

# Debian/Ubuntu
sudo apt-get install ffmpeg

# macOS (Homebrew)
brew install ffmpeg
```

Check both with `ffmpeg -version` and `ffprobe -version`, or run `python install.py --doctor`. If recently installed, reopen the terminal to refresh PATH. The normal local DJ does not require a Lavalink server. The legacy media helper imports the Lavalink Python client, which is included in the runtime manifest.

Place audio you are authorized to share in [`localtracks/dj`](../localtracks/dj). Use `!play <track title>` or `!dj start rotate` in the full squad; standalone Bloom uses `*play <track title>`. The player does not fetch external music URLs. Spotify lookup offers links for listening in your own Spotify client. BloomBot looks for lyrics in `localtracks/epic_lyrics` when you use `*drama`.


## Spotify Listen Along (no local music library)

Use `*spotify <song or artist>`, `*spotify playlist <mood>`,
`*spotify recommend <mood>`, or share an official Spotify link. The commands
work without developer credentials by linking to Spotify search. If configured,
the optional Spotify Web API gives track metadata; failure falls back to search.
Run `*listenalong` for official Discord connection and invitation instructions.
Participating friends need Spotify Premium and play on their own devices.
No Spotify audio is downloaded, cached, or forwarded to Discord voice.
