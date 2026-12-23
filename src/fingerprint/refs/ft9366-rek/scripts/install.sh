#!/bin/bash
# FocalTech 2808:a658 fingerprint driver (FocalTech's own Fedora build, 1.94.4+tod1, 2024-06-27)
set -e
cd "$(dirname "$0")"
LIB=/usr/lib64/libfprint-2.so.2.0.0
BAK=/var/lib/focaltech-fp/libfprint-2.so.2.0.0.fedora   # outside lib dirs so ldconfig ignores it

# 1. backup the Fedora library (only once); also migrate an old in-lib64 backup
mkdir -p /var/lib/focaltech-fp
[ -f "$LIB.fedora-backup" ] && mv "$LIB.fedora-backup" "$BAK"
[ -f "$BAK" ] || cp -a "$LIB" "$BAK"

# 2. install FocalTech driver
install -m 755 ../blob/fedora-rpm/libfprint-2.so.2.0.0 "$LIB"
ln -sf libfprint-2.so.2.0.0 /usr/lib64/libfprint-2.so.2
restorecon -v "$LIB" || true
ldconfig

# 3. stop dnf from overwriting it on updates
dnf versionlock add libfprint || true

# 4. keep the sensor awake (no USB autosuspend)
cat > /etc/udev/rules.d/80-focaltech-fix.rules <<'R'
ACTION=="add|change", SUBSYSTEM=="usb", ATTR{idVendor}=="2808", ATTR{idProduct}=="a658", ATTR{power/control}="on"
R
udevadm control --reload-rules && udevadm trigger --action=add --attr-match=idVendor=2808

systemctl restart fprintd
echo "Now: $(readlink /usr/lib64/libfprint-2.so.2)  |  run: fprintd-enroll"
