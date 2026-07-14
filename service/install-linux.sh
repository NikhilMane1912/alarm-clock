#!/usr/bin/env bash
# Install the alarm watcher as a systemd *user* service (Linux).
#
# Starts at login, restarts on crash (Restart=always), and keeps running after you
# close the terminal. systemd supervises it in the foreground, so no --daemon here.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$HERE/.." && pwd)"
PYTHON="$(command -v python3 || true)"
if [ -z "$PYTHON" ]; then
    echo "error: python3 was not found on your PATH" >&2
    exit 1
fi

UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$UNIT_DIR"

sed -e "s|__PYTHON__|$PYTHON|g" -e "s|__PROJECT_DIR__|$PROJECT_DIR|g" \
    "$HERE/alarmclock.service" > "$UNIT_DIR/alarmclock.service"

systemctl --user daemon-reload
systemctl --user enable --now alarmclock.service

echo "Installed and started systemd user service 'alarmclock'."
echo "Status: systemctl --user status alarmclock"
echo "Logs:   journalctl --user -u alarmclock -f"
echo
echo "Tip: to keep it running even when you are not logged in, run once:"
echo "  sudo loginctl enable-linger \"$USER\""
