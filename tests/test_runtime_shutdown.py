"""Use real owned subprocess pipes and Discord close, without a network login."""
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import time
from types import SimpleNamespace as NS
from unittest.mock import MagicMock

import pytest

import install
from src import runtime_shutdown as shutdown
from src.runtime_lock import RuntimeLock, RESTORE_PENDING
from src.supervisor import Supervisor


ROOT = Path(__file__).resolve().parents[1]
# Probe real discord.py's run/async context and close; its start is entirely
# local. No token, socket, network connection, voice recording or user data.
PROBE = """
import asyncio
from contextlib import closing
from pathlib import Path
import signal
import sqlite3
import sys
import discord
from discord.ext import commands
from src.runtime_lock import RuntimeLock
from src.runtime_shutdown import run_bot

root = Path.cwd()
persona = Path(sys.argv[0]).stem.removesuffix("_bot")
mode = sys.argv[1] if len(sys.argv) > 1 else ""
class Probe(commands.Bot):
    async def start(self, token, *, reconnect=True):
        if mode == "early":
            raise RuntimeError("synthetic login error")
        with closing(sqlite3.connect(root / (persona + ".sqlite3"))) as db:
            db.execute("CREATE TABLE records(value TEXT)")
            db.execute("INSERT INTO records VALUES('started')")
            db.commit()
            self.worker = asyncio.create_task(self.background())
            (root / (persona + ".ready")).write_text("running")
            if mode == "signal":
                signal.raise_signal(signal.SIGINT)
            try:
                await asyncio.Event().wait()
            finally:
                db.execute("INSERT INTO records VALUES('cancelled')")
                db.commit()
    async def background(self):
        try:
            await asyncio.Event().wait()
        finally:
            (root / (persona + ".task")).write_text("cancelled")
    async def close(self):
        worker = getattr(self, "worker", None)
        if worker is not None:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
        await super().close()
        (root / (persona + ".closed")).write_text("Discord closed")

with RuntimeLock(persona, root / "config"):
    run_bot(Probe(command_prefix="!", intents=discord.Intents.none()), "fake-not-a-token")
"""


def ready(path, processes, timeout=30):
    deadline = time.monotonic() + timeout
    while not path.exists():
        assert all(p.poll() is None for p in processes)
        if time.monotonic() >= deadline:
            pytest.fail(f"Local probe did not start: {path.name}")
        time.sleep(0.05)


def assert_clean(tmp_path, persona):
    assert (tmp_path / f"{persona}.closed").read_text() == "Discord closed"
    assert (tmp_path / f"{persona}.task").read_text() == "cancelled"
    with sqlite3.connect(tmp_path / f"{persona}.sqlite3") as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("SELECT value FROM records").fetchall() == [("started",), ("cancelled",)]
    with RuntimeLock(persona, tmp_path / "config"):
        pass


def test_real_supervisor_cooperative_shutdown_of_only_owned_processes(monkeypatch, tmp_path):
    monkeypatch.setenv("PYTHONPATH", str(ROOT))
    for persona in ("grimm", "bloom", "curse"):
        (tmp_path / f"{persona}_bot.py").write_text(PROBE)
    supervisor = Supervisor(tmp_path)
    unrelated = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                 stdin=subprocess.DEVNULL)
    try:
        supervisor.start()
        processes = [child.process for child in supervisor.children.values()]
        assert len(processes) == 3 and all(p.stdin is not None for p in processes)
        for persona in supervisor.children:
            ready(tmp_path / f"{persona}.ready", processes)
        supervisor.stop()
        assert all(p.poll() == 0 for p in processes)
        assert unrelated.poll() is None
        assert all(not child.process and child.stopped for child in supervisor.children.values())
        assert "Discord ready" not in supervisor.report()
        for persona in supervisor.children:
            assert_clean(tmp_path, persona)
        supervisor.tick()
        assert all(not child.process for child in supervisor.children.values())
    finally:
        supervisor.stop()
        unrelated.terminate()
        unrelated.wait(timeout=10)


