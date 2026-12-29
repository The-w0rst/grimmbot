"""Per-server DJ preference history for explicitly supplied local audio files."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import json
import math
import os
import random
import stat
import tempfile

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "localtracks" / "dj"
STATE = ROOT / "config" / "dj_preferences.json"
EXTENSIONS = {".mp3", ".flac", ".ogg", ".opus", ".wav", ".m4a", ".aac"}


# Bound directory traversal and avoid unbounded scans of arbitrarily large trees.
MAX_SCAN_ENTRIES = 5000
MAX_TRACKS = 1000
MAX_DEPTH = 12
MAX_TRACK_BYTES = 512 * 1024 * 1024
MAX_PREFERENCE_KEYS = 2000
_WINDOWS = os.name == "nt"


@dataclass(frozen=True)
class TrackTicket:
    key: str
    identity: tuple[int, int, int, int, int]
    path_identity: tuple[int, int, int, int, int]


def _linked(info):
    return (stat.S_ISLNK(info.st_mode)
            or bool(getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)))


def _library(root=None):
    raw = Path(root or LIBRARY).absolute()
    # Do not silently normalize a linked ancestor into a different library.
    if raw.resolve(strict=True) != raw:
        raise ValueError("Unsafe local music library")
    info = raw.lstat()
    if _linked(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError("Unsafe local music library")
    return raw


def _checked_path(path, root=None):
    base = _library(root)
    path = Path(path).absolute()
    parts = path.relative_to(base).parts
    if not parts or len(parts) > MAX_DEPTH or ".." in parts or path.suffix.lower() not in EXTENSIONS:
        raise ValueError("Unsafe track path")
    current = base
    for index, name in enumerate(parts):
        current = current / name
        info = current.lstat()
        if _linked(info):
            raise ValueError("Linked music paths are not allowed")
        if index < len(parts) - 1 and not stat.S_ISDIR(info.st_mode):
            raise ValueError("Invalid track folder")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_TRACK_BYTES:
        raise ValueError("Track must be a regular, single-link, bounded local file")
    if path.resolve(strict=True) != path:
        raise ValueError("Unsafe track path")
    return path, info


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


@lru_cache(maxsize=1)
def _windows_basic_info_reader():
    import ctypes
    from ctypes import wintypes

    class FileBasicInfo(ctypes.Structure):
        _fields_ = [
            ("CreationTime", ctypes.c_int64), ("LastAccessTime", ctypes.c_int64),
            ("LastWriteTime", ctypes.c_int64), ("ChangeTime", ctypes.c_int64),
            ("FileAttributes", wintypes.DWORD),
        ]

    get_info = ctypes.WinDLL("kernel32", use_last_error=True).GetFileInformationByHandleEx
    get_info.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    get_info.restype = wintypes.BOOL
    return FileBasicInfo, get_info


def _windows_change_time(fd):
    """NTFS last metadata change, not the Python-version-dependent ctime."""
    import ctypes
    import msvcrt

    file_basic_info, get_info = _windows_basic_info_reader()
    info = file_basic_info()
    # FileBasicInfo (0) is available on all supported Windows versions.
    if not get_info(msvcrt.get_osfhandle(fd), 0, ctypes.byref(info), ctypes.sizeof(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    if info.ChangeTime <= 0:
        raise ValueError("Local file change time is unavailable")
    return info.ChangeTime


def _descriptor_info(fd):
    return os.fstat(fd)


def _descriptor_identity(fd, info=None):
    """Compare the held handle in its own timestamp namespace, on every read."""
    info = _descriptor_info(fd) if info is None else info
    if (_linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_size > MAX_TRACK_BYTES):
        raise ValueError("The queued file has changed")
    identity = _identity(info)
    if _WINDOWS:
        # Python 3.13 path and fd st_ctime can report different clock
        # semantics on the very same file. Native ChangeTime also preserves
        # modification detection on older Windows Python versions where
        # st_ctime is creation time for both.
        return (*identity[:4], _windows_change_time(fd))
    return identity


def _same_path_and_descriptor(path_info, opened):
    if not _WINDOWS:
        return _identity(path_info) == _identity(opened)
    # Volume, file index, size and modification time are the same namespace.
    # Python 3.12+ exposes creation time separately; in older Windows Python
    # st_ctime represents creation time. Never compare unlike ctime values
    # across the path and descriptor namespaces.
    return (_identity(path_info)[:4] == _identity(opened)[:4]
            and getattr(path_info, "st_birthtime_ns", path_info.st_ctime_ns)
            == getattr(opened, "st_birthtime_ns", opened.st_ctime_ns))


def _open_verified(path, expected_path, root=None, expected_descriptor=None):
    """Open a regular file only while the checked path and handle agree."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        opened = _descriptor_info(fd)
        descriptor = _descriptor_identity(fd, opened)
        _, latest = _checked_path(path, root)
        if (_identity(latest) != expected_path
                or not _same_path_and_descriptor(latest, opened)
                or _descriptor_identity(fd) != descriptor
                or (expected_descriptor is not None and descriptor != expected_descriptor)):
            raise ValueError("The queued file has changed")
        return os.fdopen(fd, "rb"), descriptor
    except BaseException:
        os.close(fd)
        raise


