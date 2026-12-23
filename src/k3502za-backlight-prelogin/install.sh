#!/bin/bash
# install.sh — build and install the K3502ZA F6 keyboard backlight solution.
#
# Architecture (incorporating Tahoe TCC & EFI lessons):
#   1. Clean broken F6/F7 -> 0xC00000035 entries from local.asus.f1-mute.plist
#      (F1-F5 remain 100% untouched).
#   2. Root LaunchDaemon (/Library/LaunchDaemons/org.local.asus.k3502za-backlight-helper.plist):
#      runs /usr/local/bin/kbl_helper as true uid 0, exposing /var/run/k3502za-backlight.sock
#      (0660 root:admin) for K3502ZABacklight.kext access + wake restore.
#   3. Stable menu-bar app (~/Applications/ASUS键盘背光.app) + user LaunchAgent:
#      active CGEventTap swallows bare F6/F7 (tap=toggle, hold=ramp 1->2->3->1)
#      after explicit Accessibility (辅助功能) permission grant.
#   4. EFI kext installation is OPT-IN ONLY (--install-efi /Volumes/XXX) so we
#      never accidentally match read-only NTFS partitions or the wrong EFI.
#
# Safety: never reboots; never sleeps; never touches kmutil/aux collection.
set -euo pipefail

BASE="$(cd "$(dirname "$0")" && pwd)"
NAME="K3502ZABacklight"
APP_NAME="ASUS键盘背光.app"
INSTALL_EFI=0
FORCE_APP=0
OC_ROOT="${OC_VOL:-}"

while [ $# -gt 0 ]; do
    case "$1" in
        --install-efi)
            INSTALL_EFI=1
            if [ $# -ge 2 ] && [[ "$2" != --* ]]; then
                OC_ROOT="$2"
                shift
            fi
            ;;
        --force-app)
            FORCE_APP=1
            ;;
        -h|--help)
            echo "usage: sudo $0 [--install-efi /Volumes/EFI_MOUNT] [--force-app]"
            exit 0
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

echo "== 1. build =="
if [ "$INSTALL_EFI" -eq 1 ]; then
    python3 "$BASE/build.py"
else
    python3 "$BASE/build.py" --userspace-only
fi
chown -R "$REAL_USER":staff "$BASE/build" 2>/dev/null || true

echo "== 2. clean broken F6/F7 hidutil mappings (preserve F1-F5) =="
sudo -H -u "$REAL_USER" python3 "$BASE/hidmap-update.py"

echo "== 3. remove legacy broken LaunchAgents =="
launchctl bootout "gui/$UID_NUM" \
    /Library/LaunchAgents/org.local.asus.k3502za-backlight.plist 2>/dev/null || true
sudo -u "$REAL_USER" launchctl bootout "gui/$UID_NUM" \
    "$HOME_DIR/Library/LaunchAgents/local.asus.kbl-daemon.plist" 2>/dev/null || true
rm -f /Library/LaunchAgents/org.local.asus.k3502za-backlight.plist
rm -f "$HOME_DIR/Library/LaunchAgents/local.asus.kbl-daemon.plist"
rm -f /usr/local/bin/kbl_daemon

echo "== 4. install binaries & root LaunchDaemon (kbl_helper) =="
mkdir -p /usr/local/bin
install -m 755 -o root -g wheel "$BASE/build/kbl_helper" /usr/local/bin/kbl_helper
install -m 755 -o root -g wheel "$BASE/build/kblctl" /usr/local/bin/kblctl

HELPER_PLIST="/Library/LaunchDaemons/org.local.asus.k3502za-backlight-helper.plist"
install -m 644 -o root -g wheel \
    "$BASE/launchd/org.local.asus.k3502za-backlight-helper.plist" \
    "$HELPER_PLIST"
launchctl bootout system "$HELPER_PLIST" 2>/dev/null || true
launchctl bootstrap system "$HELPER_PLIST"
launchctl kickstart -k system/org.local.asus.k3502za-backlight-helper 2>/dev/null || true

echo "== 5. install menu-bar app ($APP_NAME) & login LaunchAgent =="
USER_APPS="$HOME_DIR/Applications"
mkdir -p "$USER_APPS"
chown "$REAL_USER":staff "$USER_APPS"
DEST_APP="$USER_APPS/$APP_NAME"
SRC_APP="$BASE/build/$APP_NAME"
SRC_BIN="$SRC_APP/Contents/MacOS/ASUS键盘背光"
DEST_BIN="$DEST_APP/Contents/MacOS/ASUS键盘背光"

