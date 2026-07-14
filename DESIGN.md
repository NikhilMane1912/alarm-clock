# Alarm Clock CLI — Requirements, Design & Implementation Plan

This document is the "thinking" pass that precedes the code. The brief was deliberately
open ("no detailed spec; decide what to build"), so a large part of the work is turning a
one-line ask into a concrete, defensible specification and then a plan. Decisions are made
autonomously per the brief; assumptions are stated explicitly so they can be challenged.

---

## 1. Problem statement & interpretation

Build a usable **alarm clock** that runs entirely in the terminal. An alarm clock is not just
a "sleep then beep" script — the defining features are: alarms **persist** across runs, they
can **recur** (every weekday, weekends, specific days), they can be **managed** (list / edit /
delete / disable), and when one fires it must be **impossible to miss** (loud, visible) yet
**dismissible** (snooze / stop). I optimize for those properties.

### Scope decisions (made autonomously)

| Decision | Choice | Rationale |
|---|---|---|
| Language / runtime | Python 3.8+ | Broadly available; matches the brief. |
| Dependencies | **Zero third-party** (stdlib only) | "Runs anywhere with Python", trivial to review, no install friction. `argparse`, `datetime`, `json`, `subprocess` cover everything. |
| Persistence | JSON file under a config dir | The brief bans a database. A single human-readable JSON file is the simplest thing that survives restarts and is easy to inspect/back up. |
| Concurrency model | Single foreground `run` loop | A CLI can't reliably background a daemon cross-platform without a lot of ceremony. A clear foreground watcher (`alarm run`) is honest and testable; OS schedulers (launchd/systemd/cron) can wrap it if the user wants it always-on. |
| Time semantics | Local wall-clock, naive `datetime` | An alarm clock means "07:00 where I am". Timezone/DST handling via `datetime.now()` tracking the system clock is the least-surprising behavior. |
| UI | ASCII/ANSI in the terminal only | Brief: CLI only. |

### Explicitly out of scope

World clock, cron-grade scheduling syntax, background auto-start/installation, GUI/tray,
audio synthesis, and multi-user support. A **timer/countdown** is included because it is
small, self-contained, and something people genuinely expect from an "alarm clock" app.

---

## 2. Requirements

### Functional
1. **Add** an alarm at a given time (`HH:MM`, accepting both 24h and 12h `am/pm`).
2. Support **one-off** alarms (fire once at the next occurrence, or on a specific date) and
   **recurring** alarms (`daily`, `weekdays`, `weekends`, or an explicit day list `mon,wed,fri`).
3. Optional **label**, per-alarm **snooze duration**, and optional custom **sound file**.
4. **List** alarms in a readable table showing id, time, repeat, label, enabled state, and the
   computed **next fire** time.
5. **Remove**, **enable**, and **disable** alarms by id.
6. Show the **next** alarm due.
7. **Run** a watcher that fires alarms at the right minute: visible banner + repeating sound,
   with interactive **snooze** and **dismiss**.
8. **Timer**: countdown from a human duration (`10m`, `90s`, `1h30m`) that rings when done.

### Non-functional
- **Correctness of firing** is the top priority: never double-fire a single occurrence; never
  fire a stale alarm just because the watcher started late; don't miss an alarm because the
  loop slept across the minute boundary.
- **Zero data loss**: writes to the store are atomic (temp file + `os.replace`).
- **Portability**: works on macOS, Linux, Windows; degrades gracefully when no audio player
  exists (falls back to the terminal bell).
- **Reviewability**: pure, side-effect-free scheduling logic that is unit-testable without
  sleeping or touching the clock.
- **Good CLI ergonomics**: helpful `--help`, sensible defaults, clear errors, friendly ids.

---

## 3. Key design decisions & trade-offs

### 3.1 Separate *pure* scheduling from *effectful* running
The hard part of an alarm clock is deciding **whether an alarm should fire right now**. I make
that a pure function of `(alarm, now)` with no I/O, no `sleep`, no `datetime.now()` inside it.
The `run` loop is a thin shell that supplies `now`, calls the pure logic, and performs effects
(sound, prompts, persistence). This makes the correctness-critical code exhaustively testable.

### 3.2 Firing algorithm — "most recent occurrence within a grace window"
Naive approaches are buggy:
- *"Fire when `now.hour==h and now.minute==m`"* → misses the alarm if the loop sleeps across
  the boundary, and can double-fire within the same minute.