def track_ticket(path, root=None):
    """Authorize one checked file, capturing path and verified handle identities."""
    checked, info = _checked_path(path, root)
    path_identity = _identity(info)
    stream, descriptor = _open_verified(checked, path_identity, root)
    with stream:
        return TrackTicket(checked.relative_to(_library(root)).as_posix(), descriptor, path_identity)


def open_track(ticket, root=None):
    """Revalidate and open the exact file; consumers use this held stream, not a mutable pathname."""
    path, info = _checked_path(_library(root) / ticket.key, root)
    if _identity(info) != ticket.path_identity:
        raise ValueError("The queued file has changed")
    stream, _ = _open_verified(path, ticket.path_identity, root, ticket.identity)
    return stream


def tracks(root=None):
    """Only bounded, authorized regular files; never URLs, symlinks or junctions."""
    try:
        base = _library(root)
    except (OSError, ValueError, RuntimeError):
        return []
    found = []
    scanned = 0
    pending = [(base, 0)]
    while pending and scanned < MAX_SCAN_ENTRIES and len(found) < MAX_TRACKS:
        folder, depth = pending.pop()
        try:
            if _linked(folder.lstat()) or folder.resolve(strict=True) != folder:
                continue
            with os.scandir(folder) as entries:
                for entry in entries:
                    scanned += 1
                    if scanned > MAX_SCAN_ENTRIES or len(found) >= MAX_TRACKS:
                        break
                    path = Path(entry.path)
                    try:
                        info = entry.stat(follow_symlinks=False)
                        if _linked(info):
                            continue
                        if stat.S_ISDIR(info.st_mode) and depth < MAX_DEPTH - 1:
                            pending.append((path, depth + 1))
                        elif path.suffix.lower() in EXTENSIONS:
                            checked, _ = _checked_path(path, root)
                            found.append(checked)
                    except (OSError, ValueError, RuntimeError):
                        continue
        except OSError:
            continue
    return sorted(found)


def track_key(path, root=None):
    # Naming/indexing does not authorize playback. Only selected tracks are
    # opened for a verified ticket, avoiding a handle open for every DJ scan.
    checked, _ = _checked_path(path, root)
    return checked.relative_to(_library(root)).as_posix()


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
    if key not in data["titles"] and len(data["titles"]) >= MAX_PREFERENCE_KEYS:
        return
    data["titles"][key] = data["titles"].get(key, 0) + 1
    save_state(state)


def record(guild_id, key, event):
    if event not in {"plays", "likes", "dislikes", "skips"}:
        raise ValueError("Unknown preference event")
    state = read_state()
    data = state.setdefault(str(guild_id), {"tracks": {}, "titles": {}, "recent": []})
    if key not in data["tracks"] and len(data["tracks"]) >= MAX_PREFERENCE_KEYS:
        if event == "plays":
            data["recent"] = (data["recent"] + [key])[-5:]
            save_state(state)
        return False
    stats = data["tracks"].setdefault(key, {})
    stats[event] = stats.get(event, 0) + 1
    if event == "plays":
        data["recent"] = (data["recent"] + [key])[-5:]
    save_state(state)
    return True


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
    candidates = []
    for path in paths:
        try:
            candidates.append((path, track_key(path, root)))
        except (OSError, ValueError, RuntimeError):
            continue
    pool = [candidate for candidate in candidates if candidate[1] not in data["recent"][-2:]] or candidates
    if not pool:
        return None
    return rng.choices(pool, weights=[weight(key, data) for _, key in pool], k=1)[0][0]


def resolve_track(query, root=None):
    """Resolve an exact local path or unique title. Never accept URLs or absolute paths."""
    if (not query or len(query) > 300 or ":" in query or "\\" in query
            or Path(query).is_absolute() or ".." in Path(query).parts or "\x00" in query):
        return None
    value = query.strip().casefold()
    matches = []
    for track in tracks(root):
        try:
            if value in {track_key(track, root).casefold(), track.stem.casefold()}:
                matches.append(track)
        except (OSError, ValueError, RuntimeError):
            continue
    return matches[0] if len(matches) == 1 else None
