"""Command-line interface: argparse subcommands, the watcher loop, and the timer."""

from __future__ import annotations

import argparse
import os
import re
import signal
import sys
import time
from datetime import datetime, timedelta

from . import __version__, daemon, ring, tones
from .models import Alarm, parse_repeat, parse_time
from .scheduler import next_occurrence, should_fire
from .storage import Store, StoreError, config_dir, resolve_path


# --------------------------------------------------------------------------- #
# Formatting helpers
# --------------------------------------------------------------------------- #
def _fmt_when(dt: datetime) -> str:
    now = datetime.now()
    delta_days = (dt.date() - now.date()).days
    t = dt.strftime("%H:%M")
    if delta_days == 0:
        return f"today {t}"
    if delta_days == 1:
        return f"tomorrow {t}"
    return dt.strftime("%a %d %b ") + t


def _humanize_until(dt: datetime, now: datetime) -> str:
    secs = int((dt - now).total_seconds())
    if secs < 0:
        return "past"
    if secs < 60:
        return f"in {secs}s"
    mins = secs // 60
    if mins < 60:
        return f"in {mins}m"
    hrs, m = divmod(mins, 60)
    if hrs < 24:
        return f"in {hrs}h {m}m" if m else f"in {hrs}h"
    days, h = divmod(hrs, 24)
    return f"in {days}d {h}h" if h else f"in {days}d"


def _fmt_secs(seconds: float) -> str:
    s = int(round(seconds))
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    if h:
        return f"{h:d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def _print_table(headers, rows) -> None:
    widths = [len(h) for h in headers]
    for r in rows:
        for i, c in enumerate(r):
            widths[i] = max(widths[i], len(str(c)))

    def fmt_row(r):
        return "  ".join(str(c).ljust(widths[i]) for i, c in enumerate(r))

    print(fmt_row(headers))
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print(fmt_row(r))


# --------------------------------------------------------------------------- #
# Duration parsing (for `timer`)
# --------------------------------------------------------------------------- #
_UNIT = {"h": 3600, "m": 60, "s": 1}


def parse_duration(text: str) -> int:
    """Parse a human duration into seconds.

    ``10m``, ``90s``, ``1h30m``, ``45`` (bare number == minutes). Raises ValueError.
    """
    if text is None:
        raise ValueError("no duration given")
    s = text.strip().lower()
    if re.fullmatch(r"\d+", s):
        return int(s) * 60  # bare number is interpreted as minutes
    total = 0
    matched = False
    for num, unit in re.findall(r"(\d+)\s*([hms])", s):
        matched = True
        total += int(num) * _UNIT[unit]
    leftover = re.sub(r"\d+\s*[hms]", "", s).strip()
    if not matched or leftover:
        raise ValueError(f"could not understand duration {text!r} (try 10m, 90s, 1h30m)")
    if total <= 0:
        raise ValueError("duration must be greater than zero")
    return total


# --------------------------------------------------------------------------- #
# Command handlers
# --------------------------------------------------------------------------- #
def _check_sound(path):
    if path and not os.path.exists(path):
        print(f"warning: sound file not found: {path} "
              f"(the terminal bell will be used instead)", file=sys.stderr)
    return path


def cmd_add(args) -> int:
    hour, minute = parse_time(args.time)
    days = parse_repeat(args.repeat)

    date = None
    if args.date:
        if days:
            raise ValueError("use either --repeat or --date, not both")
        try:
            d = datetime.strptime(args.date, "%Y-%m-%d")
        except ValueError:
            raise ValueError(f"bad date {args.date!r}, expected YYYY-MM-DD")
        if d.replace(hour=hour, minute=minute) < datetime.now():
            raise ValueError("that date and time is already in the past")
        date = args.date
    elif not days:
        # One-off with no explicit date: next time this HH:MM comes around.
        now = datetime.now().replace(second=0, microsecond=0)
        cand = now.replace(hour=hour, minute=minute)
        if cand <= now:
            cand += timedelta(days=1)
        date = cand.strftime("%Y-%m-%d")

    store = Store(args.file)
    alarm = Alarm.create(
        hour, minute, days=days, date=date, label=args.label,
        sound=_check_sound(args.sound), snooze_minutes=args.snooze,
    )
    store.add(alarm)
    store.save()

    label = f"  {alarm.label!r}" if alarm.label else ""
    print(f"Added alarm #{alarm.id}: {alarm.time_str()} ({alarm.repeat_str()}){label}")
    nxt = next_occurrence(alarm, datetime.now())
    if nxt:
        print(f"  next: {_fmt_when(nxt)}  ({_humanize_until(nxt, datetime.now())})")
    return 0


