#!/usr/bin/env bash
# Remove the alarm watcher LaunchAgent installed by install-macos.sh.
set -euo pipefail

LABEL="com.alarmclock.watcher"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

launchctl unload "$PLIST" 2>/dev/null || true
rm -f "$PLIST"
echo "Removed LaunchAgent '$LABEL'."
