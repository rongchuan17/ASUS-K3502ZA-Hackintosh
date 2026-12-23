#!/bin/bash
# install.sh — Install FocalTech FT9366 (2808:a658) macOS fingerprint stack.
#
# Usage:
#   sudo ./install.sh                  # install ft9366ctl + pam_ft9366.so + ASUS指纹解锁.app
#   sudo ./install.sh --enable-sudo    # also enable sudo fingerprint auth in /etc/pam.d/sudo_local
#   sudo ./install.sh --force-app      # force overwrite ASUS指纹解锁.app even if unchanged
set -euo pipefail

BASE="$(cd "$(dirname "$0")" && pwd)"
APP_NAME="ASUS指纹解锁.app"
ENABLE_SUDO=0
FORCE_APP=0

while [ $# -gt 0 ]; do
    case "$1" in
        --enable-sudo) ENABLE_SUDO=1 ;;
        --force-app)   FORCE_APP=1 ;;
        -h|--help)
            echo "usage: sudo $0 [--enable-sudo] [--force-app]"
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
python3 "$BASE/build.py"
chown -R "$REAL_USER":staff "$BASE/build" 2>/dev/null || true

echo "== 2. install CLI & PAM module =="
mkdir -p /usr/local/bin /usr/local/lib/pam
install -m 755 -o root -g wheel "$BASE/build/ft9366ctl" /usr/local/bin/ft9366ctl
install -m 644 -o root -g wheel "$BASE/build/pam_ft9366.so" /usr/local/lib/pam/pam_ft9366.so

echo "== 3. install menu-bar app ($APP_NAME) & login LaunchAgent =="
USER_APPS="$HOME_DIR/Applications"
mkdir -p "$USER_APPS"
chown "$REAL_USER":staff "$USER_APPS"
DEST_APP="$USER_APPS/$APP_NAME"
SRC_APP="$BASE/build/$APP_NAME"
DEST_BIN="$DEST_APP/Contents/MacOS/ASUS指纹解锁"

NEED_COPY=1
if [ "$FORCE_APP" -eq 0 ] && [ -f "$DEST_BIN" ] && [ ! "$BASE/src/ft9366_unlock_app.m" -nt "$DEST_BIN" ] && [ ! "$BASE/src/ft9366_macos.c" -nt "$DEST_BIN" ]; then
    NEED_COPY=0
    echo "app already up-to-date; preserving bundle to keep TCC grant intact"
fi

if [ "$NEED_COPY" -eq 1 ]; then
    sudo -H -u "$REAL_USER" osascript -e 'tell application id "org.local.asus.ft9366-unlock.app" to quit' 2>/dev/null || true
    sleep 0.3
    rm -rf "$DEST_APP"
    cp -R "$SRC_APP" "$DEST_APP"
    chown -R "$REAL_USER":staff "$DEST_APP"
    codesign --verify --strict "$DEST_APP"
    echo "installed $DEST_APP"
fi

APP_PLIST="$HOME_DIR/Library/LaunchAgents/local.asus.ft9366-unlock-app.plist"
mkdir -p "$HOME_DIR/Library/LaunchAgents"
install -m 644 -o "$REAL_USER" -g staff \
    "$BASE/launchd/local.asus.ft9366-unlock-app.plist" \
    "$APP_PLIST"
sudo -H -u "$REAL_USER" launchctl bootout "gui/$UID_NUM" "$APP_PLIST" 2>/dev/null || true
sudo -H -u "$REAL_USER" launchctl bootstrap "gui/$UID_NUM" "$APP_PLIST"
sudo -H -u "$REAL_USER" open -g "$DEST_APP"

if [ "$ENABLE_SUDO" -eq 1 ]; then
    echo "== 4. enable sudo fingerprint auth (/etc/pam.d/sudo_local) =="
    PAM_LINE="auth       sufficient     /usr/local/lib/pam/pam_ft9366.so"
    if [ -f /etc/pam.d/sudo_local ]; then
        cp -p /etc/pam.d/sudo_local "/etc/pam.d/sudo_local.bak-$(date +%Y%m%d-%H%M%S)"
        if grep -q "pam_ft9366.so" /etc/pam.d/sudo_local; then
            echo "/etc/pam.d/sudo_local already contains pam_ft9366.so"
        else
            {
                echo "$PAM_LINE"
                cat /etc/pam.d/sudo_local
            } > /etc/pam.d/sudo_local.tmp
            mv /etc/pam.d/sudo_local.tmp /etc/pam.d/sudo_local
            chmod 644 /etc/pam.d/sudo_local
            echo "prepended pam_ft9366.so to /etc/pam.d/sudo_local"
        fi
    else
        cat > /etc/pam.d/sudo_local <<EOF
# sudo_local: local config file which survives macOS updates
$PAM_LINE
EOF
        chmod 644 /etc/pam.d/sudo_local
        echo "created /etc/pam.d/sudo_local with pam_ft9366.so"
    fi
else
    echo "== 4. sudo PAM not enabled yet (pass --enable-sudo to enable) =="
fi

echo
echo "Done. Summary:"
echo "  - CLI:          /usr/local/bin/ft9366ctl (enroll / verify / list / delete / probe)"
echo "  - PAM module:   /usr/local/lib/pam/pam_ft9366.so"
echo "  - Unlock app:   $DEST_APP (menu bar)"
echo "  - Login agent:  $APP_PLIST"
