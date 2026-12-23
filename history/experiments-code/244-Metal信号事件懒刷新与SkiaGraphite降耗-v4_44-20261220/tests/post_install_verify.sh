#!/bin/zsh
set -euo pipefail
WS="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122"
DIR="$WS/244-Metal信号事件懒刷新与SkiaGraphite降耗-v4_44-20261220"

echo "=== 1. Native autoload test_v444_live_gpu ==="
"$DIR/tests/test_v444_live_gpu"

echo "=== 2. Native autoload test_mtl_rcs_ccs_sync (20/20) ==="
"$DIR/tests/test_mtl_rcs_ccs_sync"

echo "=== 3. Native autoload test_audit_fixes (14/14) ==="
"$DIR/tests/test_audit_fixes"

echo "=== 4. Native autoload joint v4.44 + v4.8 test_xproc_calayer_live ==="
"$WS/242-CALayer跨进程IOSurface同步修复-v4_8-20261218/tests/test_xproc_calayer_live" --mode=autoload --iters=50

echo "=== 5. Check IntelAccelerator recoveryCount ==="
ioreg -r -c IntelAccelerator -d 1 | grep -oE '"recoveryCount"=[0-9]+' | head -n 1

echo "=== POST-INSTALL NATIVE VERIFY ALL PASS ==="
