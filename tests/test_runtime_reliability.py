from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import logging
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock

import pytest

from cogs.health_cog import HealthCog
from src import command_routing, health, squad_events
from src.runtime_lock import ALREADY_RUNNING, RuntimeLock
from src.supervisor import Supervisor


ROOT = Path(__file__).resolve().parents[1]


def test_runtime_instance_lock_cross_process_and_crash_recovery(tmp_path):
    root = str(ROOT)
    script = """
import sys
from src.runtime_lock import RuntimeLock
with RuntimeLock(sys.argv[1], sys.argv[2]):
    print("locked", flush=True)
"""
    env = {**os.environ, "PYTHONPATH": root}
    args = [sys.executable, "-c", script, "grimm", str(tmp_path)]
    # An active lock is visible from another OS process, even with no PID
    # file cleanup. Other personas in the same install remain independent.
    with RuntimeLock("grimm", tmp_path):
        denied = subprocess.run(args, env=env, capture_output=True, timeout=10)
        assert denied.returncode == ALREADY_RUNNING
        assert b"not starting a duplicate" in denied.stderr
        accepted = subprocess.run([*args[:3], "bloom", str(tmp_path)], env=env,
                                  capture_output=True, timeout=10)
        assert accepted.returncode == 0
    assert subprocess.run(args, env=env, capture_output=True, timeout=10).returncode == 0
    # The OS releases a lock after an abrupt process exit without cleanup.
    abrupt = """
import os, sys
from src.runtime_lock import RuntimeLock
lock = RuntimeLock("grimm", sys.argv[1])
assert lock.acquire()
os._exit(19)
"""
    assert subprocess.run([sys.executable, "-c", abrupt, str(tmp_path)], env=env, timeout=10).returncode == 19
    assert subprocess.run(args, env=env, capture_output=True, timeout=10).returncode == 0


def test_supervisor_double_start_and_duplicate_child_exit(monkeypatch, tmp_path):
    processes = []

    def spawn(*_a, **_kw):
        process = MagicMock(pid=len(processes) + 100)
        process.poll.return_value = None
        processes.append(process)
        return process

    monkeypatch.setattr("src.supervisor.subprocess.Popen", spawn)
    supervisor = Supervisor(tmp_path)
    supervisor.start(now=0)
    supervisor.start(now=1)
    assert len(processes) == 3
    processes[0].poll.return_value = ALREADY_RUNNING
    supervisor.tick(now=2)
    supervisor.tick(now=10000)
    assert len(processes) == 3
    assert "outside this supervisor" in supervisor.report()
    assert supervisor.alive("bloom")
    supervisor.stop()
    supervisor.start(now=10001)
    supervisor.tick(now=10002)
    assert len(processes) == 3


def sample(**overrides):
    return replace(health.Snapshot(pid=11, sampled_at=1000, ready=True, latency_ms=67,
                                   cogs=5, error_count=2, memory_mib=90.5, cpu_seconds=1.5,
                                   uptime_seconds=120.0, launch_id="launch-1"), **overrides)


def test_health_snapshot_integrity_and_freshness(tmp_path):
    health.write_snapshot("grimm", sample(), directory=tmp_path)
    reading = health.read_snapshot("grimm", 11, launch_id="launch-1", directory=tmp_path, now=1001)
    assert reading == sample()
    assert "Discord ready" in reading.description and "67 ms" in reading.description
    assert "90.5 MiB" in reading.description and "Errors since monitoring: 2" in reading.description
    assert health.read_snapshot("grimm", 12, directory=tmp_path, now=1001) is None
    assert health.read_snapshot("grimm", 11, launch_id="launch-2", directory=tmp_path, now=1001) is None
    assert health.read_snapshot("grimm", 11, directory=tmp_path, now=1000 + health.STALE_SECONDS + 1) is None
    assert health.read_snapshot("grimm", 11, directory=tmp_path, now=900) is None
    health.write_snapshot("grimm", sample(ready=False), directory=tmp_path)
    reading = health.read_snapshot("grimm", 11, directory=tmp_path, now=1001)
    assert "reconnecting" in reading.description and "Ping: unavailable" in reading.description
    path = tmp_path / "runtime-health-grimm.local.json"
    path.write_text('{"pid":11, "secret":"should never be returned"}')
    assert health.read_snapshot("grimm", 11, directory=tmp_path, now=1001) is None


def test_windows_redirector_health_requires_exact_parent_and_launch(tmp_path, monkeypatch):
    monkeypatch.setattr(health, "_WINDOWS", True)
    health.write_snapshot("grimm", sample(pid=22, parent_pid=11), directory=tmp_path)

    def read(pid, launch, now=1001):
        return health.read_snapshot("grimm", pid, launch_id=launch, directory=tmp_path, now=now)
    assert read(11, "launch-1").pid == 22
    assert read(99, "launch-1") is None
    assert read(11, None) is None
    assert read(11, "") is None
    assert read(11, "old-launch") is None
    assert read(11, "launch-1", 1000 + health.STALE_SECONDS + 1) is None
    # A direct PID still requires the expected launch token, even on Windows.
    assert read(22, "old-launch") is None
    monkeypatch.setattr(health, "_WINDOWS", False)
    assert read(11, "launch-1") is None
    assert read(22, "launch-1").pid == 22


