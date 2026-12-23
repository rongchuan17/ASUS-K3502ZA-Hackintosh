#!/bin/bash
# Record one scenario: raw USB (pcapng) + the blob's own debug log from fprintd, same time window.
#   scripts/capture.sh <label> <seconds> [command...]
#   e.g. scripts/capture.sh verify-ok 20 fprintd-verify
# Output: captures/<n>-<label>.pcapng  captures/<n>-<label>.blob.log
set -e
cd "$(dirname "$0")/.."
label=${1:?label}; secs=${2:?seconds}; shift 2
dev=$(lsusb -d 2808:a658 | awk '{print $4+0}')
n=$(printf '%02d' $(( $(ls captures/*.pcapng 2>/dev/null | wc -l) + 1 )))
out=captures/$n-$label
since=$(date '+%Y-%m-%d %H:%M:%S')
echo "capturing bus 3 dev $dev for ${secs}s -> $out"
dumpcap -q -i usbmon3 -a duration:$secs -w $out.raw.pcapng 2>/dev/null &
cap=$!
sleep 1
[ $# -gt 0 ] && { timeout $((secs - 2)) "$@" || true; }
wait $cap
tshark -r $out.raw.pcapng -Y "usb.device_address == $dev" -w $out.pcapng && rm $out.raw.pcapng
journalctl -u fprintd --since "$since" --no-pager -o short-precise > $out.blob.log
echo "$(tshark -r $out.pcapng | wc -l) packets, $(grep -c focaltech $out.blob.log || true) blob log lines"
