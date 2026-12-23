#!/bin/bash
# Dead-man-switch root wrapper: temporarily toggles debug.xepm.* for at most 40s
# and UNCONDITIONALLY restores single_el=1, rcs_single_el=1, async_idle=1 on exit.
set -euo pipefail
DIR="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/225-双槽EL0EL1在线实测-20261217"
MODE="${1:-dual_el}"

restore() {
  /usr/sbin/sysctl -w debug.xepm.single_el=1 debug.xepm.rcs_single_el=1 debug.xepm.async_idle=1 > "$DIR/restore.log" 2>&1 || true
  rm -f "$DIR/state.active"
  echo "restored $(date -Iseconds)" > "$DIR/state.restored"
}
trap restore EXIT INT TERM HUP

rm -f "$DIR/state.active" "$DIR/state.stop" "$DIR/state.restored"

if [ "$MODE" = "dual_el" ]; then
  /usr/sbin/sysctl -w debug.xepm.rcs_single_el=0 debug.xepm.single_el=0 > "$DIR/enable.log" 2>&1
elif [ "$MODE" = "native_all" ]; then
  /usr/sbin/sysctl -w debug.xepm.rcs_single_el=0 debug.xepm.single_el=0 debug.xepm.async_idle=0 > "$DIR/enable.log" 2>&1
else
  echo "Unknown mode: $MODE" >&2
  exit 2
fi

echo "$MODE" > "$DIR/state.active"

# Wait up to 40s (200 * 0.2s) for bench_phase.py to signal stop OR abort on first reset
for _ in $(seq 1 200); do
  if [ -f "$DIR/state.stop" ]; then
    break
  fi
  sleep 0.2
done
