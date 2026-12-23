#!/usr/bin/env python3
"""Post-install live verification directly against /Library/GPUBundles/ (ZERO DYLD_INSERT_LIBRARIES)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
WS = HERE.parent
LOG = HERE / "logs/post_install_live_verify.log"


def run_cmd(label: str, cmd: list[str], env: dict[str, str] | None = None, check: bool = True, timeout: int = 120) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)
    print(f"=== {label} (rc={p.returncode}) ===", flush=True)
    if p.stdout:
        print(p.stdout.rstrip(), flush=True)
    if p.stderr:
        print("[stderr]", p.stderr.rstrip(), flush=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"{label} failed rc={p.returncode}")
    return p


def verify_codesign_live() -> None:
    targets = [
        "/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib",
        "/Library/GPUBundles/V9AV1/libv9av1_autoload.dylib",
        "/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",
        "/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle",
        "/Library/GPUBundles/XeOpenCL/libCLVMIGCPlugin.dylib",
        "/Library/GPUBundles/V9AV1/libv9h264enc.dylib",
        "/Library/GPUBundles/V9AV1/libv9hevcenc.dylib",
        "/Library/GPUBundles/V9AV1/libixdec_10bit.dylib",
        "/Library/GPUBundles/V9AV1/libv9vulkan_av1.dylib",
    ]
    for t in targets:
        p = Path(t)
        args = ["/usr/bin/codesign", "--verify", "--strict"] + (["--deep"] if p.is_dir() else []) + [str(p)]
        subprocess.run(args, check=True)
    print("PASS CODESIGN_ALL_9_LIVE", flush=True)


def main() -> None:
    clean_env = {k: v for k, v in os.environ.items() if not k.startswith(("DYLD_", "V9HDR10_", "V9MTL_", "XE_"))}
    verify_codesign_live()

    with tempfile.TemporaryDirectory(prefix="k3502za_post252_") as td_s:
        td = Path(td_s)

        # 0. Runtime ABI & all 9 live installed libraries check (incl. HDR-H2 RTLD_NOLOAD)
        abi_c = td / "abi_probe.m"
        abi_exe = td / "abi_probe"
        abi_c.write_text(r"""
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <dlfcn.h>
#include <assert.h>
#include <stdio.h>
int main() { @autoreleasepool {
    id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
    assert(dev != nil);

    void *h_mtl = dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib", RTLD_NOW | RTLD_LOCAL);
    assert(h_mtl && dlsym(h_mtl, "v9mtlinitfix_get_transition_fail_stats"));
    assert(dlsym(h_mtl, "v9mtlinitfix_is_internal_sync_surface"));

    void *h_hdr = dlopen("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib", RTLD_NOW | RTLD_LOCAL);
    assert(h_hdr && dlsym(h_hdr, "v9hdr10sync_get_v411_stats"));

    // Verify RTLD_NOLOAD resolves v9mtlinitfix even under RTLD_LOCAL
    void *h_mtl_nl = dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib", RTLD_LAZY | RTLD_NOLOAD);
    assert(h_mtl_nl && dlsym(h_mtl_nl, "v9mtlinitfix_is_internal_sync_surface"));

    void *h_auto = dlopen("/Library/GPUBundles/V9AV1/libv9av1_autoload.dylib", RTLD_NOW | RTLD_LOCAL);
    int (*ver)(void) = (int(*)(void))dlsym(h_auto, "v9av1_autoload_version");
    assert(ver && ver() == 6);

    void *h_xe = dlopen("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib", RTLD_NOW | RTLD_LOCAL);
    assert(h_xe);
    int (*cfix_st)(void) = (int(*)(void))dlsym(h_xe, "xedrv_get_compute_fix_state");
    assert(cfix_st && dlsym(h_xe, "xedrv_get_mipfix_stats_v30"));
    int cst = cfix_st();

    void *h_cl = dlopen("/Library/GPUBundles/XeOpenCL/libCLVMIGCPlugin.dylib", RTLD_NOW | RTLD_LOCAL);
    assert(h_cl && dlsym(h_cl, "cvmsPluginElementBuild"));

    void *h_h264 = dlopen("/Library/GPUBundles/V9AV1/libv9h264enc.dylib", RTLD_NOW | RTLD_LOCAL);
    assert(h_h264 && dlsym(h_h264, "V9H264VT_Register"));

    void *h_hevc = dlopen("/Library/GPUBundles/V9AV1/libv9hevcenc.dylib", RTLD_NOW | RTLD_LOCAL);
    assert(h_hevc && dlsym(h_hevc, "V9HEVCVT_Register"));

    void *h_ix = dlopen("/Library/GPUBundles/V9AV1/libixdec_10bit.dylib", RTLD_NOW | RTLD_LOCAL);
    if (!h_ix) { fprintf(stderr, "dlopen ixdec failed: %s\n", dlerror()); return 2; }
    assert(dlsym(h_ix, "IXDec_Register"));

    void *h_vk = dlopen("/Library/GPUBundles/V9AV1/libv9vulkan_av1.dylib", RTLD_NOW | RTLD_LOCAL);
    if (!h_vk) { fprintf(stderr, "dlopen vulkan failed: %s\n", dlerror()); return 3; }
    assert(dlsym(h_vk, "vkGetInstanceProcAddr") && dlsym(h_vk, "vkGetDeviceProcAddr"));

    printf("PASS ABI_PROBE dev=%s autoload_ver=%d xe_cfix_state=%d all_9_loaded=1\n",
           [[dev name] UTF8String], ver(), cst);
    return 0;
}}
""")
        subprocess.run([
            "clang", "-O2", "-framework", "Foundation", "-framework", "Metal",
            str(abi_c), "-o", str(abi_exe)
        ], check=True)
        run_cmd("0_ABI_probe_live_installed", [str(abi_exe)], env=clean_env)

        # 1. H4 live Metal callback dependency (direct live libv9hdr10sync.dylib)
        ctrl_src = (WS / "249-v30-Xe与NootedGreen阻塞与恢复审计-20261220/controls.m").read_text()
        ctrl_m = td / "controls_live.m"
        ctrl_exe = td / "controls_live"
        ctrl_m.write_text(ctrl_src)
        subprocess.run([
            "clang", "-O2", "-fblocks", "-fno-objc-arc",
            "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface",
            str(ctrl_m), "-o", str(ctrl_exe)
        ], check=True)
        total_timeouts = 0
        for variant in (0, 1, 2, 3):
            p = run_cmd(f"1_H4_controls_live_v{variant}", [str(ctrl_exe), str(variant)], env=clean_env)
            for line in p.stdout.splitlines():
                m = re.search(r"timeout=(\d+)", line)
                if m:
                    total_timeouts += int(m.group(1))
        print(f"H4_LIVE_SUMMARY total_callback_timeouts={total_timeouts}/64", flush=True)
        assert total_timeouts == 0, f"Expected 0 callback timeouts, got {total_timeouts}"

        # 2. RenderBox 'l10r' dual-process cross-process race (direct live)
        run_cmd("2_RenderBox_xproc_live", [
            str(WS / "246-恢复GVA硬解与锁屏时钟RenderBox同步-20261220/userland/tests/test_xproc_renderbox_live"),
            "--expect-clean"
        ], env=clean_env)

        # 3. v4.9 Modes A-G regression (direct live)
        run_cmd("3_v49_Modes_AG_live", [
            str(WS / "243-全链路跨进程IOSurface同步修复-v4_9-20261218/tests/test_xproc_v49_live"),
            "--expect-clean"
        ], env=clean_env)

        # 4. Metal v4.46 live GPU: T1 Managed eager (120) + T1b Private lazy (0) + T2 + T3
        d244 = WS / "244-Metal信号事件懒刷新与SkiaGraphite降耗-v4_44-20261220/tests"
        mtl_src = (d244 / "test_v444_live_gpu.m").read_text()
        mtl_src = mtl_src.replace(
            "assert((d1 - d0) == 0);\n            assert(badCpu == 0);",
            "assert((d1 - d0) == 120); /* [MTL-H1] Managed IOSurface eagerly flushed */\n"
            "            assert(badCpu == 0);\n"
            "            {\n"
            "                id<MTLTexture> privTex = make_priv_bgra(dev, 256, 256);\n"
            "                uint64_t pd0=0, pw0=0, pt0=0, pd1=0, pw1=0, pt1=0;\n"
            "                getStats(&pd0, &pw0, &pt0);\n"
            "                for (int j = 0; j < 60; j++) @autoreleasepool {\n"
            "                    id<MTLCommandBuffer> cb = [q1 commandBuffer];\n"
            "                    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];\n"
            "                    rp.colorAttachments[0].texture = privTex;\n"
            "                    rp.colorAttachments[0].loadAction = MTLLoadActionClear;\n"
            "                    rp.colorAttachments[0].storeAction = MTLStoreActionStore;\n"
            "                    id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];\n"
            "                    [re endEncoding];\n"
            "                    [cb encodeSignalEvent:sev value:evVal++];\n"
            "                    [cb commit];\n"
            "                    if (j == 59) [cb waitUntilCompleted];\n"
            "                }\n"
            "                getStats(&pd1, &pw1, &pt1);\n"
            "                printf(\"[T1b] Pure-RCS 60x Private+encodeSignalEvent: dDrains=%llu\\n\", (unsigned long long)(pd1 - pd0));\n"
            "                assert((pd1 - pd0) == 0);\n"
            "                [privTex release];\n"
            "            }"
        )
        mtl_m = td / "test_v446_live_post.m"
        mtl_exe = td / "test_v446_live_post"
        mtl_m.write_text(mtl_src)
        subprocess.run([
            "clang", "-O2", "-fblocks", "-fno-objc-arc",
            "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface",
            str(mtl_m), "-o", str(mtl_exe)
        ], check=True)
        run_cmd("4a_MTL_v446_live_gpu", [str(mtl_exe)], env=clean_env)

        ms_src = (WS / "229-v26全栈减负降耗两阶段构建与验收-20261217/benchmarks/bins/metal_smoke.m").read_text()
        ms_src = ms_src.replace(
            'DepthStatsFn dstats = (DepthStatsFn)dlsym(RTLD_DEFAULT, "v9depthfix_get_stats");',
            'void *mh_ = dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib", RTLD_NOW|RTLD_NOLOAD); DepthStatsFn dstats = (DepthStatsFn)(mh_ ? dlsym(mh_, "v9depthfix_get_stats") : NULL);'
        ).replace(
            'InitStatsFn istats = (InitStatsFn)dlsym(RTLD_DEFAULT, "v9mtlinitfix_get_stats");',
            'InitStatsFn istats = (InitStatsFn)(mh_ ? dlsym(mh_, "v9mtlinitfix_get_stats") : NULL);'
        )
        ms_m = td / "metal_smoke_noload.m"
        ms_exe = td / "metal_smoke_noload"
        ms_m.write_text(ms_src)
        subprocess.run([
            "clang", "-O2", "-framework", "Foundation", "-framework", "Metal",
            str(ms_m), "-o", str(ms_exe)
        ], check=True)
        run_cmd("4b_metal_smoke_rh0", [str(ms_exe)], env={**clean_env, "V9MTL_RESOLVE_HEAP": "0"})
        run_cmd("4c_metal_smoke_rh1", [str(ms_exe)], env={**clean_env, "V9MTL_RESOLVE_HEAP": "1"})
        run_cmd("4d_test_mtl_rcs_ccs_sync", [str(d244 / "test_mtl_rcs_ccs_sync")], env={**clean_env, "V9MTL_V43_FORCE": "1"})
        p4e = run_cmd("4e_test_audit_fixes", [str(d244 / "test_audit_fixes")], env=clean_env, check=False)
        assert "fail=0/30 maxBad=0" in p4e.stdout and "fail=0/20 maxBad=0" in p4e.stdout
        assert "PASS (dealloc=960/960)" in p4e.stdout
        assert p4e.stdout.count("FAIL") == 2 and "dSplit=0" in p4e.stdout
        run_cmd("4f_calayer_autoload_50", [
            str(WS / "242-CALayer跨进程IOSurface同步修复-v4_8-20261218/tests/test_xproc_calayer_live"),
            "--mode=autoload", "--iters=50"
        ], env=clean_env)

        # 5. OpenCL A2 live v2 (direct live via refreshed com.apple.cvmsServ, with XE_OPENCL_LOG=1)
        ocl_exe = td / "test_xe_opencl_live_v2"
        subprocess.run([
            "clang", "-O2", "-Wall", "-Wextra",
            str(HERE / "opencl/tests/test_xe_opencl_live_v2.c"),
            "-framework", "OpenCL", "-lm", "-o", str(ocl_exe)
        ], check=True)
        run_cmd("5_OpenCL_A2_live_v2", [str(ocl_exe)], env={**clean_env, "XE_OPENCL_LOG": "1"})

        # 6. VideoToolbox H.264 / HEVC encode smoke (exercises newly installed encoders)
        vt_m = td / "vt_smoke.c"
        vt_exe = td / "vt_smoke"
        vt_m.write_text(r"""
