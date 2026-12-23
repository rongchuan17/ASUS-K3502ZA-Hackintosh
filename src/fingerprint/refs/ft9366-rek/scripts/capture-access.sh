#!/bin/bash
# Give the invoking user read access to USB bus 3 traffic (fingerprint bridge lives there).
# Temporary: /dev/usbmon3 ACL is gone after reboot. `sudo capture-access.sh off` to revoke now.
set -e
U=${SUDO_USER:?run with sudo}
if [ "$1" = off ]; then
  setfacl -x u:$U /dev/usbmon3 /usr/bin/dumpcap 2>/dev/null || true
  echo "revoked"; exit
fi
modprobe usbmon
setfacl -m u:$U:r /dev/usbmon3
setfacl -m u:$U:rx /usr/bin/dumpcap
echo "ok: $U can capture usbmon3 until reboot"
