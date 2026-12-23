#!/bin/bash
# Let the invoking user open the sensor directly (to test the open driver without root).
# Temporary: the ACL is gone when the device re-enumerates or on reboot.
#   sudo scripts/dev-access.sh        grant
#   sudo scripts/dev-access.sh off    revoke
set -e
U=${SUDO_USER:?run with sudo}
node=$(lsusb -d 2808:a658 | awk '{printf "/dev/bus/usb/%s/%03d", $2, $4+0}')
if [ "$1" = off ]; then
  setfacl -x u:$U "$node"; echo "revoked $node"; exit
fi
setfacl -m u:$U:rw "$node"
echo "ok: $U can open $node"