def cmd_list(args) -> int:
    store = Store(args.file)
    if not store.alarms:
        print("No alarms set.  Add one, e.g.:  alarm add -t 07:00 -r weekdays -l 'Wake up'")
        return 0
    now = datetime.now()
    rows = []
    for a in sorted(store.alarms, key=lambda x: x.id):
        nxt = next_occurrence(a, now)
        nxt_s = _fmt_when(nxt) if (nxt and a.enabled) else "-"
        rows.append((a.id, a.time_str(), a.repeat_str(), a.label or "-",
                     "yes" if a.enabled else "no", nxt_s))
    _print_table(["ID", "TIME", "REPEAT", "LABEL", "ON", "NEXT FIRE"], rows)
    return 0


def cmd_next(args) -> int:
    store = Store(args.file)
    now = datetime.now()
    best = None
    for a in store.alarms:
        if not a.enabled:
            continue
        nxt = next_occurrence(a, now)
        if nxt and (best is None or nxt < best[0]):
            best = (nxt, a)
    if not best:
        print("No upcoming alarms.")
        return 0
    nxt, a = best
    label = f" {a.label!r}" if a.label else ""
    print(f"Next alarm: #{a.id} {a.time_str()} ({a.repeat_str()}){label}")
    print(f"  {_fmt_when(nxt)}  -  {_humanize_until(nxt, now)}")
    return 0


def cmd_remove(args) -> int:
    store = Store(args.file)
    changed = False
    for alarm_id in args.ids:
        if store.remove(alarm_id):
            print(f"Removed alarm #{alarm_id}.")
            changed = True
        else:
            print(f"No alarm #{alarm_id}.", file=sys.stderr)
    if changed:
        store.save()
    return 0


def _set_enabled(args, enabled: bool) -> int:
    store = Store(args.file)
    a = store.get(args.id)
    if not a:
        print(f"No alarm #{args.id}.", file=sys.stderr)
        return 2
    a.enabled = enabled
    store.save()
    print(f"Alarm #{a.id} {a.time_str()} is now {'enabled' if enabled else 'disabled'}.")
    return 0


def cmd_enable(args) -> int:
    return _set_enabled(args, True)


def cmd_disable(args) -> int:
    return _set_enabled(args, False)


def _next_enabled(store, now):
    best = None
    for a in store.alarms:
        if not a.enabled:
            continue
        nxt = next_occurrence(a, now)
        if nxt and (best is None or nxt < best[0]):
            best = (nxt, a)
    return best


def _run_header(store, now) -> str:
    lines = [
        "Alarm watcher running - press Ctrl+C to stop.",
        f"  now: {now.strftime('%A, %d %b %Y  %H:%M:%S')}",
    ]
    best = _next_enabled(store, now)
    if best:
        nxt, a = best
        label = f" ({a.label})" if a.label else ""
        lines.append(f"  next: #{a.id} {a.time_str()}{label} - "
                     f"{_fmt_when(nxt)} ({_humanize_until(nxt, now)})")
    else:
        lines.append("  no enabled alarms scheduled.")
    return "\n".join(lines)


def _terminate(signum, frame):
    # Turn SIGTERM (e.g. `alarm stop`, launchd/systemd unload) into a clean shutdown.
    raise KeyboardInterrupt


