#!/bin/bash
# uninstall.sh — remove the K3502ZA backlight userspace tools (and optionally EFI kext).
#
# Usage:
#   sudo ./uninstall.sh                       # remove userspace helper, app, agents
#   sudo ./uninstall.sh --remove-efi /Volumes/XXX  # also remove kext from specified EFI
set -euo pipefail

BASE="$(cd "$(dirname "$0")" && pwd)"
NAME="K3502ZABacklight"
APP_NAME="ASUS键盘背光.app"
REMOVE_EFI=0
OC_ROOT="${OC_VOL:-}"

while [ $# -gt 0 ]; do
    case "$1" in
        --remove-efi)
            REMOVE_EFI=1
            if [ $# -ge 2 ] && [[ "$2" != --* ]]; then
                OC_ROOT="$2"
                shift
            fi
            ;;
        *)
            echo "unknown arg: $1" >&2
            exit 1
            ;;
    esac
    shift
done

if [ "$(id -u)" -ne 0 ]; then
    echo "run as root: sudo $0" >&2
    exit 1
fi
REAL_USER="${SUDO_USER:-$(stat -f %Su /dev/console)}"
UID_NUM="$(id -u "$REAL_USER")"
HOME_DIR="$(dscl . -read "/Users/$REAL_USER" NFSHomeDirectory | awk '{print $2}')"

echo "== stop and remove app & login agent =="
sudo -u "$REAL_USER" osascript -e 'tell application id "org.local.asus.k3502za-backlight.app" to quit' 2>/dev/null || true
APP_PLIST="$HOME_DIR/Library/LaunchAgents/local.asus.k3502za-backlight-app.plist"
sudo -u "$REAL_USER" launchctl bootout "gui/$UID_NUM" "$APP_PLIST" 2>/dev/null || true
rm -f "$APP_PLIST"
rm -rf "$HOME_DIR/Applications/$APP_NAME"

echo "== stop and remove root helper LaunchDaemon & legacy agents =="
HELPER_PLIST="/Library/LaunchDaemons/org.local.asus.k3502za-backlight-helper.plist"
launchctl bootout system "$HELPER_PLIST" 2>/dev/null || true
rm -f "$HELPER_PLIST" /var/run/k3502za-backlight.sock

launchctl bootout "gui/$UID_NUM" \
    /Library/LaunchAgents/org.local.asus.k3502za-backlight.plist 2>/dev/null || true
sudo -u "$REAL_USER" launchctl bootout "gui/$UID_NUM" \
    "$HOME_DIR/Library/LaunchAgents/local.asus.kbl-daemon.plist" 2>/dev/null || true
rm -f /Library/LaunchAgents/org.local.asus.k3502za-backlight.plist
rm -f "$HOME_DIR/Library/LaunchAgents/local.asus.kbl-daemon.plist"
rm -f /usr/local/bin/kbl_helper /usr/local/bin/kbl_daemon /usr/local/bin/kblctl

echo "== ensure f1-mute hidutil mapping has no leftover F6/F7 entries =="
sudo -H -u "$REAL_USER" python3 "$BASE/hidmap-update.py"

if [ "$REMOVE_EFI" -eq 1 ]; then
    echo "== remove kext from EFI =="
    if [ -z "$OC_ROOT" ] || [ ! -f "$OC_ROOT/EFI/OC/config.plist" ] || [ ! -w "$OC_ROOT/EFI/OC/config.plist" ]; then
        echo "ERROR: writable $OC_ROOT/EFI/OC/config.plist not found." >&2
        exit 1
    fi
    CONFIG="$OC_ROOT/EFI/OC/config.plist"
    KEXTS="$OC_ROOT/EFI/OC/Kexts"
    STAMP="$(date +%Y%m%d-%H%M%S)"
    cp -p "$CONFIG" "$CONFIG.bak-uninstall-$STAMP"

    python3 - "$CONFIG" "$NAME" <<'PY'
import plistlib, sys
config_path, name = sys.argv[1], sys.argv[2]
with open(config_path, 'rb') as f:
    cfg = plistlib.load(f)
before = len(cfg["Kernel"]["Add"])
cfg["Kernel"]["Add"] = [e for e in cfg["Kernel"]["Add"]
                        if e.get("BundlePath") != name + ".kext"]
with open(config_path, 'wb') as f:
    plistlib.dump(cfg, f, sort_keys=False)
print("Kernel/Add entries removed:", before - len(cfg["Kernel"]["Add"]))
PY
    rm -rf "$KEXTS/$NAME.kext"
    echo "EFI updated (backup: $CONFIG.bak-uninstall-$STAMP)."
fi

echo "Uninstall complete."
