"""Local, aggregate health snapshots for the private Goon management channel.

No tokens, message text, user/guild identities, log bodies, command arguments,
or API calls. A missing or stale sample is explicitly unknown, never healthy.
"""
import asyncio
from dataclasses import asdict, dataclass
from datetime import timedelta
import json
import logging
import math
import os
from pathlib import Path
import tempfile
import time

CONFIG = Path(__file__).resolve().parents[1] / "config"
PERSONAS = ("goon", "grimm", "bloom", "curse")
SAMPLE_SECONDS = 120
STALE_SECONDS = SAMPLE_SECONDS * 3
_WINDOWS = os.name == "nt"
logger = logging.getLogger(__name__)


def _memory_mib():
    """Current process resident memory, when the OS exposes it."""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                    (name, ctypes.c_size_t) for name in (
                        "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                        "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                        "PagefileUsage", "PeakPagefileUsage",
                    )
                ]
            process = ctypes.windll.kernel32.GetCurrentProcess
            process.restype = wintypes.HANDLE
            counters = Counters()
            counters.cb = ctypes.sizeof(counters)
            read = ctypes.windll.psapi.GetProcessMemoryInfo
            read.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
            read.restype = wintypes.BOOL
            if read(process(), ctypes.byref(counters), counters.cb):
                return round(counters.WorkingSetSize / (1024 ** 2), 1)
        elif Path("/proc/self/statm").exists():
            pages = int(Path("/proc/self/statm").read_text().split()[1])
            return round(pages * os.sysconf("SC_PAGE_SIZE") / (1024 ** 2), 1)
    except (OSError, ValueError, IndexError, AttributeError):
        pass
    return None


def _latency_ms(bot):
    try:
        latency = float(bot.latency)
        return round(latency * 1000) if math.isfinite(latency) and 0 <= latency <= 3600 else None
    except (TypeError, ValueError, AttributeError):
        return None


def persona_summary(bot, started, ai_enabled, keys, *, now=None):
    """Public local health display; never probe the AI provider or expose keys."""
    elapsed = (time.monotonic() if now is None else now) - started
    uptime = timedelta(seconds=max(0, int(elapsed)))
    ready = bool(getattr(bot, "is_ready", lambda: False)())
    latency = _latency_ms(bot) if ready else None
    ping = f"{latency} ms" if latency is not None else "unavailable"
    api_status = ("disabled" if not ai_enabled else
                  "configured (not verified)" if any(keys) else "not configured")
    return (f"Uptime: {uptime}\nPing: {ping}\n"
            f"Cogs: {len(getattr(bot, 'cogs', {}))} loaded\nOpenAI: {api_status}")


@dataclass(frozen=True)
class Snapshot:
    pid: int
    sampled_at: float
    ready: bool
    latency_ms: int | None
    cogs: int
    error_count: int
    memory_mib: float | None
    cpu_seconds: float
    uptime_seconds: float
    launch_id: str = ""
    parent_pid: int = 0

    @property
    def description(self):
        connection = "Discord ready" if self.ready else "not ready / reconnecting"
        ping = f"{self.latency_ms} ms" if self.ready and self.latency_ms is not None else "unavailable"
        memory = f"{self.memory_mib:.1f} MiB" if self.memory_mib is not None else "unavailable"
        return (f"{connection} | Ping: {ping} | Cogs: {self.cogs} | "
                f"Errors since monitoring: {self.error_count} | RAM: {memory} | "
                f"CPU time: {self.cpu_seconds:.1f}s | Uptime: {self.uptime_seconds:.0f}s")


class ErrorCounter(logging.Handler):
    """Count error-level records only; never format or retain records."""
    def __init__(self):
        super().__init__(level=logging.ERROR)
        self.count = 0

    def emit(self, record):
        self.count += 1


def observe(bot, errors=0, now=None, *, ready=None, uptime=0):
    return Snapshot(
        os.getpid(), time.time() if now is None else now,
        bool(getattr(bot, "is_ready", lambda: False)()) if ready is None else ready,
        _latency_ms(bot), len(getattr(bot, "cogs", {})), errors,
        _memory_mib(), round(time.process_time(), 2), round(uptime, 2),
        os.getenv("GRIMMBOT_LAUNCH_ID", ""), os.getppid(),
    )


def _path(persona, directory=None):
    if persona not in PERSONAS:
        raise ValueError("Unknown bot persona")
    return Path(directory or CONFIG) / f"runtime-health-{persona}.local.json"


