#!/usr/bin/env bash
# Install the alarm watcher as a macOS LaunchAgent.
#
# This is the "always on" option: the watcher starts at login, keeps running after
# you close the terminal, and is automatically restarted if it ever exits (KeepAlive).
# launchd supervises it in the foreground, so we do NOT pass --daemon here.
set -euo pipefail

LABEL="com.alarmclock.watcher"
AGENTS_DIR="$HOME/Library/LaunchAgents"
PLIST="$AGENTS_DIR/$LABEL.plist"
LOG_DIR="$HOME/.config/alarmclock"

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="$(command -v python3 || true)"
if [ -z "$PYTHON" ]; then
    echo "error: python3 was not found on your PATH" >&2
    exit 1
fi

mkdir -p "$AGENTS_DIR" "$LOG_DIR"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$LABEL</string>
    <key>ProgramArguments</key>
    <array>
        <string>$PYTHON</string>
        <string>-m</string>
        <string>alarmclock</string>
        <string>run</string>
        <string>--tick</string>
        <string>15</string>
        <string>--ring-seconds</string>
        <string>90</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$PROJECT_DIR</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>ProcessType</key>
    <string>Interactive</string>
    <key>StandardOutPath</key>
    <string>$LOG_DIR/watcher.log</string>
    <key>StandardErrorPath</key>
    <string>$LOG_DIR/watcher.log</string>
</dict>
</plist>
EOF

echo "Wrote $PLIST"
# 'load'/'unload' work across macOS versions. On newer macOS you can instead use:
#   launchctl bootout gui/$(id -u)/$LABEL 2>/dev/null || true
#   launchctl bootstrap gui/$(id -u) "$PLIST"
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load -w "$PLIST"

echo "Loaded LaunchAgent '$LABEL'."
echo "The watcher is running now and will start automatically at login."
echo "Logs: $LOG_DIR/watcher.log"
echo "Remove with: $(dirname "${BASH_SOURCE[0]}")/uninstall-macos.sh"
