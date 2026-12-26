"""Bounded restart policy for the three isolated persona processes."""
from dataclasses import dataclass
import asyncio
import logging
import os
from pathlib import Path
import subprocess
import sys
import time

logger = logging.getLogger(__name__)


@dataclass
class Child:
    persona: str
    process: object = None
    attempts: int = 0
    started: float = 0
    retry_at: float | None = None
    stopped: bool = False


class Supervisor:
    def __init__(self, root=None, executable=None, max_restarts=3, cooldown=5):
        self.root = Path(root or Path(__file__).resolve().parents[1])
        self.executable = executable or sys.executable
        self.children = {name: Child(name) for name in ("grimm", "bloom", "curse")}
        self.max_restarts = max_restarts
        self.cooldown = cooldown

    def spawn(self, child, now):
        env = {k: v for k, v in os.environ.items() if k not in {
            "OPENAI_MONITOR_ADMIN_KEY", "DISCORD_MONITOR_TOKEN",
        }}
        script = self.root / f"{child.persona}_bot.py"
        try:
            child.process = subprocess.Popen([self.executable, str(script)], cwd=self.root, env=env)
            child.started = now
            child.retry_at = None
            logger.info("Launched %s (PID %s)", child.persona, child.process.pid)
        except OSError as exc:
            logger.warning("Could not start %s: %s", child.persona, type(exc).__name__)
            child.process = None
            self.schedule(child, now)

    def schedule(self, child, now):
        if child.attempts >= self.max_restarts:
            child.stopped = True
            child.retry_at = None
            logger.error("%s reached its crash-retry cap. Check its log before restarting.", child.persona)
            return
        child.retry_at = now + self.cooldown * (2 ** child.attempts)
        child.attempts += 1

    def start(self, now=None):
        now = time.monotonic() if now is None else now
        for child in self.children.values():
            self.spawn(child, now)

    def tick(self, now=None):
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
                child.process = None
                if code == 0:
                    child.stopped = True
                    continue
                logger.warning("%s exited unexpectedly (%s)", child.persona, code)
                self.schedule(child, now)
            elif child.retry_at is not None and now >= child.retry_at:
                self.spawn(child, now)

    async def watch(self):
        while True:
            await asyncio.sleep(5)
            self.tick()

    def alive(self, persona):
        child = self.children.get(persona)
        return bool(child and child.process is not None and child.process.poll() is None)

    def report(self):
        lines = []
        for persona, child in self.children.items():
            if self.alive(persona):
                state = "running"
            elif child.stopped:
                state = "stopped — check logs"
            else:
                state = f"waiting to restart ({child.attempts}/{self.max_restarts})"
            lines.append(f"{persona.title()}: {state}")
        return "\n".join(lines)

    def stop(self):
        for child in self.children.values():
            process = child.process
            child.stopped = True
            if process is None:
                continue
            try:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            except OSError:
                logger.warning("Failed to stop %s cleanly", child.persona)
