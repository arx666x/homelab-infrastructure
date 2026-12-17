#!/usr/bin/env bash
# =============================================================================
# Installiert einen launchd-Agent, der den ScanSnap-Eingang automatisch nach
# paperless-ngx hochlaedt (paperless_import.py inbox).
#
#   ./scripts/paperless/install-scansnap-agent.sh [EINGANG]   (Default ~/SnapScan)
#   ./scripts/paperless/install-scansnap-agent.sh --uninstall
#
# Ausloeser: jede Aenderung im Eingang (WatchPaths) + alle 5 Minuten als
# Wiederholung (z.B. wenn paperless gerade nicht erreichbar war).
# Log: ~/Library/Logs/paperless-scansnap.log
# Voraussetzung: API-Token im Schluesselbund (siehe docs/paperless-deployment.md)
# =============================================================================
set -euo pipefail

LABEL="io.reckeweg.paperless-scansnap"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
SCRIPT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/paperless_import.py"
LOG="$HOME/Library/Logs/paperless-scansnap.log"

if [[ "${1:-}" == "--uninstall" ]]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "entfernt: $PLIST"
  exit 0
fi

INBOX="${1:-$HOME/SnapScan}"
[[ -d "$INBOX" ]] || { echo "Eingang $INBOX existiert nicht"; exit 1; }
security find-generic-password -s paperless-api -w >/dev/null 2>&1 || {
  echo "Kein API-Token im Schluesselbund. Erst:"
  echo "  security add-generic-password -s paperless-api -a \"\$USER\" -w"
  exit 1
}

cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/python3</string>
    <string>-I</string>
    <string>$SCRIPT</string>
    <string>inbox</string>
    <string>$INBOX</string>
    <string>--tag</string>
    <string>ScanSnap</string>
  </array>
  <key>WatchPaths</key>
  <array><string>$INBOX</string></array>
  <key>StartInterval</key><integer>300</integer>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
PLIST

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "aktiv: $LABEL -> $INBOX  (Log: $LOG)"
