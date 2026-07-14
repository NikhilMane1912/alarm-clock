# alarm — a command-line alarm clock

A small, dependency-free alarm clock for your terminal. Set recurring or one-off
alarms, list and manage them, run a watcher that rings when they come due (with
snooze), and use a quick countdown timer. Pure Python standard library — nothing to
`pip install`, works on macOS, Linux, and Windows.

## Why it's built this way

- **Standard library only.** No third-party dependencies, so it runs anywhere Python 3.8+
  does and is trivial to audit.
- **Alarms persist** in a single human-readable JSON file (no database), written atomically
  so a crash mid-write can't corrupt it.
- **Correct firing.** The decision "should this alarm ring now?" is a pure, unit-tested
  function that won't double-fire an alarm, won't fire a stale one if the watcher starts
  late, and won't miss the minute if the loop wakes a couple of seconds behind.

See [`DESIGN.md`](DESIGN.md) for the full requirements, design decisions, and trade-offs.

## Install

No install is required — from the project directory:

```bash
python3 -m alarmclock --help
```

Or install it to get a proper `alarm` command:

```bash
pip install -e .
alarm --help
```

## Quick start

```bash
# A recurring wake-up on weekdays
alarm add -t 07:00 -r weekdays -l "Wake up"

# One-off tonight (12-hour times work too)
alarm add -t 10:30pm -l "Take meds"

# Specific days, and a one-off on a specific date
alarm add -t 08:15 -r mon,wed,fri -l "Gym"
alarm add -t 14:00 -d 2026-07-20 -l "Dentist"

alarm list      # see everything
alarm next      # what's next to fire

# Start the watcher — it rings alarms as they come due (Ctrl+C to stop)
alarm run

# Quick countdown that rings when done
alarm timer 10m -l "Tea"
```

## Commands

| Command | What it does |
|---|---|
| `add -t HH:MM [-r SPEC] [-d DATE] [-l LABEL] [--snooze MIN] [--sound PATH]` | Add an alarm |
| `list` | List all alarms with their next fire time |
| `next` | Show the next alarm due |
| `enable <id>` / `disable <id>` | Turn an alarm on or off |
| `remove <id...>` (alias `rm`) | Delete one or more alarms |
| `run [--tick SEC] [--once] [--quiet] [--ring-seconds SEC] [--daemon]` | Watch the clock and ring alarms |
| `stop` / `status` | Stop / check a background watcher started with `--daemon` |
| `timer <duration> [-l LABEL] [--quiet]` | Countdown timer (e.g. `10m`, `90s`, `1h30m`) |

Global: `--file PATH` (choose the store location), `--version`.

### Time formats
`07:00`, `7:00`, `7`, `7am`, `7:30AM`, `10:15pm` — 24-hour or 12-hour.

### Repeat specs
`once` (default), `daily`, `weekdays`, `weekends`, a list like `mon,wed,fri`, or a range
like `mon-fri`.

### Durations (for `timer`)
`90s`, `10m`, `1h30m`, or a bare number meaning minutes (`45` = 45 minutes).

## When an alarm fires

The watcher prints a large banner with the time and label and plays a sound on a loop. If
you're at the terminal it asks you to **snooze** (`s`) or **dismiss** (`d` / Enter). Snoozed
alarms ring again after their snooze interval (default 9 minutes). When run non-interactively
(piped, or under a scheduler) it rings for `--ring-seconds` and then dismisses so it never
hangs. One-off alarms switch themselves off after they fire.

### Sound
Uses a real player when available — `afplay` (macOS), `paplay`/`aplay`/`ffplay`/`play`
(Linux), `winsound` (Windows) — for a custom `--sound` file, and otherwise falls back to the
terminal bell. The banner always shows, so an alarm is never silent-and-invisible.

## Keeping it running after you close the terminal

`alarm run` only rings while it's running, so there are two ways to keep it alive.

**Quick — background mode** (no setup, survives closing the terminal):

```bash
alarm run --daemon     # detaches into the background
alarm status           # running? where are the logs?
alarm stop             # stop it
```

It keeps going until you `stop` it or reboot; logs and the PID file sit next to your alarm
store. (POSIX only — on Windows use a service, below.)

**Permanent — run as an OS service** (starts at login, auto-restarts on crash, survives
reboot). One-line installers live in [`service/`](service/):

```bash
service/install-macos.sh     # macOS  (launchd LaunchAgent)
service/install-linux.sh     # Linux  (systemd user service)
```

Windows uses Task Scheduler. Full details, including the audio/snooze caveats when running
headless, are in [`service/README.md`](service/README.md).

## Where alarms are stored

`${XDG_CONFIG_HOME:-~/.config}/alarmclock/alarms.json` by default. Override per-invocation
with `--file PATH` or by setting `ALARMCLOCK_FILE`.

## Development

```bash
python3 -m unittest discover -s tests -t .   # run the test suite (33 tests, no deps)
```

Layout: `models.py` (data + parsing), `scheduler.py` (pure firing logic), `storage.py`
(atomic JSON), `sound.py` + `ring.py` (the ringing experience), `cli.py` (commands + watcher).

## License

MIT — see [`LICENSE`](LICENSE).