def test_console_interrupt_and_early_login_failure_release_lock(tmp_path):
    script = tmp_path / "grimm_bot.py"
    script.write_text(PROBE)
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    env.pop(shutdown.PIPE_ENV, None)
    original = signal.getsignal(signal.SIGINT)
    result = subprocess.run([sys.executable, str(script), "signal"], cwd=tmp_path, env=env,
                            capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert_clean(tmp_path, "grimm")
    (tmp_path / "grimm.closed").unlink()
    early = subprocess.run([sys.executable, str(script), "early"], cwd=tmp_path, env=env,
                           capture_output=True, timeout=30)
    assert early.returncode != 0 and b"synthetic login error" in early.stderr
    assert (tmp_path / "grimm.closed").exists()
    with RuntimeLock("grimm", tmp_path / "config"):
        pass
    assert signal.getsignal(signal.SIGINT) == original


def test_closed_launcher_pipe_requests_stop_even_before_login(tmp_path):
    script = tmp_path / "curse_bot.py"
    script.write_text(PROBE)
    env = shutdown.child_environment(dict(os.environ, PYTHONPATH=str(ROOT)))
    process = subprocess.Popen([sys.executable, str(script)], cwd=tmp_path, env=env, stdin=subprocess.PIPE)
    try:
        # Parent can request stop even before the child has entered its loop.
        process.stdin.close()
        assert process.wait(timeout=30) == 0
        assert (tmp_path / "curse.closed").exists()
        with RuntimeLock("curse", tmp_path / "config"):
            pass
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)


def test_shared_grace_period_escalates_only_remaining_processes():
    actions = []

    class Child:
        def __init__(self, name, exits_at):
            self.name = name
            self.exits_at = exits_at
            self.code = None
            self.stdin = NS(close=lambda: actions.append((name, "pipe")))
            self.phase = "grace"

        def poll(self):
            return self.code

        def wait(self, timeout):
            actions.append((self.name, self.phase))
            if self.exits_at == self.phase:
                self.code = 0
                return self.code
            raise subprocess.TimeoutExpired(self.name, timeout)

        def terminate(self):
            actions.append((self.name, "terminate"))
            self.phase = "termination"

        def kill(self):
            actions.append((self.name, "kill"))
            self.phase = "kill wait"

    a, b, c = Child("a", "grace"), Child("b", "termination"), Child("c", "kill wait")
    assert shutdown.stop_processes([a, b, c], grace=0, terminate_timeout=0, kill_timeout=0) == []
    assert actions[:3] == [("a", "pipe"), ("b", "pipe"), ("c", "pipe")]
    assert ("a", "terminate") not in actions and ("b", "kill") not in actions
    assert ("c", "terminate") in actions and ("c", "kill") in actions


def test_installer_ctrl_c_requests_cooperative_stop(monkeypatch):
    process = MagicMock()
    process.wait.side_effect = KeyboardInterrupt
    popen = MagicMock(return_value=process)
    stop = MagicMock(return_value=[])
    monkeypatch.setattr(install.subprocess, "Popen", popen)
    monkeypatch.setattr(shutdown, "stop_processes", stop)
    monkeypatch.setattr("builtins.input", lambda _: "4")
    install.choose_bot()
    assert popen.call_args.args[0][-1] == "goon_bot.py"
    assert popen.call_args.kwargs["stdin"] == subprocess.PIPE
    assert popen.call_args.kwargs["env"][shutdown.PIPE_ENV] == "1"
    stop.assert_called_once_with([process], grace=shutdown.LAUNCH_GRACE_SECONDS)
    process.terminate.assert_not_called()

    # The outer installer must not use subprocess.call, which would kill its
    # interactive venv child before the child finishes the shutdown.
    stop.reset_mock()
    args = NS(configure_only=False, repair=False, no_color=False)
    assert install.continue_setup(sys.executable, args) == 130
    assert "stdin" not in popen.call_args.kwargs
    stop.assert_called_once_with([process], grace=shutdown.LAUNCH_GRACE_SECONDS + 10)


def test_pending_restore_exit_is_not_retried(monkeypatch, tmp_path):
    processes = []

    def spawn(*args, **kwargs):
        process = MagicMock()
        process.poll.return_value = RESTORE_PENDING
        processes.append(process)
        return process

    monkeypatch.setattr("src.supervisor.subprocess.Popen", spawn)
    squad = Supervisor(tmp_path)
    squad.start(now=0)
    squad.tick(now=1)
    squad.tick(now=1000)
    assert len(processes) == 3
    assert all(child.stopped and child.retry_at is None for child in squad.children.values())
    assert "pending recovery transaction" in squad.report()