def test_real_venv_process_health_snapshot_matches_owned_launcher(tmp_path):
    # Real venv redirector on Windows; direct interpreter on POSIX.
    venv = tmp_path / "venv"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)],
                   check=True, timeout=30, capture_output=True)
    executable = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    launch = "test-owned-venv-launch"
    code = """
import sys
from types import SimpleNamespace
from src import health
bot = SimpleNamespace(is_ready=lambda: True, latency=.05, cogs={})
health.write_snapshot("grimm", health.observe(bot), directory=sys.argv[1])
"""
    env = {**os.environ, "PYTHONPATH": str(ROOT), "GRIMMBOT_LAUNCH_ID": launch}
    with subprocess.Popen([str(executable), "-B", "-c", code, str(tmp_path)],
                          env=env, cwd=ROOT, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as process:
        _, stderr = process.communicate(timeout=20)
        assert process.returncode == 0, stderr.decode(errors="replace")
        reading = health.read_snapshot("grimm", process.pid, launch_id=launch, directory=tmp_path)
        assert reading is not None and reading.ready


def test_error_counter_does_not_store_sensitive_text(monkeypatch):
    counter = health.ErrorCounter()
    counter.emit(logging.LogRecord("health-test", logging.ERROR, __file__, 1, "secret text", (), None))
    assert counter.count == 1 and "secret text" not in str(vars(counter))
    bot = NS(is_ready=lambda: False, latency=float("inf"), cogs={})
    monkeypatch.setattr(health, "_memory_mib", lambda: 5.0)
    observation = health.observe(bot, counter.count)
    assert observation.latency_ms is None
    assert observation.error_count == 1
    assert "not ready" in observation.description


@pytest.mark.asyncio
async def test_goon_allhealth_private_only(monkeypatch):
    bot = NS(is_squad_supervisor=True, supervisor=NS(report=lambda: "Grimm: stopped"))
    cog = HealthCog(bot)
    ctx = NS(send=AsyncMock(), guild=NS())
    monkeypatch.setattr("cogs.health_cog.admin_context", lambda _: False)
    await cog.health_cmd.callback(cog, ctx)
    ctx.send.assert_not_awaited()
    monkeypatch.setattr("cogs.health_cog.admin_context", lambda _: True)
    await cog.health_cmd.callback(cog, ctx)
    ctx.send.assert_awaited_once()
    assert "Grimm: stopped" in ctx.send.call_args.args[0]


def test_scene_order_is_delivery_gated_and_interrupted_claim_not_retried(tmp_path, monkeypatch):
    monkeypatch.setattr(squad_events, "DB_PATH", tmp_path / "scenes.sqlite3")
    assert squad_events.publish(123, 456, now=1000)
    assert squad_events.claim("bloom", now=1003) is None
    grimm = squad_events.claim("grimm", now=1003)
    assert grimm and squad_events.claim("grimm", now=1004) is None
    assert squad_events.claim("bloom", now=1005) is None
    assert squad_events.finish(grimm[3], grimm[0], grimm[4], True, now=1006)
    assert squad_events.claim("bloom", now=1007) is None
    bloom = squad_events.claim("bloom", now=1008)
    assert bloom
    assert squad_events.finish(bloom[3], bloom[0], bloom[4], False, now=1008.5)
    assert not squad_events.finish(bloom[3], bloom[0], bloom[4], True, now=1010)
    assert squad_events.claim("curse", now=1010) is None
    assert squad_events.claim("curse", now=1040) is None
    assert not squad_events.publish(123, 456, now=1045)
    assert squad_events.publish(123, 456, now=1062)
    assert not squad_events.finish(grimm[3], grimm[0], grimm[4], True, now=1063)
    assert squad_events.claim("grimm", now=1063)


def test_shared_passive_cooldown_is_atomic_and_preserves_guild_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(squad_events, "DB_PATH", tmp_path / "events.sqlite3")
    # Initialize schema before opening competing writer threads.
    with squad_events.db() as db:
        assert db.execute("SELECT COUNT(*) FROM passive_cooldown").fetchone()[0] == 0
    with ThreadPoolExecutor(max_workers=4) as workers:
        accepted = list(workers.map(lambda _: squad_events.claim_ambient(101, now=1000), range(8)))
    assert sum(accepted) == 1
    assert squad_events.claim_ambient(102, now=1001)
    assert not squad_events.claim_ambient(101, now=1119)
    assert squad_events.claim_ambient(101, now=1120)
    assert squad_events.publish(103, 456, now=1200)
    assert not squad_events.claim_ambient(103, now=1201)
    assert squad_events.claim_ambient(103, now=1230)


@pytest.mark.asyncio
async def test_safe_channel_chatter_respects_shared_cooldown(tmp_path, monkeypatch):
    monkeypatch.setattr(squad_events, "DB_PATH", tmp_path / "events.sqlite3")
    monkeypatch.setattr(command_routing, "random_chatter_owner", lambda _id: "curse")
    channel = NS(name="non-gooning", send=AsyncMock())
    msg = NS(id=4, guild=NS(id=999), channel=channel)
    assert await command_routing.handle_work_safe_chatter(msg, "curse")
    assert await command_routing.handle_work_safe_chatter(msg, "curse")
    channel.send.assert_awaited_once()
