#!/bin/bash
# uninstall.sh — Remove FocalTech FT9366 macOS fingerprint integration.
#
# Usage:
#   sudo ./uninstall.sh                # remove CLI, PAM module, app, sudo_local entry (keeps templates)
#   sudo ./uninstall.sh --purge-data   # also delete enrolled fingerprint templates
set -euo pipefail

PURGE=0
[ "${1:-}" = "--purge-data" ] && PURGE=1

if [ "$(id -u)" -ne 0 ]; then
    echo "run as root: sudo $0" >&2
    exit 1
fi

REAL_USER="${SUDO_USER:-$(stat -f %Su /dev/console)}"
UID_NUM="$(id -u "$REAL_USER")"
HOME_DIR="$(dscl . -read "/Users/$REAL_USER" NFSHomeDirectory | awk '{print $2}')"

echo "== 1. remove sudo_local entry =="
if [ -f /etc/pam.d/sudo_local ] && grep -q "pam_ft9366.so" /etc/pam.d/sudo_local; then
    cp -p /etc/pam.d/sudo_local "/etc/pam.d/sudo_local.bak-uninstall-$(date +%Y%m%d-%H%M%S)"
    grep -v "pam_ft9366.so" /etc/pam.d/sudo_local > /etc/pam.d/sudo_local.tmp || true
    if [ -s /etc/pam.d/sudo_local.tmp ] && grep -qv '^[[:space:]]*#' /etc/pam.d/sudo_local.tmp; then
        mv /etc/pam.d/sudo_local.tmp /etc/pam.d/sudo_local
        chmod 644 /etc/pam.d/sudo_local
    else
        rm -f /etc/pam.d/sudo_local.tmp /etc/pam.d/sudo_local
    fi
    echo "removed pam_ft9366.so from /etc/pam.d/sudo_local"
fi

echo "== 2. stop & remove unlock app and login agent =="
sudo -H -u "$REAL_USER" osascript -e 'tell application id "org.local.asus.ft9366-unlock.app" to quit' 2>/dev/null || true
APP_PLIST="$HOME_DIR/Library/LaunchAgents/local.asus.ft9366-unlock-app.plist"
sudo -H -u "$REAL_USER" launchctl bootout "gui/$UID_NUM" "$APP_PLIST" 2>/dev/null || true
rm -f "$APP_PLIST"
rm -rf "$HOME_DIR/Applications/ASUS指纹解锁.app"

echo "== 3. remove CLI & PAM module =="
rm -f /usr/local/bin/ft9366ctl /usr/local/lib/pam/pam_ft9366.so

if [ "$PURGE" -eq 1 ]; then
    echo "== 4. purge enrolled templates =="
    rm -rf "$HOME_DIR/.local/share/asus-ft9366"
fi

echo "Uninstall complete."
