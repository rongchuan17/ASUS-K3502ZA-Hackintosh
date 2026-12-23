#!/usr/bin/env python3
"""Live GPU & host-trust verification of v30-audit-fix candidates (isolated via DYLD_INSERT_LIBRARIES).

Does NOT modify /Library/GPUBundles, EFI, boot-args, or any archived directory.
Tests:
  1. H4 live Metal callback dependency (249/controls.m adapted to load isolated v4.11 via DYLD_INSERT_LIBRARIES)
  2. H1/H2/H3/H4 RenderBox 'l10r' dual-process race (246/userland/tests/test_xproc_renderbox_live --expect-clean)
  3. v4.9 Modes A-G regression suite under isolated v4.11 (243/.../test_xproc_v49_live --expect-clean)
  4. M1/v4.44 live Metal regression (test_v444_live_gpu under isolated libv9mtlinitfix.dylib)
  5. X3 live Metal unretained-reference CB pattern lifetime check
  6. A2 strengthened OpenCL live test (256 non-fixed-point seeds, full 4 MB readback, CPU fmaf compare)
  7. A1 host-level verify_files_v31.py source + live signature checks
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
WORK_DIR = TESTS_DIR.parent
WS_DIR = WORK_DIR.parent


def run_cmd(label: str, cmd: list[str], env: dict[str, str] | None = None, check: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
    print(f"=== {label} (rc={p.returncode}) ===")
    if p.stdout:
        print(p.stdout.rstrip())
    if p.stderr:
        print("[stderr]", p.stderr.rstrip())
    if check and p.returncode != 0:
        raise RuntimeError(f"{label} failed rc={p.returncode}")
    return p


def main() -> None:
    hdr_cand = str((WORK_DIR / "hdr10sync/libv9hdr10sync.dylib").resolve())
    mtl_cand = str((WORK_DIR / "mtlinitfix/libv9mtlinitfix.dylib").resolve())
    env_hdr = {**os.environ, "V9HDR10_SYNC_DISABLE": "1", "V9HDR10_V410_FORCE": "1", "V9HDR10_V49_FORCE": "1",
               "V9HDR10_SYNC_FORCE": "1", "DYLD_INSERT_LIBRARIES": hdr_cand}
    env_mtl = {**os.environ, "V9MTL_INITFIX_DISABLE": "1", "V9MTL_V444_FORCE": "1",
               "V9MTL_V411_FORCE": "1", "DYLD_INSERT_LIBRARIES": mtl_cand}

    with tempfile.TemporaryDirectory(prefix="k3502za_livev_") as td_s:
        td = Path(td_s)

        # 1. H4 live Metal callback dependency (variants 0..3 x modes 0..3 = 64 commands)
        ctrl_src = (WS_DIR / "249-v30-Xe与NootedGreen阻塞与恢复审计-20261220/controls.m").read_text()
        ctrl_src = ctrl_src.replace(
            'dlopen("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib",RTLD_NOW|RTLD_NOLOAD)',
            f'dlopen("{hdr_cand}",RTLD_NOW|RTLD_NOLOAD)'
        )
        ctrl_m = td / "controls_v411.m"
        ctrl_exe = td / "controls_v411"
        ctrl_m.write_text(ctrl_src)
        subprocess.run([
            "clang", "-O2", "-fblocks", "-fno-objc-arc",
            "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface",
            str(ctrl_m), "-o", str(ctrl_exe)
        ], check=True)
        total_timeouts = 0
        for variant in (0, 1, 2, 3):
            p = run_cmd(f"H4_controls_v411_variant{variant}", [str(ctrl_exe), str(variant)], env=env_hdr)
            for line in p.stdout.splitlines():
                m = re.search(r"timeout=(\d+)", line)
                if m:
                    total_timeouts += int(m.group(1))
        print(f"H4_SUMMARY total_callback_timeouts={total_timeouts}/64")
        assert total_timeouts == 0, f"Expected 0 callback timeouts, got {total_timeouts}"

        # 2. RenderBox 'l10r' dual-process cross-process race under isolated v4.11
        rb_test = WS_DIR / "246-恢复GVA硬解与锁屏时钟RenderBox同步-20261220/userland/tests/test_xproc_renderbox_live"
        run_cmd("RenderBox_xproc_v411", [str(rb_test), "--expect-clean"], env=env_hdr)

        # 3. Full v4.9 regression suite (Modes A-G) under isolated v4.11
        v49_test = WS_DIR / "243-全链路跨进程IOSurface同步修复-v4_9-20261218/tests/test_xproc_v49_live"
        run_cmd("v49_Modes_AG_v411", [str(v49_test), "--expect-clean"], env=env_hdr)

        # 4. Metal lazy-sync live GPU suite under isolated libv9mtlinitfix
        mtl_test = WS_DIR / "244-Metal信号事件懒刷新与SkiaGraphite降耗-v4_44-20261220/tests/test_v444_live_gpu"
        run_cmd("MTL_v445_live_gpu", [str(mtl_test)], env=env_mtl)

        # 5. X3 live Metal unretained-reference CB pattern lifetime check
        xe_text = (WORK_DIR / "xedrv/source/libxedrv_v29.m").read_text()
        x3_pat = xe_text[xe_text.index("#define XE_PAT_LEN 65536"):xe_text.index("// Exact IGBL::shouldUse2DBlit")]
        x3_m = td / "x3_live.m"
        x3_exe = td / "x3_live"
        x3_m.write_text(r"""
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#import <objc/message.h>
#import <os/lock.h>
#include <assert.h>
#include <stdio.h>
#define LOG(...) do{}while(0)
static int g_xe_verbose = 0;
""" + x3_pat + r"""
static __weak id g_first_pat = nil;
static uint64_t g_copies = 0;
static void spy_b2b(id enc, SEL c, id src, NSUInteger so, id dst, NSUInteger dof, NSUInteger n) {
    (void)enc; (void)c; (void)so; (void)dst; (void)dof; (void)n;
    g_copies++;
    if (g_copies == 1) g_first_pat = src;
}
int main() { @autoreleasepool {
    id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
    assert(dev != nil);
    id<MTLCommandQueue> q = [dev newCommandQueue];
    g_igblit = NSClassFromString(@"MTLIGAccelBlitCommandEncoder");
    g_sel_copyB2B = @selector(copyFromBuffer:sourceOffset:toBuffer:destinationOffset:size:);
    g_sel_commandBuffer = @selector(commandBuffer);
    g_sel_retainedReferences = @selector(retainedReferences);
    g_b2b = (IMP)spy_b2b;
    id<MTLBuffer> dst = [dev newBufferWithLength:1024 options:MTLResourceStorageModeShared];
    id<MTLCommandBuffer> cb = [q commandBufferWithUnretainedReferences];
    id<MTLBlitCommandEncoder> enc = [cb blitCommandEncoder];
    for (uint32_t v = 1; v <= 32; v++) @autoreleasepool { assert(xe_fill_as_copy(enc, dst, NSMakeRange(0, 1024), v)); }
    @autoreleasepool { assert(xe_fill_as_copy(enc, dst, NSMakeRange(0, 1024), 33)); }
    @autoreleasepool { assert(xe_fill_as_copy(enc, dst, NSMakeRange(0, 1024), 33)); }
    assert(g_first_pat != nil);
    [enc endEncoding];
    assert(g_first_pat != nil);
    assert(g_stat_unretained_pat_handlers == 1);
    printf("PASS X3_LIVE_METAL first_alive=1 handlers=%llu retained=%llu evicts=%llu\n",
           (unsigned long long)g_stat_unretained_pat_handlers,
           (unsigned long long)g_stat_unretained_pat_retained,
           (unsigned long long)g_stat_pat_evicts);
    [dst release]; [q release]; [dev release];
}}
""")
        subprocess.run([
            "clang", "-O2", "-fblocks", "-fno-objc-arc", "-fobjc-weak",
            "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface", "-framework", "CoreFoundation",
            str(x3_m), "-o", str(x3_exe)
        ], check=True)
        run_cmd("X3_live_Metal_unretained", [str(x3_exe)])

        # 6. A2 strengthened OpenCL live test
        ocl_exe = td / "test_xe_opencl_live_v2"
        subprocess.run([
            "clang", "-O2", "-Wall", "-Wextra",
            str(WORK_DIR / "opencl/tests/test_xe_opencl_live_v2.c"),
            "-framework", "OpenCL", "-lm", "-o", str(ocl_exe)
        ], check=True)
        run_cmd("A2_OpenCL_live_v2", [str(ocl_exe)])

        # 7. A1 host-level verify_files_v31.py source + live
        run_cmd("A1_verify_source", ["python3", str(WORK_DIR / "tools/verify_files_v31.py"), "source"], check=False)
        run_cmd("A1_verify_live", ["python3", str(WORK_DIR / "tools/verify_files_v31.py"), "live"], check=False)

    print("ALL LIVE GPU VERIFICATION CHECKS COMPLETED!")


if __name__ == "__main__":
    main()
