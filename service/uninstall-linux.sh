#!/usr/bin/env bash
# Remove the systemd user service installed by install-linux.sh.
set -euo pipefail

systemctl --user disable --now alarmclock.service 2>/dev/null || true
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/alarmclock.service"
systemctl --user daemon-reload || true
echo "Removed systemd user service 'alarmclock'."