- *"Track next_fire timestamp and compare"* → workable but fiddly to keep in sync across edits.

I use: for each alarm compute **`previous_occurrence(now)`** = the most recent scheduled
datetime `<= now`. The alarm fires iff:

```
occ = previous_occurrence(alarm, now)
occ is not None
AND (now - occ) <= GRACE            # default 120s: don't fire alarms that are long overdue
AND (last_triggered is None OR occ > last_triggered)   # this occurrence hasn't fired yet
```

On fire we set `last_triggered = occ`. Properties this gives us for free:
- **No double-fire**: `last_triggered` advances to the occurrence; the condition is false until
  the *next* occurrence.
- **No stale fire on late start**: the grace window means starting the watcher at 09:05 will
  not retro-fire a 07:00 alarm.
- **Boundary-safe**: as long as the tick interval < grace, a loop that wakes a few seconds late
  still catches the occurrence.

`GRACE` (120s) comfortably exceeds the default tick (a few seconds) with margin.

### 3.3 "Once" alarms get a concrete date at creation time
A one-off "at 07:00" is resolved to a concrete date (today if 07:00 is still ahead, else
tomorrow) **when created**, then stored. This prevents an unfired one-off from silently
drifting to a new day, and lets a specific `--date` be supported by the same field. One-off
alarms **auto-disable after firing** so they don't linger.

### 3.4 Recurrence as a set of weekdays
`daily`/`weekdays`/`weekends`/explicit lists all reduce to a **set of weekday integers**
(Mon=0…Sun=6, matching `datetime.weekday()`). `previous_occurrence`/`next_occurrence` walk day
by day (bounded to 7 iterations) to find a matching weekday. Simple, correct, no calendar math.

### 3.5 Snooze is transient (in-memory), not persisted
A snooze belongs to the *running* session ("remind me again in 9 minutes"), not to the saved
alarm definition. The watcher keeps snoozes in memory as ad-hoc future occurrences. Restarting
the watcher clears snoozes, which is the intuitive behavior.

### 3.6 Sound abstraction with graceful fallback
`play(sound)` dispatches by platform: macOS `afplay`, Linux `paplay`→`aplay`, Windows
`winsound`. If a real player/file is unavailable it falls back to the ASCII **bell** (`\a`).
The banner is always printed, so the alarm is visible even with no audio at all. Failures in
the sound layer never crash the watcher.

### 3.7 Interactive vs non-interactive ring
If stdin is a TTY, the ring loop prompts `[s]nooze / [d]ismiss`. If not a TTY (piped, CI,
tests), it rings for a bounded number of seconds and auto-dismisses, so the program never hangs.

---

## 4. Architecture

A small package (clearer than one giant file, and it lets scheduling be imported by tests):

```
alarm-clock/
├── alarmclock/
│   ├── __init__.py       # version
│   ├── __main__.py       # enables `python -m alarmclock`
│   ├── models.py         # Alarm dataclass, Repeat parsing, time parsing, (de)serialization
│   ├── scheduler.py      # PURE: previous/next occurrence, should_fire  (no I/O)
│   ├── storage.py        # JSON load/save (atomic), add/remove/get, id assignment
│   ├── sound.py          # cross-platform sound + bell fallback
│   ├── ring.py           # ringing UX: banner, snooze/dismiss loop
│   └── cli.py            # argparse subcommands + run loop + timer
├── tests/                # stdlib unittest: scheduler, models, storage, timer parsing
├── DESIGN.md             # this document
├── README.md
└── pyproject.toml        # console entry point `alarm`
```

Dependency direction: `cli → {storage, scheduler, ring, models}`, `ring → sound`,
everything → `models`. `scheduler` depends on nothing but `models` + stdlib.

---

## 5. Data model

```
Alarm:
  id: int                 # small, friendly, assigned max+1
  hour: int               # 0–23
  minute: int             # 0–59
  days: list[int]         # weekdays for recurring ([] => one-off)
  date: str | None        # 'YYYY-MM-DD' for one-off (set at creation)
  label: str
  enabled: bool
  sound: str | None       # path to a custom sound file
  snooze_minutes: int     # default 9
  last_triggered: str|None # ISO timestamp of the last fired occurrence
  created_at: str          # ISO timestamp
```

Store file (default `${XDG_CONFIG_HOME:-~/.config}/alarmclock/alarms.json`, overridable by
`--file` or `$ALARMCLOCK_FILE`):