def cmd_run(args) -> int:
    store = Store(args.file)
    pidfile, logfile = daemon.paths_for(store.path)
    if getattr(args, "pidfile", None):
        pidfile = args.pidfile
    if getattr(args, "log", None):
        logfile = args.log

    daemonized = False
    if getattr(args, "daemon", False):
        if not daemon.supported():
            print("error: background mode is not supported on this platform; "
                  "see service/README.md for Windows Task Scheduler.", file=sys.stderr)
            return 2
        existing = daemon.read_pid(pidfile)
        if daemon.is_running(existing):
            print(f"error: a watcher is already running (pid {existing}).", file=sys.stderr)
            return 2
        # Printed by the foreground process, before we detach.
        print("Starting alarm watcher in the background.")
        print(f"  logs:  {logfile}")
        print("  status: alarm status     stop: alarm stop")
        sys.stdout.flush()
        try:
            daemon.daemonize(logfile, pidfile)  # returns only in the detached process
        except RuntimeError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        daemonized = True
        print(f"--- alarm watcher started (pid {os.getpid()}) "
              f"at {datetime.now().replace(microsecond=0)} ---")

    signal.signal(signal.SIGTERM, _terminate)

    print(_run_header(store, datetime.now().replace(microsecond=0)))
    default_sound = tones.default_ringtone_path(config_dir(args.file))
    snoozes = []  # [{when, label, sound, snooze}]

    def do_ring(label, when, sound, snooze_minutes):
        print(f"  >>> rang at {datetime.now().strftime('%H:%M:%S')} - {label or 'Alarm'}")
        res = ring.ring(label or "Alarm", when=when, sound_path=sound or default_sound,
                        quiet=args.quiet, snooze_minutes=snooze_minutes,
                        ring_seconds=args.ring_seconds)
        if res == ring.SNOOZE:
            fire_at = datetime.now().replace(microsecond=0) + timedelta(minutes=snooze_minutes)
            snoozes.append({"when": fire_at, "label": label or "Alarm",
                            "sound": sound, "snooze": snooze_minutes})
            print(f"  snoozed - rings again around {fire_at.strftime('%H:%M')}.")

    try:
        while True:
            now = datetime.now().replace(microsecond=0)
            try:
                store.load()  # pick up alarms added/edited in another terminal
            except StoreError:
                pass

            for a in sorted(store.alarms, key=lambda x: x.id):
                occ = should_fire(a, now)
                if not occ:
                    continue
                a.last_triggered = occ.isoformat()
                if not a.is_recurring():
                    a.enabled = False  # one-off alarms fire once, then switch off
                store.save()
                do_ring(a.label, occ, a.sound, a.snooze_minutes)
                if args.once:
                    return 0

            for s in [s for s in snoozes if s["when"] <= now]:
                snoozes.remove(s)
                do_ring(s["label"], now, s["sound"], s["snooze"])
                if args.once:
                    return 0

            time.sleep(max(1, args.tick))
    except KeyboardInterrupt:
        print("\nAlarm watcher stopped.")
    finally:
        if daemonized:
            try:
                os.remove(pidfile)
            except OSError:
                pass
    return 0


def cmd_stop(args) -> int:
    pidfile, _ = daemon.paths_for(resolve_path(args.file))
    if getattr(args, "pidfile", None):
        pidfile = args.pidfile
    if not daemon.supported():
        print("Background mode is not used on this platform.", file=sys.stderr)
        return 0
    pid = daemon.stop(pidfile)
    if pid is None:
        print("Alarm watcher is not running.")
    else:
        print(f"Stopped alarm watcher (pid {pid}).")
    return 0


def cmd_status(args) -> int:
    pidfile, logfile = daemon.paths_for(resolve_path(args.file))
    if getattr(args, "pidfile", None):
        pidfile = args.pidfile
    pid = daemon.read_pid(pidfile)
    if daemon.is_running(pid):
        print(f"Alarm watcher is running (pid {pid}).")
        print(f"  logs: {logfile}")
    else:
        print("Alarm watcher is not running.")
    return 0


def cmd_test(args) -> int:
    if args.sound:
        sound_path = _check_sound(args.sound)
    else:
        sound_path = tones.default_ringtone_path(config_dir(args.file))
    if sound_path:
        print(f"Playing ringtone: {sound_path}")
    else:
        print("No audio player/ringtone available - using the terminal bell.")
    ring.ring("Test", when=datetime.now(), sound_path=sound_path,
              quiet=args.quiet, ring_seconds=args.ring_seconds, interactive=False)
    print("Done. If you heard the ringtone and saw a desktop notification, you're set.")
    return 0


def cmd_timer(args) -> int:
    seconds = parse_duration(args.duration)
    interactive = _stdout_isatty()
    end = time.monotonic() + seconds
    label = args.label or "Timer done"
    print(f"Timer started for {_fmt_secs(seconds)}." + (f"  ({label})" if args.label else ""))
    try:
        while True:
            remaining = end - time.monotonic()
            if remaining <= 0:
                break
            if interactive:
                sys.stdout.write("\r  " + _fmt_secs(remaining) + " remaining     ")
                sys.stdout.flush()
                time.sleep(0.2)
            else:
                time.sleep(min(1.0, remaining))
    except KeyboardInterrupt:
        print("\nTimer cancelled.")
        return 130
    if interactive:
        sys.stdout.write("\r" + " " * 40 + "\r")
        sys.stdout.flush()
    ring.ring(label, when=datetime.now(), quiet=args.quiet, ring_seconds=args.ring_seconds,
              sound_path=tones.default_ringtone_path(config_dir(args.file)))
    return 0


def _stdout_isatty() -> bool:
    try:
        return sys.stdout.isatty()
    except Exception:
        return False


