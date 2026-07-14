"""Background/daemon support for the watcher (POSIX).

This is the "keep running after I close the terminal" mechanism: ``run --daemon``
double-forks, detaches from the controlling terminal, redirects output to a log file,
and records a PID file so ``stop`` and ``status`` can find it later.

For "survive a reboot and auto-restart on crash", use the OS service integration in
``service/`` instead (launchd on macOS, systemd on Linux) — those run the watcher in the
*foreground* and supervise it, so don't combine them with ``--daemon``.

Windows has no ``fork``; ``daemonize`` raises there and the CLI points users at Task
Scheduler (see ``service/README.md``).
"""

from __future__ import annotations

import errno
import os
import signal
import sys
import time


def paths_for(store_path: str):
    """Return ``(pidfile, logfile)`` living alongside the alarm store."""
    directory = os.path.dirname(store_path) or "."
    return (
        os.path.join(directory, "alarmclock.pid"),
        os.path.join(directory, "alarmclock.log"),
    )


def read_pid(pidfile: str):
    try:
        with open(pidfile, "r", encoding="utf-8") as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


def is_running(pid) -> bool:
    """True if a process with ``pid`` currently exists."""
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except OSError as e:
        # EPERM => it exists but we can't signal it; ESRCH => no such process.
        return e.errno == errno.EPERM
    return True


def supported() -> bool:
    return hasattr(os, "fork")


def daemonize(logfile: str, pidfile: str) -> None:
    """Detach into the background (double-fork). Returns only in the daemon.

    Raises RuntimeError if unsupported or if a watcher is already running.
    """
    if not supported():
        raise RuntimeError(
            "background mode is not supported on this platform; "
            "use Task Scheduler (see service/README.md)"
        )
    existing = read_pid(pidfile)
    if is_running(existing):
        raise RuntimeError(f"a watcher is already running (pid {existing})")

    for f in (pidfile, logfile):
        d = os.path.dirname(f)
        if d:
            os.makedirs(d, exist_ok=True)

    # First fork + new session detaches from the controlling terminal; the second
    # fork guarantees we can never re-acquire one.
    if os.fork() > 0:
        os._exit(0)
    os.setsid()
    if os.fork() > 0:
        os._exit(0)

    sys.stdout.flush()
    sys.stderr.flush()
    devnull = os.open(os.devnull, os.O_RDONLY)
    os.dup2(devnull, 0)
    log_fd = os.open(logfile, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    os.dup2(log_fd, 1)
    os.dup2(log_fd, 2)

    # Flush the log line-by-line so `alarm status`/tailing shows events promptly.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(line_buffering=True)
        except Exception:
            pass

    with open(pidfile, "w", encoding="utf-8") as f:
        f.write(str(os.getpid()))


def stop(pidfile: str, timeout: float = 5.0):
    """Terminate a running watcher. Returns its pid, or None if not running."""
    pid = read_pid(pidfile)
    if not is_running(pid):
        _remove(pidfile)  # clean up a stale pidfile
        return None
    os.kill(pid, signal.SIGTERM)
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not is_running(pid):
            break
        time.sleep(0.1)
    else:
        os.kill(pid, signal.SIGKILL)  # last resort
    _remove(pidfile)
    return pid


def _remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass
