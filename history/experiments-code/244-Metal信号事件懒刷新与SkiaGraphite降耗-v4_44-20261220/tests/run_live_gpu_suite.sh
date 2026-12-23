#!/bin/zsh
set -euo pipefail
DIR="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/244-Metal信号事件懒刷新与SkiaGraphite降耗-v4_44-20261220"
DYLIB="$DIR/libv9mtlinitfix.dylib"

echo "=== 0. Codesign verify ==="
codesign --verify --strict --verbose=2 "$DYLIB"

echo "=== 1. test_v444_live_gpu (v4.44 active, v4.43 disabled) ==="
V9MTL_INITFIX_DISABLE=1 V9MTL_V444_FORCE=1 DYLD_INSERT_LIBRARIES="$DYLIB" "$DIR/tests/test_v444_live_gpu"

echo "=== 2. metal_smoke (RESOLVE_HEAP=0 and RESOLVE_HEAP=1) ==="
V9MTL_INITFIX_DISABLE=1 V9MTL_V444_FORCE=1 V9MTL_RESOLVE_HEAP=0 DYLD_INSERT_LIBRARIES="$DYLIB" "$DIR/tests/metal_smoke"
V9MTL_INITFIX_DISABLE=1 V9MTL_V444_FORCE=1 V9MTL_RESOLVE_HEAP=1 DYLD_INSERT_LIBRARIES="$DYLIB" "$DIR/tests/metal_smoke"

echo "=== 3. test_mtl_rcs_ccs_sync (all 19 cases) ==="
V9MTL_INITFIX_DISABLE=1 V9MTL_V444_FORCE=1 V9MTL_V43_FORCE=1 DYLD_INSERT_LIBRARIES="$DYLIB" "$DIR/tests/test_mtl_rcs_ccs_sync"

echo "=== 4. test_audit_fixes (P0-1 / P1-1 / P1-2a-d / P1-4) ==="
V9MTL_INITFIX_DISABLE=1 V9MTL_V444_FORCE=1 DYLD_INSERT_LIBRARIES="$DYLIB" "$DIR/tests/test_audit_fixes"

echo "=== ALL LIVE GPU TESTS COMPLETED ==="
