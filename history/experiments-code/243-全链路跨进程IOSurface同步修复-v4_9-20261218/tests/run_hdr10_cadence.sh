#!/bin/bash
set -euo pipefail
WS="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122"
WDIR="$WS/243-全链路跨进程IOSurface同步修复-v4_9-20261218"
CAND="$WDIR/build/libv9hdr10sync.dylib"
HDR10_TEST="$WS/07-增量诊断/20261201-爆米花斜切与BCS复位修复/diag_cross_queue_race"
CADENCE="$WS/07-增量诊断/20261213-v9aw-全栈系统性修复/diag-d1-cadence-v3/cadence_probe_v3"

echo "=== 1. HDR10 diag_cross_queue_race under candidate v4.9 ==="
DYLD_INSERT_LIBRARIES="$CAND" V9HDR10_SYNC_DISABLE=1 V9HDR10_V49_FORCE=1 "$HDR10_TEST"

echo ""
echo "=== 2. 120Hz CAMetalLayer cadence A (installed v4.8, 3s) ==="
"$CADENCE" --seconds 3 --mode 0 || true

echo ""
echo "=== 3. 120Hz CAMetalLayer cadence B (candidate v4.9, 3s) ==="
DYLD_INSERT_LIBRARIES="$CAND" V9HDR10_SYNC_DISABLE=1 V9HDR10_V49_FORCE=1 "$CADENCE" --seconds 3 --mode 0 || true

echo ""
echo "=== 4. GPU Health Check ==="
sysctl debug.xepm.rec_801_seen debug.xepm.csb_sem_fix_abort debug.xepm.gt_busy_pct debug.xepm.gt_cur_floor_mhz
ls -lt /Library/Logs/DiagnosticReports/*.gpuRestart 2>/dev/null | head -n 5
