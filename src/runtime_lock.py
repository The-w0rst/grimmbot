"""Exclusive OS-backed locks for bot entrypoints in one installation.

The lock is held by the process itself and released by the OS on exit, so a
crash cannot strand an installation behind a stale PID file.
"""
from pathlib import Path
import errno
import os
import sys


ALREADY_RUNNING = 75
RESTORE_PENDING = 76
PERSONAS = ("goon", "grimm", "bloom", "curse")
CONFIG = Path(__file__).resolve().parents[1] / "config"


class RuntimeLock:
    def __init__(self, persona, directory=None, *, maintenance=False):
        if persona not in PERSONAS:
            raise ValueError("Unknown bot persona")
        self.path = Path(directory or CONFIG) / f"runtime-{persona}.lock"
        self._file = None
        self.maintenance = maintenance

    def _check_restore(self):
        if not self.maintenance and os.path.lexists(self.path.parent / ".recovery-txn"):
            print("A local restore was interrupted. Run install.py --restore-recover before starting bots.", file=sys.stderr)
            raise SystemExit(RESTORE_PENDING)

    def acquire(self):
        if self._file is not None:
            return True
        self._check_restore()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Keep this file in place after releasing the lock. Unlinking an
        # advisory lock can let two processes lock different inodes.
        fd = self.path.open("a+b")
        try:
            if os.name == "nt":
                import msvcrt
                # Lock the first byte, creating a byte on a fresh install.
                if fd.tell() == 0:
                    fd.write(b"\0")
                    fd.flush()
                fd.seek(0)
                try:
                    msvcrt.locking(fd.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError as exc:
                    if exc.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                        fd.close()
                        return False
                    raise
            else:
                import fcntl
                try:
                    fcntl.flock(fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    fd.close()
                    return False
            self._check_restore()
            if not self.maintenance:
                # One bounded activation marker, replaced on each real launch.
                # Maintenance locks leave it unchanged; byte zero remains the
                # Windows lock byte. Restore previews can detect a bot that
                # started and stopped while awaiting the operator's decision.
                fd.truncate(1)
                fd.write(os.urandom(16))
                fd.flush()
        except BaseException:
            fd.close()
            raise
        self._file = fd
        return True

    def close(self):
        # Close also releases the lock automatically on both platforms.
        if self._file is not None:
            self._file.close()
            self._file = None

    def __enter__(self):
        if not self.acquire():
            # Exit without connecting, loading cogs, or starting children.
            print(f"{self.path.stem}: another instance already holds the local runtime lock; not starting a duplicate.",
                  file=sys.stderr)
            raise SystemExit(ALREADY_RUNNING)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
