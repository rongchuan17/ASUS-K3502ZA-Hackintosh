#!/bin/bash
# Qualification only. This launcher never sleeps/reboots or enables tracing.
set -eu
if [ "$(uname -s)" != Linux ]; then echo 'Run this on ASUS SystemRescue Linux.' >&2; exit 1; fi
if [ "$(id -u)" -ne 0 ]; then echo 'Use: sudo bash run.sh' >&2; exit 1; fi
BASE="$(cd -- "$(dirname -- "$0")" && pwd -P)"
STAMP="qualify-$(date -u +%Y%m%d-%H%M%SZ)"
mkdir -p "$BASE/results"
OUT="$BASE/results/$STAMP"
bash "$BASE/asus-ec-trace-qualify.sh" "$OUT"
# Keep results on the same persistent USB partition as this kit.
tar -czf "$OUT.tar.gz" -C "$BASE/results" "$STAMP"
echo
echo "DONE: $OUT.tar.gz"
echo 'No sleep, reboot, EC access, module loading or tracing activation was performed.'
echo 'Return this archive, or return to macOS so it can be read from this USB.'
