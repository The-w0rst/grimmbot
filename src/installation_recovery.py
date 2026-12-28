"""One local, bounded runtime recovery bundle. Never archives credentials/media."""
from __future__ import annotations

from contextlib import ExitStack, closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import struct
import subprocess
import tempfile
import time
import zipfile
import zlib

from src.runtime_lock import PERSONAS, RuntimeLock

BUNDLE = "recovery-backup.zip"
BUILD = ".recovery-build"
TRANSACTION = ".recovery-txn"
MANIFEST = "manifest.json"
VERSION = 1
MAX_BYTES = 256 * 1024**2
MAX_FILE = 128 * 1024**2
MAX_JSON = 16 * 1024**2
MAX_MANIFEST = 64 * 1024
CHUNK = 1024**2
DB_NAMES = (
    "campaigns.sqlite3", "campaign_hall.sqlite3", "campaign_whispers.sqlite3",
    "campaign_welcome.sqlite3", "character_bonds.sqlite3", "durable_events.sqlite3",
    "gift_schedule.sqlite3", "guild_data.sqlite3", "judge_cases.sqlite3",
    "local_events.sqlite3", "moderation_warnings.sqlite3", "nickname_effects.sqlite3",
    "onboarding_picker.sqlite3", "reaction_roles.sqlite3", "squad_events.sqlite3",
)
JSON_NAMES = (
    "guild_layouts.json", "guild_access_backups.json", "dj_preferences.json",
    "personalities.local.json", "custom_commands.local.json", "custom_commands.json",
    "tags.json", "curse_effects.json",
)
STATE_NAMES = tuple(sorted((*DB_NAMES, *JSON_NAMES)))
SIDECAR_NAMES = tuple(f"{name}{suffix}" for name in DB_NAMES for suffix in ("-wal", "-shm", "-journal"))
RESTORE_NAMES = tuple(sorted((*STATE_NAMES, *SIDECAR_NAMES, "guild_layouts.json.bak")))


class RecoveryError(Exception):
    """Fixed safe owner-facing failure message; does not contain data contents."""