NEED_COPY=1
if [ "$FORCE_APP" -eq 0 ] && [ -f "$DEST_BIN" ] && [ ! "$BASE/src/kbl_app.m" -nt "$DEST_BIN" ]; then
    NEED_COPY=0
    echo "app already up-to-date (newer than src/kbl_app.m); preserving bundle to keep TCC grant intact"
fi

if [ "$NEED_COPY" -eq 1 ]; then
    sudo -u "$REAL_USER" osascript -e 'tell application id "org.local.asus.k3502za-backlight.app" to quit' 2>/dev/null || true
    sleep 0.3
    rm -rf "$DEST_APP"
    cp -R "$SRC_APP" "$DEST_APP"
    chown -R "$REAL_USER":staff "$DEST_APP"
    codesign --verify --strict "$DEST_APP"
    echo "installed $DEST_APP"
fi

APP_PLIST="$HOME_DIR/Library/LaunchAgents/local.asus.k3502za-backlight-app.plist"
mkdir -p "$HOME_DIR/Library/LaunchAgents"
install -m 644 -o "$REAL_USER" -g staff \
    "$BASE/launchd/local.asus.k3502za-backlight-app.plist" \
    "$APP_PLIST"
sudo -u "$REAL_USER" launchctl bootout "gui/$UID_NUM" "$APP_PLIST" 2>/dev/null || true
sudo -u "$REAL_USER" launchctl bootstrap "gui/$UID_NUM" "$APP_PLIST"
sudo -u "$REAL_USER" open -g "$DEST_APP"

if [ "$INSTALL_EFI" -eq 1 ]; then
    echo "== 6. install kext into explicitly specified OpenCore EFI =="
    if [ -z "$OC_ROOT" ] || [ ! -f "$OC_ROOT/EFI/OC/config.plist" ]; then
        echo "ERROR: $OC_ROOT/EFI/OC/config.plist not found." >&2
        echo "Mount the real OpenCore EFI and pass: sudo $0 --install-efi /Volumes/XXX" >&2
        exit 1
    fi
    CONFIG="$OC_ROOT/EFI/OC/config.plist"
    KEXTS="$OC_ROOT/EFI/OC/Kexts"
    KEXT="$BASE/build/$NAME.kext"
    if [ ! -w "$CONFIG" ]; then
        echo "ERROR: $CONFIG is not writable (read-only NTFS/volume?); refusing to continue." >&2
        exit 1
    fi
    STAMP="$(date +%Y%m%d-%H%M%S)"
    BAK_DIR="$BASE/install-$STAMP"
    mkdir -p "$BAK_DIR"
    cp -p "$CONFIG" "$BAK_DIR/config.plist.bak"
    cp -p "$CONFIG" "$CONFIG.bak-$STAMP"
    shasum -a 256 "$CONFIG" | tee "$BAK_DIR/config.sha256"

    rm -rf "$KEXTS/$NAME.kext"
    cp -R "$KEXT" "$KEXTS/$NAME.kext"
    codesign --verify --strict "$KEXTS/$NAME.kext"

    python3 - "$CONFIG" "$NAME" <<'PY'
import plistlib, sys
config_path, name = sys.argv[1], sys.argv[2]
with open(config_path, 'rb') as f:
    cfg = plistlib.load(f)
add = cfg["Kernel"]["Add"]
if any(e.get("BundlePath") == name + ".kext" for e in add):
    print("Kernel/Add entry already present")
else:
    add.append({
        "Arch": "x86_64",
        "BundlePath": name + ".kext",
        "Comment": "K3502ZA keyboard backlight retrofit",
        "Enabled": True,
        "ExecutablePath": "Contents/MacOS/" + name,
        "MaxKernel": "",
        "MinKernel": "",
        "PlistPath": "Contents/Info.plist",
    })
    with open(config_path, 'wb') as f:
        plistlib.dump(cfg, f, sort_keys=False)
    print("Kernel/Add entry added")
PY
    plutil -lint "$CONFIG"
    echo "EFI updated at $OC_ROOT (backup: $CONFIG.bak-$STAMP)."
else
    echo "== 6. EFI unchanged (pass --install-efi /Volumes/XXX when ready to update EFI) =="
fi

echo
echo "Done. Summary:"
echo "  - hidutil:      F1-F5 preserved; broken F6/F7 0xC00000035 mapping removed"
echo "  - helper:       $HELPER_PLIST (true root, socket /var/run/k3502za-backlight.sock)"
echo "  - app:          $DEST_APP (menu bar; grant Accessibility once in System Settings)"
echo "  - login agent:  $APP_PLIST"
echo "  - CLI:          kblctl status | on | off | level 0..3 (works without sudo via helper)"