```json
{ "version": 1, "next_id": 4, "alarms": [ { ...Alarm... } ] }
```

Atomic write: serialize to `alarms.json.tmp`, then `os.replace()` onto the real file.

---

## 6. CLI surface

```
alarm add    -t 07:00 [-r daily|weekdays|weekends|mon,wed,fri] [-d YYYY-MM-DD]
                      [-l "Label"] [--snooze 9] [--sound path]
alarm list   [--all]
alarm next
alarm remove <id...>
alarm enable  <id>
alarm disable <id>
alarm run    [--tick 5] [--once] [--quiet] [--ring-seconds 60]
alarm timer  <duration> [-l "Label"] [--quiet]     # e.g. 10m, 90s, 1h30m
```

Global: `--file PATH`, `--version`. Time parsing accepts `07:00`, `7:00`, `7am`, `10:30pm`.

---

## 7. Testing strategy

Pure logic is tested without sleeping or reading the real clock — `now` is injected.

- **scheduler**: previous/next occurrence for recurring (incl. weekday wrap) and one-off;
  `should_fire` across the grace boundary and the `last_triggered` guard (no double-fire, no
  stale fire, boundary-safe).
- **models**: time parsing (12h/24h, invalid), repeat-spec parsing (`daily`/`weekends`/list),
  serialization round-trip.
- **storage**: add assigns increasing ids; remove; get; atomic save/load round-trip on a temp
  file.
- **timer**: duration parsing (`10m`, `90s`, `1h30m`, `45`, invalid).
- **smoke** (manual, in the sandbox): `add`→`list`→`remove`; a bounded `run --once` with an
  alarm ~2s in the future to confirm it actually fires and exits (bell fallback, non-TTY).

Verification is a first-class task, not an afterthought.

---

## 8. Implementation plan (milestones)

1. **Core**: `models` (parsing + dataclass + (de)serialization) → `scheduler` (pure) →
   `storage` (atomic JSON). This is the correctness spine.
2. **Effects**: `sound` (platform dispatch + bell) → `ring` (banner + snooze/dismiss, TTY-aware).
3. **CLI**: wire subcommands to storage/scheduler; implement the `run` watcher and `timer`.
4. **Tests**: unittest suite for the pure/core layers + timer parsing.
5. **Verify**: run suite; smoke-test the CLI and a real bounded fire; fix issues.
6. **Docs & deliver**: README (install/usage/examples), then hand over the files.

## 9. Risks & mitigations
- *Audio varies by OS* → dispatch + always-visible banner + bell fallback; never fatal.
- *Loop drift / missed minute* → grace-window firing (§3.2), tick ≪ grace.
- *Corrupted store* → atomic writes; tolerate/validate on load with a clear error.
- *Watcher not always running* → see §10 (added after initial build).

## 10. Addendum — keeping the watcher alive (follow-up)

The first cut left "always on" to the user. The obvious first question was *"how does it keep
running once I close the terminal?"*, so this was added as a deliberately two-tier design
rather than one heavyweight mechanism:

1. **Built-in background mode** (`run --daemon`, `stop`, `status`). POSIX double-fork +
   `setsid` detaches from the controlling terminal; output is redirected to a log file and a
   PID file is recorded so `stop`/`status` can find the process. SIGTERM is caught and turned
   into a clean shutdown that removes the PID file. A running-PID check prevents a double
   start. This answers "survives closing the terminal" with zero setup, but does **not**
   restart after a reboot or crash.

2. **OS service integration** (`service/`): a launchd LaunchAgent (macOS) and a systemd user
   service (Linux), each with auto-start at login and auto-restart (`KeepAlive` /
   `Restart=always`), plus Task Scheduler notes for Windows. This is the reboot-proof,
   self-healing tier.

Key design point: the two tiers must **not** be combined. A supervisor (launchd/systemd)
expects to manage a **foreground** process — if our code self-daemonized under it, the fork
would look like a crash and trigger a restart loop. So the service files run `alarm run`
*without* `--daemon` and let the supervisor own detachment and restarts; `--daemon` is only
for the manual, unsupervised case.

Consequence worth documenting: when supervised there is no attached keyboard, so alarms ring
for `--ring-seconds` and then auto-dismiss (snooze needs an interactive terminal). Audio still
works because these run inside the user's GUI login session. This also updates §1's original
"out of scope: background auto-start" note — it is now in scope.
