#!/bin/bash
set -euo pipefail
WS="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122"
WORK="$WS/246-恢复GVA硬解与锁屏时钟RenderBox同步-20261220"
SCRATCH="/Users/a123456/.gemini/antigravity/brain/58033287-2f16-4f31-8c26-771d2480d031/scratch"

echo "=== 0. Boot & Installed File Verification ==="
uptime
sysctl -n kern.bootsessionuuid
shasum -a 256 /Library/GPUBundles/V9AV1/libv9hdr10sync.dylib /Library/GPUBundles/V9AV1/libv9av1_autoload.dylib
codesign --verify --strict /Library/GPUBundles/V9AV1/libv9hdr10sync.dylib /Library/GPUBundles/V9AV1/libv9av1_autoload.dylib
echo "codesign OK"

echo ""
echo "=== 1. Kernel IORegistry & Sysctl Health ==="
ioreg -rd1 -c IOResources | grep -E "asus-gva-pci-read32-fix|asus-orphan-cap-state|asus-bcs-wake-source-build|asus-ui-timeout-build" || true
ioreg -rn IntelAccelerator | grep -E "recoveryCount|orphanedReusableSysMemoryBytes|inUseSysMemoryBytes|IOClass" | head -n 12 || true
sysctl debug.xepm.rec_801_seen debug.xepm.csb_sem_fix_abort debug.xepm.hwp_syncs 2>/dev/null || true

echo ""
echo "=== 2. IGAccelDevice get_hw_caps (buf[8] must be 0x9a498086) ==="
"$SCRATCH/probe_va_ctx"

echo ""
echo "=== 3. Strict Hardware Video Decode (HEVC & H.264) + 4K 10-bit Aerial Lockscreen .mov ==="
"$WS/07-增量诊断/20261210-143225-显卡与系统多维度复审/isolated-fixes/verify_strict_hardware_video" hevc
"$WS/07-增量诊断/20261210-143225-显卡与系统多维度复审/isolated-fixes/verify_strict_hardware_video" h264
"$WS/07-增量诊断/20261128-1610-开启H264与HEVC硬解-ngreengva/vt_hwdecode_test"
"$SCRATCH/probe_tahoe_mov"

echo ""
echo "=== 4. Live loginwindow Loaded GPU/V9AV1 Dylibs ==="
LW_PID=$(pgrep -x loginwindow | head -n 1)
echo "loginwindow PID=$LW_PID"
lsof -p "$LW_PID" 2>/dev/null | grep -E "GPUBundles|V9AV1|xedrv" | awk '{print $NF}' | sort -u

echo ""
echo "=== 5. Natural-Load Userland Verification (NO DYLD_INSERT_LIBRARIES) ==="
"$WORK/userland/tests/test_renderbox_clock_live"
"$WORK/userland/tests/test_xproc_renderbox_live" --expect-clean
"$WS/243-全链路跨进程IOSurface同步修复-v4_9-20261218/tests/test_xproc_v49_live" --expect-clean

echo ""
echo "=== 6. Post-Boot Unified Log Check (v9hdr10sync loginwindow + GVA errors) ==="
/usr/bin/log show --style syslog --last 10m --predicate '(subsystem == "org.local.asus.v9hdr10sync") OR (eventMessage CONTAINS[c] "GVA ERROR")' 2>&1 | tail -n 40

echo ""
echo "=== 7. Post-Test GPU Health ==="
ioreg -rn IntelAccelerator | grep -E "recoveryCount|orphanedReusableSysMemoryBytes" | head -n 6 || true
sysctl debug.xepm.rec_801_seen debug.xepm.csb_sem_fix_abort 2>/dev/null || true