# --------------------------------------------------------------------------- #
# Argument parser
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--file", metavar="PATH",
                        help="path to the alarm store JSON (default: ~/.config/alarmclock/alarms.json)")

    p = argparse.ArgumentParser(
        prog="alarm",
        description="A dependency-free command-line alarm clock.",
        epilog="Run 'alarm <command> -h' for command-specific help.",
    )
    p.add_argument("--version", action="version", version=f"alarm {__version__}")
    sub = p.add_subparsers(dest="command", metavar="<command>")

    a = sub.add_parser("add", parents=[common], help="add an alarm")
    a.add_argument("-t", "--time", required=True, metavar="HH:MM",
                   help="alarm time, e.g. 07:00, 7:30am, 10:15pm")
    a.add_argument("-r", "--repeat", default="once", metavar="SPEC",
                   help="once (default), daily, weekdays, weekends, or a list like mon,wed,fri / mon-fri")
    a.add_argument("-d", "--date", metavar="YYYY-MM-DD",
                   help="fire once on a specific date (mutually exclusive with --repeat)")
    a.add_argument("-l", "--label", default="", help="a name for the alarm")
    a.add_argument("--snooze", type=int, default=9, metavar="MIN",
                   help="snooze length in minutes (default 9)")
    a.add_argument("--sound", metavar="PATH", help="path to a sound file to play")
    a.set_defaults(func=cmd_add)

    ls = sub.add_parser("list", parents=[common], help="list all alarms")
    ls.set_defaults(func=cmd_list)

    nx = sub.add_parser("next", parents=[common], help="show the next alarm due")
    nx.set_defaults(func=cmd_next)

    rm = sub.add_parser("remove", parents=[common], aliases=["rm"], help="remove alarm(s) by id")
    rm.add_argument("ids", nargs="+", type=int, metavar="ID")
    rm.set_defaults(func=cmd_remove)

    en = sub.add_parser("enable", parents=[common], help="enable an alarm")
    en.add_argument("id", type=int)
    en.set_defaults(func=cmd_enable)

    di = sub.add_parser("disable", parents=[common], help="disable an alarm")
    di.add_argument("id", type=int)
    di.set_defaults(func=cmd_disable)

    rn = sub.add_parser("run", parents=[common], help="watch the clock and ring alarms as they come due")
    rn.add_argument("--tick", type=int, default=5, metavar="SEC",
                    help="how often to check the clock, in seconds (default 5)")
    rn.add_argument("--once", action="store_true", help="exit after the first alarm fires")
    rn.add_argument("--quiet", action="store_true", help="show the banner but make no sound")
    rn.add_argument("--ring-seconds", type=int, default=60, metavar="SEC",
                    help="how long to ring when not interactive (default 60)")
    rn.add_argument("--daemon", action="store_true",
                    help="detach and run in the background (survives closing the terminal)")
    rn.add_argument("--log", metavar="PATH", help="log file when running with --daemon")
    rn.add_argument("--pidfile", metavar="PATH", help="PID file when running with --daemon")
    rn.set_defaults(func=cmd_run)

    st = sub.add_parser("stop", parents=[common], help="stop a background watcher started with --daemon")
    st.add_argument("--pidfile", metavar="PATH", help="PID file to look for")
    st.set_defaults(func=cmd_stop)

    stat = sub.add_parser("status", parents=[common], help="show whether a background watcher is running")
    stat.add_argument("--pidfile", metavar="PATH", help="PID file to look for")
    stat.set_defaults(func=cmd_status)

    ts = sub.add_parser("test", parents=[common],
                        help="play the ringtone and fire a test desktop notification")
    ts.add_argument("--sound", metavar="PATH", help="test a specific sound file instead of the default")
    ts.add_argument("--quiet", action="store_true", help="show the notification but make no sound")
    ts.add_argument("--ring-seconds", type=int, default=3, metavar="SEC",
                    help="how long to play (default 3)")
    ts.set_defaults(func=cmd_test)

    tm = sub.add_parser("timer", parents=[common], help="run a countdown timer that rings when done")
    tm.add_argument("duration", help="e.g. 10m, 90s, 1h30m, or a bare number of minutes")
    tm.add_argument("-l", "--label", default="", help="a name for the timer")
    tm.add_argument("--quiet", action="store_true", help="show the banner but make no sound")
    tm.add_argument("--ring-seconds", type=int, default=60, metavar="SEC",
                    help="how long to ring when not interactive (default 60)")
    tm.set_defaults(func=cmd_timer)

    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0
    try:
        return args.func(args) or 0
    except KeyboardInterrupt:
        print()
        return 130
    except (ValueError, StoreError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
