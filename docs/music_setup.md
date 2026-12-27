# Music Setup

BloomBot and the `music_cog.py` rely on FFmpeg for audio playback. Install it using your package manager:

```bash
# Debian/Ubuntu
sudo apt-get install ffmpeg

# macOS (Homebrew)
brew install ffmpeg
```

For advanced playback via Lavalink, make sure a Lavalink server is running and update the connection details inside `media_player.py` if needed.

Place audio you are authorized to share in [`localtracks/dj`](../localtracks/dj). Use `!play <track title>` or `!dj start rotate` in the full squad; standalone Bloom uses `*play <track title>`. The player does not fetch external music URLs. Spotify lookup offers links for listening in your own Spotify client. BloomBot looks for lyrics in `localtracks/epic_lyrics` when you use `*drama`.


## Spotify Listen Along (no local music library)

Use `*spotify <song or artist>`, `*spotify playlist <mood>`,
`*spotify recommend <mood>`, or share an official Spotify link. The commands
work without developer credentials by linking to Spotify search. If configured,
the optional Spotify Web API gives track metadata; failure falls back to search.
Run `*listenalong` for official Discord connection and invitation instructions.
Participating friends need Spotify Premium and play on their own devices.
No Spotify audio is downloaded, cached, or forwarded to Discord voice.