def _linked(info):
    # Reject Windows junctions/reparse points as well as POSIX symlinks.
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _file(path):
    """Return lstat for an ordinary unlinked file, or None for absence."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if _linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
        raise RecoveryError(f"Refusing a linked or non-regular recovery file: {path.name}.")
    return info


def _directory(path, *, create=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if not create:
            return False
        path.mkdir(mode=0o700)
        info = path.lstat()
    if _linked(info) or not stat.S_ISDIR(info.st_mode):
        raise RecoveryError(f"Refusing a linked or non-directory recovery path: {path.name}.")
    return True


def _config(root, create=False):
    path = Path(root).resolve() / "config"
    _directory(path, create=create)
    return path


@contextmanager
def maintenance(root, *, resume=False):
    """Hold the same four OS locks as real entrypoints, not PID heuristics."""
    config = _config(root, create=True)
    if not resume and os.path.lexists(config / TRANSACTION):
        raise RecoveryError("A restore was interrupted. Run install.py --restore-recover while the bots are stopped.")
    with ExitStack() as stack:
        for persona in PERSONAS:
            lock = RuntimeLock(persona, config, maintenance=True)
            # Validate before opening; do not follow a redirected lock file.
            _file(lock.path)
            if not lock.acquire():
                raise RecoveryError("Stop all four bots before backup, restore or update; a runtime lock is active.")
            stack.callback(lock.close)
        if not resume and os.path.lexists(config / TRANSACTION):
            raise RecoveryError("A restore was interrupted. Run install.py --restore-recover first.")
        yield config


def _private(path):
    # Windows uses the user's existing directory ACL; no world-readable mode change.
    if os.name != "nt":
        path.chmod(0o700 if path.is_dir() else 0o600)


def _sync(path):
    with path.open("rb+") as stream:
        os.fsync(stream.fileno())


def _sync_dir(path):
    if os.name != "nt":
        try:
            fd = os.open(path, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError:
            # Some filesystems do not support directory fsync.
            pass


def _head(root):
    try:
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, timeout=5, text=True)
        value = proc.stdout.strip()
        if proc.returncode == 0 and len(value) in (40, 64) and all(c in "0123456789abcdef" for c in value):
            return value
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def _check_db(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise RecoveryError(f"SQLite integrity check failed: {path.name}.")


def _snapshot_db(source, target):
    deadline = time.monotonic() + 90

    def progress(status, remaining, total):
        if remaining and time.monotonic() > deadline:
            raise RecoveryError(f"Timed out verifying SQLite snapshot: {source.name}.")
        if total * page_size > MAX_FILE:
            raise RecoveryError(f"Database exceeds recovery size limit: {source.name}.")

    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as old:
        page_size = old.execute("PRAGMA page_size").fetchone()[0]
        page_count = old.execute("PRAGMA page_count").fetchone()[0]
        if page_size * page_count > MAX_FILE:
            raise RecoveryError(f"Database exceeds recovery size limit: {source.name}.")
        with closing(sqlite3.connect(target, timeout=2)) as new:
            old.backup(new, pages=128, progress=progress, sleep=0.05)
            # The copied database is self-contained, independent of any live WAL.
            if new.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
                raise RecoveryError(f"Unable to prepare self-contained database: {source.name}.")
    _private(target)
    _check_db(target)


def _check_json(path):
    if path.stat().st_size > MAX_JSON:
        raise RecoveryError(f"JSON data exceeds recovery size limit: {path.name}.")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, (dict, list)):
            raise ValueError
    except (UnicodeError, ValueError, RecursionError):
        raise RecoveryError(f"Invalid JSON recovery data: {path.name}.") from None


def _digest(path):
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(CHUNK), b""):
            size += len(block)
            if size > MAX_FILE:
                raise RecoveryError(f"Recovery file exceeds size limit: {path.name}.")
            digest.update(block)
    return {"size": size, "sha256": digest.hexdigest()}


def _write_json(path, value):
    """Atomic journal write; never embeds data file contents."""
    temporary = path.with_suffix(".tmp")
    _file(temporary)
    with temporary.open("w", encoding="utf-8") as stream:
        _private(temporary)
        json.dump(value, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    _sync_dir(path.parent)


def _clean_flat(path, allowed):
    """Never recursively delete an unexpected file, directory, or linked path."""
    if not _directory(path):
        return
    for item in path.iterdir():
        if item.name not in allowed:
            raise RecoveryError(f"Unrecognized recovery staging entry: {item.name}.")
        _file(item)
    for item in path.iterdir():
        item.unlink()
    path.rmdir()


def _clear_build(path):
    _clean_flat(path, {*STATE_NAMES, *SIDECAR_NAMES, BUNDLE})


def _manifest(bundle):
    """Check exact archive names and bounds before reading any contents."""
    if bundle.filename is None:
        raise RecoveryError("Recovery bundle is unavailable.")
    entries = bundle.infolist()
    names = [entry.filename for entry in entries]
    if len(names) != len(set(names)) or len(names) > len(STATE_NAMES) + 1:
        raise RecoveryError("Unexpected or duplicate recovery archive entries.")
    if MANIFEST not in names or not set(names) <= {*STATE_NAMES, MANIFEST}:
        raise RecoveryError("Recovery archive contains an unapproved path.")
    for entry in entries:
        mode = stat.S_IFMT(entry.external_attr >> 16)
        if (entry.is_dir() or mode not in (0, stat.S_IFREG) or entry.flag_bits & 1
                or entry.file_size > (MAX_MANIFEST if entry.filename == MANIFEST else MAX_FILE)):
            raise RecoveryError("Recovery archive contains an unsupported or oversized entry.")
    if sum(entry.file_size for entry in entries if entry.filename != MANIFEST) > MAX_BYTES:
        raise RecoveryError("Recovery archive exceeds the total size limit.")
    try:
        manifest = json.loads(bundle.read(MANIFEST))
        files = manifest["files"]
        created = datetime.fromisoformat(manifest["created"])
        commit = manifest["commit"]
        if (manifest.get("version") != VERSION or manifest.get("known") != list(STATE_NAMES)
                or not isinstance(files, dict) or set(files) != set(names) - {MANIFEST}
                or created.tzinfo is None or not files
                or (commit is not None and (not isinstance(commit, str) or len(commit) not in (40, 64)
                                            or any(c not in "0123456789abcdef" for c in commit)))):
            raise ValueError
        for name, info in files.items():
            if (not isinstance(info, dict) or type(info.get("size")) is not int
                    or info["size"] != bundle.getinfo(name).file_size
                    or not isinstance(info.get("sha256"), str) or len(info["sha256"]) != 64
                    or any(c not in "0123456789abcdef" for c in info["sha256"])):
                raise ValueError
    except (ValueError, KeyError, AttributeError, TypeError, OverflowError):
        raise RecoveryError("Recovery manifest is invalid or incompatible.") from None
    return manifest


def _check_zip_directory(path, size):
    """Only small, ordinary single-disk ZIP directories are expected here."""
    with path.open("rb") as stream:
        stream.seek(max(0, size - 65557))
        tail = stream.read(65557)
    marker = tail.rfind(b"PK\x05\x06")
    if marker < 0 or len(tail) - marker < 22:
        raise RecoveryError("Recovery archive has no complete directory.")
    _, disk, central_disk, disk_entries, entries, length, offset, comment = struct.unpack_from("<4s4H2LH", tail, marker)
    if (disk or central_disk or disk_entries != entries or not entries or entries > len(STATE_NAMES) + 1
            or length > MAX_MANIFEST * 2 or offset + length > size or marker + 22 + comment != len(tail)):
        raise RecoveryError("Recovery archive directory is unsupported or exceeds size limits.")


def _verify(path, destination):
    info = _file(path)
    if info is None or info.st_size > MAX_BYTES + MAX_MANIFEST + 1024**2:
        raise RecoveryError("No valid bounded recovery bundle was found.")
    try:
        _check_zip_directory(path, info.st_size)
        with zipfile.ZipFile(path, "r") as bundle:
            manifest = _manifest(bundle)
            for name, expected in manifest["files"].items():
                # Exact allowlisted bare names; never call ZipFile.extract or extractall.
                target = destination / name
                with bundle.open(name) as source, target.open("xb") as sink:
                    _private(target)
                    size = 0
                    digest = hashlib.sha256()
                    for block in iter(lambda: source.read(CHUNK), b""):
                        size += len(block)
                        if size > expected["size"]:
                            raise RecoveryError(f"Archive entry exceeds declared size: {name}.")
                        digest.update(block)
                        sink.write(block)
                if {"size": size, "sha256": digest.hexdigest()} != expected:
                    raise RecoveryError(f"Recovery checksum mismatch: {name}.")
                if name in DB_NAMES:
                    _check_db(target)
                else:
                    _check_json(target)
            return manifest
    except (zipfile.BadZipFile, sqlite3.Error, RuntimeError, OSError, NotImplementedError, EOFError, zlib.error, ValueError) as exc:
        raise RecoveryError(f"Recovery bundle could not be verified ({type(exc).__name__}).") from None


def create_backup(root, *, locked_config=None):
    """Replace the one rolling snapshot only after independently verifying it."""
    if locked_config is None:
        with maintenance(root) as config:
            return create_backup(root, locked_config=config)
    config = locked_config
    target = config / BUNDLE
    _file(target)
    build = config / BUILD
    # A crashed backup can leave this one bounded workspace; no numbered folders.
    _clear_build(build)
    _directory(build, create=True)
    _private(build)
    try:
        found = {}
        total = 0
        source_bytes = 0
        for name in STATE_NAMES:
            source = config / name
            info = _file(source)
            if info is None:
                continue
            source_bytes += info.st_size
            if info.st_size > MAX_FILE or source_bytes > MAX_BYTES:
                raise RecoveryError("Local runtime state exceeds the recovery size limit; previous backup preserved.")
            copy = build / name
            if name in DB_NAMES:
                for suffix in ("-wal", "-shm", "-journal"):
                    _file(config / (name + suffix))
                _snapshot_db(source, copy)
            else:
                if info.st_size > MAX_JSON:
                    raise RecoveryError(f"JSON recovery data is too large: {name}.")
                shutil.copyfile(source, copy)
                _private(copy)
                _check_json(copy)
            found[name] = _digest(copy)
            total += found[name]["size"]
            if total > MAX_BYTES:
                raise RecoveryError("Recovery data exceeds the total size limit; previous backup preserved.")
        if not found:
            raise RecoveryError("No supported runtime state exists yet; previous backup preserved.")
        manifest = {
            "version": VERSION, "known": list(STATE_NAMES), "files": found,
            "commit": _head(root), "created": datetime.now(timezone.utc).isoformat(),
        }
        candidate = build / BUNDLE
        with zipfile.ZipFile(candidate, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
            _private(candidate)
            bundle.writestr(MANIFEST, json.dumps(manifest, sort_keys=True))
            for name in found:
                bundle.write(build / name, name)
        # Verify the actual archive bytes, not just pre-compression source files.
        for name in found:
            (build / name).unlink()
        _verify(candidate, build)
        _sync(candidate)
        os.replace(candidate, target)
        _sync_dir(config)
        return manifest
    except (sqlite3.Error, OSError, zipfile.BadZipFile) as exc:
        raise RecoveryError(f"Backup could not be completed ({type(exc).__name__}); previous bundle preserved.") from None
    finally:
        _clear_build(build)


def _signature(info):
    if info is None:
        return None
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _restore_fingerprint(config):
    # lstat includes absent paths, SQLite sidecars, and file identity. It
    # rejects links without scanning data or reading unrelated credentials.
    signature = {name: _signature(_file(config / name)) for name in RESTORE_NAMES}
    for persona in PERSONAS:
        name = f"runtime-{persona}.lock"
        info = _file(config / name)
        # A fresh maintenance lock may create an empty file (one byte on
        # Windows). A real bot launch leaves its bounded activation marker.
        signature[name] = _signature(info) if info is not None and info.st_size > 1 else None
    return signature


def _restore_plan(config, manifest):
    present = manifest["files"]
    # Only exact known local paths are touched. A coherent restore removes state
    # absent at the snapshot and stale journal/backup sidecars, not other files.
    replace = sorted(set(present))
    remove = []
    for name in RESTORE_NAMES:
        info = _file(config / name)
        if info is not None and name not in present:
            remove.append(name)
    return replace, remove


def preview_restore(root):
    """Validate the fixed bundle and report only filenames and counts; no live writes."""
    config = _config(root)
    if os.path.lexists(config / TRANSACTION):
        raise RecoveryError("A prior restore was interrupted; run install.py --restore-recover first.")
    before = _restore_fingerprint(config)
    with tempfile.TemporaryDirectory(prefix="grimm-recovery-preview-") as directory:
        manifest = _verify(config / BUNDLE, Path(directory))
        replace, remove = _restore_plan(config, manifest)
    if _restore_fingerprint(config) != before:
        raise RecoveryError("Local state changed during preview; stop all bots and preview again.")
    return manifest, replace, remove, before


def _journal(txn):
    _directory(txn)
    path = txn / "journal.json"
    if _file(path) is None:
        # No journal means no live files had yet been moved.
        return None
    try:
        if path.stat().st_size > MAX_MANIFEST:
            raise ValueError
        value = json.loads(path.read_text(encoding="utf-8"))
        originals = value["originals"]
        if (value.get("version") != VERSION or value.get("phase") not in ("installing", "committed", "rolled_back")
                or not isinstance(originals, dict) or not set(originals) <= set(RESTORE_NAMES)
                or not all(type(old) is bool for old in originals.values())):
            raise ValueError
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError):
        raise RecoveryError("Restore recovery journal is invalid; staging preserved for manual recovery.") from None
    return value


def _clean_transaction(txn):
    for name in ("new", "old"):
        _clean_flat(txn / name, set(RESTORE_NAMES))
    _clean_flat(txn, {"journal.json", "journal.tmp"})


def _rollback(config, txn, journal):
    if journal is None:
        old = txn / "old"
        if _directory(old) and any(old.iterdir()):
            raise RecoveryError("Recovery originals exist without a journal; staging preserved for manual recovery.")
    if journal is not None and journal["phase"] == "installing":
        old = txn / "old"
        if not _directory(old):
            raise RecoveryError("Restore rollback directory is missing; do not remove the recovery staging.")
        # If there is no old copy, an original was not moved yet (or was
        # already returned by an interrupted rollback), so leave that file.
        for name, existed in journal["originals"].items():
            target = config / name
            saved = old / name
            _file(target)
            saved_info = _file(saved)
            if saved_info is not None:
                if not existed:
                    raise RecoveryError("Unexpected rollback entry; staging preserved.")
                os.replace(saved, target)
            elif not existed and _file(target) is not None:
                target.unlink()
            elif existed and _file(target) is None:
                raise RecoveryError(f"Original recovery file is missing: {name}.")
        _sync_dir(config)
        _sync_dir(old)
        journal["phase"] = "rolled_back"
        _write_json(txn / "journal.json", journal)
    _clean_transaction(txn)


def recover_interrupted(root):
    """Explicit retry after interruption; roll back or finalize a committed restore."""
    with maintenance(root, resume=True) as config:
        txn = config / TRANSACTION
        if not _directory(txn):
            return False
        journal = _journal(txn)
        _rollback(config, txn, journal)
        return True


def restore_backup(root, expected_manifest, expected_replace, expected_remove, expected_fingerprint):
    """Reverify exactly the previewed archive/plan with all bot locks held."""
    with maintenance(root) as config:
        if _restore_fingerprint(config) != expected_fingerprint:
            raise RecoveryError("Local state changed after preview. Nothing restored; preview again.")
        txn = config / TRANSACTION
        _directory(txn, create=True)
        _private(txn)
        new = txn / "new"
        old = txn / "old"
        _directory(new, create=True)
        _directory(old, create=True)
        _private(new)
        _private(old)
        try:
            manifest = _verify(config / BUNDLE, new)
            replace, remove = _restore_plan(config, manifest)
            if (manifest, replace, remove) != (expected_manifest, expected_replace, expected_remove):
                raise RecoveryError("Recovery bundle or restore file list changed after preview. Nothing restored.")
            if _restore_fingerprint(config) != expected_fingerprint:
                raise RecoveryError("Local state changed after preview. Nothing restored; preview again.")
            names = sorted(set(replace) | set(remove))
            journal = {"version": VERSION, "phase": "installing",
                       "originals": {name: _file(config / name) is not None for name in names}}
            _write_json(txn / "journal.json", journal)
            # Same-filesystem moves are reversible. Move originals first, then
            # install verified independent files without any old SQLite WAL.
            for name in names:
                if journal["originals"][name]:
                    os.replace(config / name, old / name)
            _sync_dir(old)
            _sync_dir(config)
            for name in replace:
                os.replace(new / name, config / name)
                _private(config / name)
                _sync(config / name)
            _sync_dir(config)
            journal["phase"] = "committed"
            _write_json(txn / "journal.json", journal)
        except BaseException:
            try:
                _rollback(config, txn, _journal(txn))
            except (RecoveryError, OSError) as exc:
                raise RecoveryError("Restore interrupted and rollback needs attention. Run install.py --restore-recover; "
                                    "do not start the bots or delete recovery staging.") from exc
            raise
        _clean_transaction(txn)
        return manifest
