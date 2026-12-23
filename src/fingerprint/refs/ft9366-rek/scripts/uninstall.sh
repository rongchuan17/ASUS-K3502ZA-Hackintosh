#!/bin/bash
# Undo: restore Fedora's libfprint
set -e
dnf versionlock delete libfprint || true
rm -f /etc/udev/rules.d/80-focaltech-fix.rules /usr/lib64/libfprint-2.so.2.0.0.fedora-backup
rm -rf /var/lib/focaltech-fp
dnf reinstall -y libfprint
ldconfig
udevadm control --reload-rules
systemctl restart fprintd
