"""Bounded restart policy for the three isolated persona processes."""
from dataclasses import dataclass
import asyncio
import logging
from pathlib import Path
import subprocess
import sys
import time
import uuid

from src import health
from src.runtime_lock import ALREADY_RUNNING, RESTORE_PENDING
from src.runtime_shutdown import child_environment, close_parent_pipe, signal_handlers, stop_processes

logger = logging.getLogger(__name__)


@dataclass
class Child:
    persona: str
    process: object = None
    attempts: int = 0
    started: float = 0
    retry_at: float | None = None
    stopped: bool = False
    reason: str = ""
    launch_id: str = ""
    last_exit: int | None = None


class Supervisor:
    def __init__(self, root=None, executable=None, max_restarts=3, cooldown=5):
        self.root = Path(root or Path(__file__).resolve().parents[1])
        self.executable = executable or sys.executable
        self.children = {name: Child(name) for name in ("grimm", "bloom", "curse")}
        self.max_restarts = max_restarts
        self.cooldown = cooldown
        self._started = False
        self._closed = False

    def spawn(self, child, now):
        if self._closed or child.stopped or child.process is not None:
            return
        env = child_environment()
        script = self.root / f"{child.persona}_bot.py"
        child.launch_id = uuid.uuid4().hex
        env["GRIMMBOT_LAUNCH_ID"] = child.launch_id
        try:
            child.process = subprocess.Popen([self.executable, str(script)], cwd=self.root, env=env,
                                             stdin=subprocess.PIPE)
            child.started = now
            child.retry_at = None
            child.reason = ""
            logger.info("Launched %s (PID %s)", child.persona, child.process.pid)
        except OSError as exc:
            logger.warning("Could not start %s: %s", child.persona, type(exc).__name__)
            child.process = None
            self.schedule(child, now)

    def schedule(self, child, now):
        if child.attempts >= self.max_restarts:
            child.stopped = True
            child.retry_at = None
            child.reason = "crash-retry cap reached"
            logger.error("%s reached its crash-retry cap. Check its log before restarting.", child.persona)
            return
        child.retry_at = now + self.cooldown * (2 ** child.attempts)
        child.attempts += 1

    def start(self, now=None):
        if self._started or self._closed:
            return
        self._started = True
        now = time.monotonic() if now is None else now
        for child in self.children.values():
            self.spawn(child, now)

    def tick(self, now=None):
        if self._closed:
            return
        now = time.monotonic() if now is None else now
        for child in self.children.values():
            if child.stopped:
                continue
            if child.process is not None:
                code = child.process.poll()
                if code is None:
                    if now - child.started > 300:
                        child.attempts = 0
                    continue
                close_parent_pipe(child.process)
                child.process = None
                child.last_exit = code
                if code in (0, ALREADY_RUNNING, RESTORE_PENDING):
                    child.stopped = True
                    child.reason = {
                        ALREADY_RUNNING: "already running outside this supervisor",
                        RESTORE_PENDING: "pending recovery transaction; finish local recovery first",
                        0: "exited normally",
                    }[code]
                    continue
                logger.warning("%s exited unexpectedly (%s)", child.persona, code)
                self.schedule(child, now)
            elif child.retry_at is not None and now >= child.retry_at:
                self.spawn(child, now)

    async def watch(self):
        while not self._closed:
            await asyncio.sleep(5)
            self.tick()

    def alive(self, persona):
        child = self.children.get(persona)
        return bool(child and child.process is not None and child.process.poll() is None)

    def report(self):
        lines = []
        for persona, child in self.children.items():
            if self._closed and self.alive(persona):
                state = f"stopping | {child.reason or 'waiting for owned process'}"
            elif self.alive(persona):
                sample = health.read_snapshot(persona, child.process.pid, launch_id=child.launch_id,
                                              directory=self.root / "config")
                details = sample.description if sample is not None else "gateway/resource sample missing or stale"
                state = f"running | {details} | Restarts: {child.attempts}/{self.max_restarts}"
            elif child.stopped:
                state = f"stopped — {child.reason or 'check logs'}"
            elif child.retry_at is not None:
                state = f"waiting to restart ({child.attempts}/{self.max_restarts})"
            else:
                state = "not started"
            if child.last_exit is not None:
                state += f" | Last exit: {child.last_exit}"
            lines.append(f"{persona.title()}: {state}")
        return "\n".join(lines)

    def request_stop(self):
        """Cancel restart scheduling and let all owned processes close together."""
        self._closed = True
        for child in self.children.values():
            child.retry_at = None
            child.stopped = True
            child.reason = "supervisor stopped"
            if child.process is not None:
                close_parent_pipe(child.process)

    def stop(self):
        with signal_handlers(lambda *_: None):
            self.request_stop()
            processes = [child.process for child in self.children.values() if child.process is not None]
            survivors = stop_processes(processes)
            for child in self.children.values():
                if child.process is None:
                    continue
                if child.process in survivors:
                    child.reason = "could not stop owned process"
                else:
                    child.last_exit = child.process.poll()
                    child.process = None
