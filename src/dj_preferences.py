"""Per-server DJ preference history for explicitly supplied local audio files."""
from pathlib import Path
import json
import math
import os
import random
import tempfile

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "localtracks" / "dj"
STATE = ROOT / "config" / "dj_preferences.json"
EXTENSIONS = {".mp3", ".flac", ".ogg", ".opus", ".wav", ".m4a", ".aac"}


def tracks(root=None):
    """Only files inside the authorized DJ directory; never URLs or symlinks."""
    root = (root or LIBRARY).resolve()
    if not root.is_dir():
        return []
    return sorted(
        path for path in root.rglob("*")
        if path.is_file() and not path.is_symlink()
        and path.suffix.lower() in EXTENSIONS and path.resolve().is_relative_to(root)
    )


def track_key(path, root=None):
    root = (root or LIBRARY).resolve()
    return path.resolve().relative_to(root).as_posix()


def title_key(title):
    return " ".join(title.casefold().split())[:200]


def read_state():
    if not STATE.exists():
        return {}
    return json.loads(STATE.read_text(encoding="utf-8"))


def save_state(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=STATE.parent, delete=False
    ) as file:
        json.dump(state, file, indent=2)
        tmp = Path(file.name)
    os.replace(tmp, STATE)


def preferences(guild_id):
    return read_state().get(str(guild_id), {"tracks": {}, "titles": {}, "recent": []})


def record_title(guild_id, title):
    """Remember a user-selected title as metadata only, never store stream URLs."""
    state = read_state()
    data = state.setdefault(str(guild_id), {"tracks": {}, "titles": {}, "recent": []})
    key = title_key(title)
    if not key:
        return
    data["titles"][key] = data["titles"].get(key, 0) + 1
    save_state(state)


def record(guild_id, key, event):
    if event not in {"plays", "likes", "dislikes", "skips"}:
        raise ValueError("Unknown preference event")
    state = read_state()
    data = state.setdefault(str(guild_id), {"tracks": {}, "titles": {}, "recent": []})
    stats = data["tracks"].setdefault(key, {})
    stats[event] = stats.get(event, 0) + 1
    if event == "plays":
        data["recent"] = (data["recent"] + [key])[-5:]
    save_state(state)


def weight(key, data):
    stats = data["tracks"].get(key, {})
    title = title_key(Path(key).stem)
    manual = data["titles"].get(title, 0)
    # Enjoyment matters more than frequency; new tracks still have a chance.
    return max(
        0.1, 1 + 2 * stats.get("likes", 0) + math.log1p(manual)
        + 0.25 * math.log1p(stats.get("plays", 0))
        - 1.5 * stats.get("dislikes", 0) - stats.get("skips", 0)
    )


def recommend(paths, data, root=None, rng=random):
    """Weighted rotation, excluding recently played tracks when alternatives exist."""
    if not paths:
        return None
    pool = [p for p in paths if track_key(p, root) not in data["recent"][-2:]]
    pool = pool or paths
    return rng.choices(pool, weights=[weight(track_key(p, root), data) for p in pool], k=1)[0]


def resolve_track(query, root=None):
    """Resolve an exact local path or unique title. Never accept URLs or absolute paths."""
    if "://" in query or Path(query).is_absolute() or ".." in Path(query).parts:
        return None
    value = query.strip().casefold()
    matches = [track for track in tracks(root) if value in {
        track_key(track, root).casefold(), track.stem.casefold()
    }]
    return matches[0] if len(matches) == 1 else None
