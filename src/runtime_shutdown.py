"""Cooperative shutdown for visible bot processes on Windows and POSIX.

Each owned child receives a private stdin pipe. Closing its write end wakes
the child even if no console interrupt is delivered (or the launcher exits
unexpectedly). No PID-file lookups, process-group signals or detached workers.
"""
import asyncio
from contextlib import contextmanager
import logging
import os
import signal
import subprocess
import sys
import threading
import time


logger = logging.getLogger(__name__)
PIPE_ENV = "GRIMMBOT_SHUTDOWN_PIPE"
GRACE_SECONDS = 12
TERMINATE_SECONDS = 3
KILL_SECONDS = 3
# Goon should finish both its own Discord close and the squad's stop before
# the installer's bounded last-resort termination is considered.
LAUNCH_GRACE_SECONDS = 35


def child_environment(env=None):
    result = dict(os.environ if env is None else env)
    for key in ("OPENAI_MONITOR_ADMIN_KEY", "DISCORD_MONITOR_TOKEN"):
        result.pop(key, None)
    result[PIPE_ENV] = "1"
    return result


def close_parent_pipe(process):
    pipe = getattr(process, "stdin", None)
    if pipe is not None:
        try:
            pipe.close()
        except (OSError, ValueError):
            pass


@contextmanager
def signal_handlers(handler):
    """Ensure teardown cannot be interrupted halfway through by another Ctrl+C."""
    previous = {}
    if threading.current_thread() is threading.main_thread():
        for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
            sig = getattr(signal, name, None)
            if sig is None:
                continue
            try:
                previous[sig] = signal.signal(sig, handler)
            except (OSError, ValueError):
                pass
    try:
        yield
    finally:
        for sig, old in previous.items():
            signal.signal(sig, old)


def _live(processes):
    return [process for process in processes if process.poll() is None]


def _wait_stage(processes, timeout):
    """Share one deadline between children instead of serial timeouts."""
    deadline = time.monotonic() + timeout
    for process in _live(processes):
        try:
            process.wait(timeout=max(0, deadline - time.monotonic()))
        except (OSError, subprocess.TimeoutExpired):
            pass
    return _live(processes)


def stop_processes(processes, *, grace=GRACE_SECONDS,
                   terminate_timeout=TERMINATE_SECONDS, kill_timeout=KILL_SECONDS):
    """Request graceful exits together and escalate only surviving owned children."""
    processes = list(processes)
    with signal_handlers(lambda *_: None):
        for process in processes:
            close_parent_pipe(process)
        pending = _wait_stage(processes, grace)
        if pending:
            logger.warning("Graceful stop timed out for %d owned process(es); terminating.", len(pending))
            for process in pending:
                try:
                    process.terminate()
                except OSError:
                    pass
            pending = _wait_stage(pending, terminate_timeout)
        if pending:
            logger.warning("Termination timed out for %d owned process(es); killing.", len(pending))
            for process in pending:
                try:
                    process.kill()
                except OSError:
                    pass
            pending = _wait_stage(pending, kill_timeout)
        if pending:
            logger.error("%d owned process(es) could not be stopped. Check the visible terminal.", len(pending))
        return pending


def run_bot(bot, token, *, on_shutdown=None):
    """Keep discord.py's run/async-context cleanup, including early login failure.

    Instead of raising KeyboardInterrupt inside library cleanup, signal the
    running event loop and cancel its login/gateway task. This allows
    Bot.__aexit__ to unload cogs, close Discord/voice and settle async tasks.
    """
    requested = threading.Event()
    target = None
    notified = False
    original_start = bot.start

    def notify():
        nonlocal notified
        if not notified and on_shutdown is not None:
            notified = True
            on_shutdown()

    def request(*_):
        requested.set()
        current = target
        if current is not None:
            loop, event = current
            try:
                loop.call_soon_threadsafe(event.set)
            except RuntimeError:
                # The event loop already closed.
                pass

    def watch_pipe():
        try:
            # Read the file descriptor directly: a daemon blocked in a
            # BufferedReader can hold its Python I/O lock at interpreter exit.
            os.read(sys.stdin.fileno(), 1)
        except (OSError, ValueError, AttributeError):
            pass
        request()

    async def managed_start(*args, **kwargs):
        nonlocal target
        loop = asyncio.get_running_loop()
        stop_event = asyncio.Event()
        target = (loop, stop_event)
        tasks = ()
        try:
            if requested.is_set():
                notify()
                return
            starter = asyncio.create_task(original_start(*args, **kwargs))
            stopper = asyncio.create_task(stop_event.wait())
            tasks = (starter, stopper)
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            if stopper in done:
                notify()
            if starter in done:
                # A failed login/early exit remains a real, nonzero failure.
                await starter
            else:
                starter.cancel()
                await asyncio.gather(starter, return_exceptions=True)
        finally:
            # Stop supervisor new launches before discord.py unloads cogs,
            # even when the gateway/login ended naturally or failed.
            notify()
            target = None
            for task in tasks:
                if not task.done():
                    task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)

    bot.start = managed_start
    try:
        with signal_handlers(request):
            if os.getenv(PIPE_ENV) == "1":
                # Unlike to_thread(), this daemon reader cannot hold asyncio's
                # executor shutdown open if the bot exits before the launcher.
                threading.Thread(target=watch_pipe, daemon=True, name="launcher-shutdown").start()
            bot.run(token)
    finally:
        bot.start = original_start
