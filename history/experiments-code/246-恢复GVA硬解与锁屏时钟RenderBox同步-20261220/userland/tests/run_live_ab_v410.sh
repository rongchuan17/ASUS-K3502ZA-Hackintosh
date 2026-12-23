#!/bin/bash
set -euo pipefail
WS="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122"
WORK="$WS/246-恢复GVA硬解与锁屏时钟RenderBox同步-20261220/userland"
CAND="$WORK/build/libv9hdr10sync.dylib"
V49_TEST="$WS/243-全链路跨进程IOSurface同步修复-v4_9-20261218/tests/test_xproc_v49_live"

echo "=== 1. Real LUI2BigTimeViewController (Liquid Glass Clock RenderBox 'l10r') A/B ==="
echo "-- Baseline (live v4.9):"
"$WORK/tests/test_renderbox_clock_live"
echo "-- Candidate (isolated v4.10):"
V9HDR10_SYNC_DISABLE=1 V9HDR10_V410_FORCE=1 DYLD_INSERT_LIBRARIES="$CAND" "$WORK/tests/test_renderbox_clock_live"
echo "-- Candidate with V9RENDERBOX_SYNC_DISABLE=1 kill-switch:"
V9HDR10_SYNC_DISABLE=1 V9HDR10_V410_FORCE=1 V9RENDERBOX_SYNC_DISABLE=1 DYLD_INSERT_LIBRARIES="$CAND" "$WORK/tests/test_renderbox_clock_live"

echo ""
echo "=== 2. Live Dual-Process RenderBox 'l10r' Cross-Process Race A/B ==="
echo "-- Baseline (live v4.9):"
"$WORK/tests/test_xproc_renderbox_live"
echo "-- Candidate (isolated v4.10 --expect-clean):"
V9HDR10_SYNC_DISABLE=1 V9HDR10_V410_FORCE=1 DYLD_INSERT_LIBRARIES="$CAND" "$WORK/tests/test_xproc_renderbox_live" --expect-clean

echo ""
echo "=== 3. Full v4.9 Regression Suite (Modes A-G) under isolated v4.10 ==="
V9HDR10_SYNC_DISABLE=1 V9HDR10_V410_FORCE=1 DYLD_INSERT_LIBRARIES="$CAND" "$V49_TEST" --expect-clean

echo ""
echo "=== 4. GPU Health Telemetry ==="
sysctl debug.xepm.rec_801_seen debug.xepm.csb_sem_fix_abort 2>/dev/null || true
