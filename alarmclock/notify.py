"""Best-effort desktop notifications.

This is the answer to "how do I know it rang if the terminal is closed?" — when the watcher
fires it raises a native OS notification, so a banner appears whether or not any terminal is
open. Everything here is best-effort and never raises: if no notifier is available the alarm
still sounds and still writes to the log.

  macOS   -> terminal-notifier if installed, else AppleScript (osascript)
  Linux   -> notify-send (libnotify), if present
  Windows -> a PowerShell toast, best-effort
"""

from __future__ import annotations

import shutil
import subprocess
import sys

_DEVNULL = subprocess.DEVNULL


def notify(title: str, message: str) -> bool:
    """Show a desktop notification. Returns True if one was dispatched."""
    try:
        if sys.platform == "darwin":
            return _macos(title, message)
        if sys.platform.startswith("linux"):
            return _linux(title, message)
        if sys.platform.startswith("win"):
            return _windows(title, message)
    except Exception:
        return False
    return False


def _macos(title: str, message: str) -> bool:
    tn = shutil.which("terminal-notifier")
    if tn:
        subprocess.run([tn, "-title", title, "-message", message, "-sound", "default"],
                       stdout=_DEVNULL, stderr=_DEVNULL, timeout=10)
        return True
    osa = shutil.which("osascript")
    if osa:
        script = f'display notification {_applescript_str(message)} with title {_applescript_str(title)}'
        subprocess.run([osa, "-e", script], stdout=_DEVNULL, stderr=_DEVNULL, timeout=10)
        return True
    return False


def _linux(title: str, message: str) -> bool:
    ns = shutil.which("notify-send")
    if ns:
        subprocess.run([ns, "-u", "critical", title, message],
                       stdout=_DEVNULL, stderr=_DEVNULL, timeout=10)
        return True
    return False


def _windows(title: str, message: str) -> bool:
    ps = shutil.which("powershell") or shutil.which("pwsh")
    if not ps:
        return False
    script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null;"
        "$t=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
        "[Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
        f"$t.GetElementsByTagName('text')[0].AppendChild($t.CreateTextNode('{_ps_str(title)}')) > $null;"
        f"$t.GetElementsByTagName('text')[1].AppendChild($t.CreateTextNode('{_ps_str(message)}')) > $null;"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Alarm Clock')"
        ".Show([Windows.UI.Notifications.ToastNotification]::new($t));"
    )
    subprocess.run([ps, "-NoProfile", "-Command", script],
                   stdout=_DEVNULL, stderr=_DEVNULL, timeout=15)
    return True


def _applescript_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _ps_str(s: str) -> str:
    return s.replace("'", "''")
