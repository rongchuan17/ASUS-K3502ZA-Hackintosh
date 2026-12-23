#!/bin/bash
set -euo pipefail
WS="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122"
WDIR="$WS/243-全链路跨进程IOSurface同步修复-v4_9-20261218"
CAND="$WDIR/build/libv9hdr10sync.dylib"
LIVE_TEST="$WDIR/tests/test_xproc_v49_live"
CALAYER_TEST="$WS/242-CALayer跨进程IOSurface同步修复-v4_8-20261218/tests/test_xproc_calayer_live"
SYPHON_TEST="$WS/07-增量诊断/20261209-2229-同步跟踪生命周期修复-v4_3与v4_2/test_hdr10_xq_syphon"
HDR10_TEST="$WS/07-增量诊断/20261201-爆米花斜切与BCS复位修复/diag_cross_queue_race"

echo "============================================================"
echo "1. BASELINE A (Current Installed v4.8, natural load)"
echo "============================================================"
"$LIVE_TEST"

echo ""
echo "============================================================"
echo "2. CANDIDATE B (Isolated v4.9 via DYLD_INSERT_LIBRARIES + V9HDR10_V49_FORCE=1)"
echo "============================================================"
DYLD_INSERT_LIBRARIES="$CAND" V9HDR10_SYNC_DISABLE=1 V9HDR10_V49_FORCE=1 "$LIVE_TEST" --expect-clean

echo ""
echo "============================================================"
echo "3. COMPOSITOR EXCLUSION CHECK (V9HDR10_TEST_COMPOSITOR=1)"
echo "============================================================"
DYLD_INSERT_LIBRARIES="$CAND" V9HDR10_SYNC_DISABLE=1 V9HDR10_V49_FORCE=1 V9HDR10_TEST_COMPOSITOR=1 "$LIVE_TEST" --check-compositor

echo ""
echo "============================================================"
echo "4. REGRESSION: Codex/SkiaGraphite CALayer 100-frame live A/B (v4.8 suite under v4.9)"
echo "============================================================"
DYLD_INSERT_LIBRARIES="$CAND" V9HDR10_SYNC_DISABLE=1 V9HDR10_V49_FORCE=1 "$CALAYER_TEST"

echo ""
echo "============================================================"
echo "5. REGRESSION: test_hdr10_xq_syphon 8/8 under v4.9"
echo "============================================================"
DYLD_INSERT_LIBRARIES="$CAND" V9HDR10_SYNC_DISABLE=1 V9HDR10_V49_FORCE=1 "$SYPHON_TEST"

echo ""
echo "============================================================"
echo "6. REGRESSION: diag_cross_queue_race HDR10 30 frames under v4.9"
echo "============================================================"
DYLD_INSERT_LIBRARIES="$CAND" V9HDR10_SYNC_DISABLE=1 V9HDR10_V49_FORCE=1 "$HDR10_TEST"

echo ""
echo "ALL_LIVE_AB_AND_REGRESSIONS_COMPLETE"
