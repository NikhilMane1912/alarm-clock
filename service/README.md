# Keeping the alarm watcher running

`alarm run` only rings alarms while it is running. There are two independent ways to keep
it alive after you close the terminal — pick based on how permanent you want it.

## Option A — background mode (quick, no setup)

Built into the CLI. Detaches from the terminal so it survives closing the window:

```bash
alarm run --daemon      # start in the background
alarm status            # is it running? where are the logs?
alarm stop              # stop it
```

Logs and the PID file live next to your alarm store (default
`~/.config/alarmclock/`). This keeps running until you `stop` it or the machine reboots —
it does **not** restart on its own after a reboot or a crash. (POSIX only; on Windows use
Option B.)

## Option B — run as a service (survives reboot + auto-restarts)

Have the OS supervise the watcher: it starts at login, is restarted automatically if it
ever exits, and keeps running with the terminal closed. These run the watcher in the
**foreground** and let the OS do the supervising, so do **not** add `--daemon`.

### macOS (launchd)

```bash
service/install-macos.sh      # installs a LaunchAgent and starts it
service/uninstall-macos.sh    # removes it
```

Installs `~/Library/LaunchAgents/com.alarmclock.watcher.plist` with `RunAtLoad` and
`KeepAlive`. Logs: `~/.config/alarmclock/watcher.log`.

### Linux (systemd user service)

```bash
service/install-linux.sh      # installs + enables a user service
service/uninstall-linux.sh    # removes it
```

```bash
systemctl --user status alarmclock          # check it
journalctl --user -u alarmclock -f          # follow logs
sudo loginctl enable-linger "$USER"         # (optional) run even when logged out
```

### Windows (Task Scheduler)

Windows has no `fork`, so use a scheduled task set to run at logon. In an elevated
PowerShell, from the project folder:

```powershell
$py = (Get-Command pythonw.exe).Source   # pythonw = no console window
$action  = New-ScheduledTaskAction -Execute $py -Argument "-m alarmclock run" -WorkingDirectory (Get-Location)
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "AlarmClockWatcher" -Action $action -Trigger $trigger -Settings $settings
```

Remove with: `Unregister-ScheduledTask -TaskName "AlarmClockWatcher"`.

## Notes

- **Audio in the background.** These run inside your logged-in GUI session, so `afplay`
  (macOS) and the Linux players still play through your speakers. The visual banner goes to
  the log file rather than a visible terminal.
- **Snooze needs a terminal.** When supervised, there's no keyboard attached, so alarms
  ring for `--ring-seconds` and then dismiss. Snooze is available when you run `alarm run`
  interactively in a terminal.
- **Custom store location.** The scripts use the default store. To point the service at a
  different file, add `--file /path/to/alarms.json` to the `ExecStart`/`ProgramArguments`
  line (or set the `ALARMCLOCK_FILE` environment variable in the unit/plist).
- **One watcher is enough.** Don't combine Option A and Option B for the same store.