def write_snapshot(persona, sample, directory=None):
    path = _path(persona, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Replace a complete same-directory document so readers cannot see partial
    # state. mkstemp supplies restrictive permissions on POSIX.
    handle, temporary = tempfile.mkstemp(prefix=f"runtime-health-{persona}-", suffix=".local.tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(asdict(sample), stream, allow_nan=False)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_snapshot(persona, pid, *, launch_id=None, directory=None, now=None):
    try:
        path = _path(persona, directory)
        if path.stat().st_size > 4096:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        # Strict field validation, never render free-form data from local files.
        if set(data) != set(Snapshot.__dataclass_fields__):
            return None
        result = Snapshot(**data)
        # Windows virtual environments may launch the real Python interpreter
        # as a direct child of the Popen redirector. Accept only that exact
        # parent and a matching nonempty per-launch nonce; never accept arbitrary
        # PIDs, skip the nonce check, or relax freshness checks.
        owned_pid = result.pid == pid or (
            _WINDOWS and bool(launch_id) and result.launch_id == launch_id
            and result.parent_pid == pid
        )
        if (type(result.pid) is not int or result.pid <= 0 or not owned_pid
                or type(result.parent_pid) is not int or result.parent_pid < 0
                or (launch_id is not None and result.launch_id != launch_id)
                or type(result.ready) is not bool
                or not isinstance(result.launch_id, str)
                or not all(type(number) is int and 0 <= number < 10 ** 12
                           for number in (result.cogs, result.error_count))
                or not all(type(number) in (int, float) and math.isfinite(number) and number >= 0
                           for number in (result.sampled_at, result.cpu_seconds, result.uptime_seconds))
                or (result.latency_ms is not None and
                    (type(result.latency_ms) is not int or not 0 <= result.latency_ms <= 3600000))
                or (result.memory_mib is not None and
                    (type(result.memory_mib) not in (int, float)
                     or not math.isfinite(result.memory_mib) or result.memory_mib < 0))):
            return None
        age = (time.time() if now is None else now) - result.sampled_at
        if age < -5 or age > STALE_SECONDS:
            return None
        return result
    except (OSError, ValueError, TypeError, OverflowError):
        return None


class Monitor:
    def __init__(self, bot, persona):
        self.bot = bot
        self.persona = persona
        self.counter = ErrorCounter()
        logging.getLogger().addHandler(self.counter)
        self.task = None
        self.changed = asyncio.Event()
        self.connected = None
        self.started = time.monotonic()

    def mark_connection(self, connected):
        if self.connected != connected:
            self.connected = connected
            self.changed.set()

    async def ready(self):
        self.mark_connection(True)

    async def disconnected(self):
        self.mark_connection(False)

    def snapshot(self):
        return observe(self.bot, self.counter.count, ready=self.connected,
                       uptime=time.monotonic() - self.started)

    async def run(self):
        try:
            while not self.bot.is_closed():
                try:
                    # Writing every two minutes keeps the snapshot current
                    # without polling Discord or writing for every message.
                    await asyncio.to_thread(write_snapshot, self.persona, self.snapshot())
                except (OSError, ValueError):
                    logger.warning("Local health snapshot unavailable.")
                try:
                    await asyncio.wait_for(self.changed.wait(), timeout=SAMPLE_SECONDS)
                    # Debounce rapid gateway flaps; all writes stay serialized.
                    await asyncio.sleep(2)
                except asyncio.TimeoutError:
                    pass
                self.changed.clear()
        finally:
            logging.getLogger().removeHandler(self.counter)
            self.bot.remove_listener(self.ready, "on_ready")
            self.bot.remove_listener(self.ready, "on_resumed")
            self.bot.remove_listener(self.disconnected, "on_disconnect")


def start_monitor(bot, persona):
    """Call from setup_hook after the real entrypoint has obtained its lock."""
    existing = getattr(bot, "runtime_monitor", None)
    if existing is not None:
        return existing
    monitor = Monitor(bot, persona)
    bot.runtime_monitor = monitor
    bot.add_listener(monitor.ready, "on_ready")
    bot.add_listener(monitor.ready, "on_resumed")
    bot.add_listener(monitor.disconnected, "on_disconnect")
    monitor.task = bot.loop.create_task(monitor.run())
    return monitor


def get_menu(bot=None, guild=None):
    if bot is None:
        return "Bot status unavailable."
    supervisor = getattr(bot, "supervisor", None)
    if supervisor is not None:
        monitor = getattr(bot, "runtime_monitor", None)
        own = monitor.snapshot() if monitor is not None else None
        header = "**Squad health** (process and recent gateway observations)"
        if own is not None:
            header += f"\nGoon: {own.description}"
        return header + "\n" + supervisor.report()
    if not getattr(bot, "is_ready", lambda: False)():
        return "Bot is not ready. Use Goon's `~health` in Bot Logs for squad process status."
    name = getattr(getattr(bot, "user", None), "display_name", "This bot")
    latency = _latency_ms(bot)
    ping = f"{latency} ms" if latency is not None else "unavailable"
    return f"**{name}: connected** | Ping: {ping}. Use `~health` in Bot Logs for the full squad."