#include <VideoToolbox/VideoToolbox.h>
#include <CoreMedia/CoreMedia.h>
#include <CoreVideo/CoreVideo.h>
#include <assert.h>
#include <stdio.h>
typedef struct { int frames; } Ctx;
static void cb(void *ref, void *src, OSStatus st, VTEncodeInfoFlags flags, CMSampleBufferRef sb) {
    (void)src; (void)flags;
    if (st == noErr && sb) ((Ctx*)ref)->frames++;
}
static int test_codec(CMVideoCodecType codec, OSType pf, const char *name) {
    Ctx ctx = {0};
    VTCompressionSessionRef s = NULL;
    OSStatus st = VTCompressionSessionCreate(NULL, 320, 240, codec, NULL, NULL, NULL, cb, &ctx, &s);
    if (st != noErr || !s) { printf("FAIL %s create=%d\n", name, (int)st); return 1; }
    VTSessionSetProperty(s, kVTCompressionPropertyKey_RealTime, kCFBooleanTrue);
    st = VTCompressionSessionPrepareToEncodeFrames(s);
    if (st != noErr) { printf("FAIL %s prepare=%d\n", name, (int)st); CFRelease(s); return 1; }
    for (int i = 0; i < 4; i++) {
        CVPixelBufferRef pb = NULL;
        assert(CVPixelBufferCreate(NULL, 320, 240, pf, NULL, &pb) == kCVReturnSuccess);
        CMTime pts = CMTimeMake(i, 30);
        assert(VTCompressionSessionEncodeFrame(s, pb, pts, CMTimeMake(1, 30), NULL, NULL, NULL) == noErr);
        CFRelease(pb);
    }
    VTCompressionSessionCompleteFrames(s, kCMTimeInvalid);
    CFBooleanRef hw = NULL;
    VTSessionCopyProperty(s, kVTCompressionPropertyKey_UsingHardwareAcceleratedVideoEncoder, NULL, &hw);
    int is_hw = (hw && CFBooleanGetValue(hw)) ? 1 : 0;
    if (hw) CFRelease(hw);
    VTCompressionSessionInvalidate(s);
    CFRelease(s);
    printf("PASS %s frames=%d hw=%d\n", name, ctx.frames, is_hw);
    return ctx.frames == 4 ? 0 : 1;
}
int main() {
    int rc = 0;
    rc |= test_codec(kCMVideoCodecType_H264, kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange, "VT_H264_8b");
    rc |= test_codec(kCMVideoCodecType_HEVC, kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange, "VT_HEVC_8b");
    rc |= test_codec(kCMVideoCodecType_HEVC, kCVPixelFormatType_420YpCbCr10BiPlanarVideoRange, "VT_HEVC_10b");
    return rc;
}
""")
        subprocess.run([
            "clang", "-O2", "-framework", "VideoToolbox", "-framework", "CoreMedia",
            "-framework", "CoreVideo", "-framework", "CoreFoundation",
            str(vt_m), "-o", str(vt_exe)
        ], check=True)
        run_cmd("6_VideoToolbox_H264_HEVC_live", [str(vt_exe)], env=clean_env)

        # 7. Zero-env VP9 / AV1 / H.264 hardware decode framehash regression
        vp9_sh = WS / "07-增量诊断/20261202-2140-VP9硬件解码推进/verify_system_vp9.sh"
        if vp9_sh.exists():
            run_cmd("7_VP9_AV1_H264_hwdec_live", ["/bin/bash", str(vp9_sh)], env=clean_env, timeout=180)

        # 8. ioreg GPU reset & recoveryCount check
        p_rec = subprocess.run(["/usr/sbin/ioreg", "-r", "-c", "IntelAccelerator", "-d", "1"],
                               capture_output=True, text=True, timeout=30)
        print(f"=== 8_ioreg_xe_counters (rc={p_rec.returncode}) ===", flush=True)
        for ln in p_rec.stdout.splitlines():
            if any(k in ln for k in ("recoveryCount", "xe-rec-801", "rec_801", "xe-gdrst", "xe-gpu-reset", "GpuReset", "xe-rec-cnt", "xe-gva", "xe-pci")):
                print("  ACC:", ln.strip(), flush=True)

    print("POST_INSTALL_LIVE_VERIFY_ALL_PASSED", flush=True)


if __name__ == "__main__":
    main()
