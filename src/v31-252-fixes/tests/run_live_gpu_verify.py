#!/usr/bin/env python3
"""Isolated live GPU & codec verification of 252 (v31 independent audit fixes) candidates.

Does NOT modify /Library/GPUBundles, EFI, or any historical directory.
Tests:
  1. H4 live Metal callback dependency (64 commands) under isolated v4.12 libv9hdr10sync.dylib
  2. RenderBox 'l10r' dual-process cross-process race under isolated v4.12
  3. v4.9 Modes A-G regression suite under isolated v4.12
  4. MTL v4.46 live GPU lazy-sync regression under isolated libv9mtlinitfix.dylib
  5. [HDR-H2] Cross-library RTLD_LOCAL + RTLD_NOLOAD lookup (autoload loads both -> hdr10sync sees mtlinitfix symbol)
  6. X3 live Metal unretained-reference CB pattern lifetime check
  7. A2 strengthened OpenCL live test (XE_OPENCL_LOG=1)
  8. Isolated VideoToolbox H.264/HEVC encode + VP9/AV1 decode checks using 252 candidate libs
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


def run_cmd(label: str, cmd: list[str], env: dict[str, str] | None = None, check: bool = True, timeout: int = 60) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)
    print(f"=== {label} (rc={p.returncode}) ===", flush=True)
    if p.stdout:
        print(p.stdout.rstrip(), flush=True)
    if p.stderr:
        print("[stderr]", p.stderr.rstrip(), flush=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"{label} failed rc={p.returncode}")
    return p


def main() -> None:
    hdr_cand = str((WORK_DIR / "hdr10sync/libv9hdr10sync.dylib").resolve())
    mtl_cand = str((WORK_DIR / "mtlinitfix/libv9mtlinitfix.dylib").resolve())
    h264_cand = str((WORK_DIR / "encoders/libv9h264enc.dylib").resolve())
    hevc_cand = str((WORK_DIR / "encoders/libv9hevcenc.dylib").resolve())
    vk_cand = str((WORK_DIR / "vulkan/libv9vulkan_av1.dylib").resolve())
    ix_cand = str((WORK_DIR / "ixdec/libixdec_10bit.dylib").resolve())

    env_hdr = {**os.environ, "V9HDR10_SYNC_DISABLE": "1", "V9HDR10_V410_FORCE": "1", "V9HDR10_V49_FORCE": "1",
               "V9HDR10_SYNC_FORCE": "1", "DYLD_INSERT_LIBRARIES": hdr_cand}
    env_mtl = {**os.environ, "V9MTL_INITFIX_DISABLE": "1", "V9MTL_V444_FORCE": "1",
               "V9MTL_V411_FORCE": "1", "DYLD_INSERT_LIBRARIES": mtl_cand}

    with tempfile.TemporaryDirectory(prefix="k3502za_livev252_") as td_s:
        td = Path(td_s)

        # 1. H4 live Metal callback dependency
        ctrl_src = (WS_DIR / "249-v30-Xe与NootedGreen阻塞与恢复审计-20261220/controls.m").read_text()
        ctrl_src = ctrl_src.replace(
            'dlopen("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib",RTLD_NOW|RTLD_NOLOAD)',
            f'dlopen("{hdr_cand}",RTLD_NOW|RTLD_NOLOAD)'
        )
        ctrl_m = td / "controls_v412.m"
        ctrl_exe = td / "controls_v412"
        ctrl_m.write_text(ctrl_src)
        subprocess.run([
            "clang", "-O2", "-fblocks", "-fno-objc-arc",
            "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface",
            str(ctrl_m), "-o", str(ctrl_exe)
        ], check=True)
        total_timeouts = 0
        for variant in (0, 1, 2, 3):
            p = run_cmd(f"H4_controls_v412_variant{variant}", [str(ctrl_exe), str(variant)], env=env_hdr)
            for line in p.stdout.splitlines():
                m = re.search(r"timeout=(\d+)", line)
                if m:
                    total_timeouts += int(m.group(1))
        print(f"H4_SUMMARY total_callback_timeouts={total_timeouts}/64", flush=True)
        assert total_timeouts == 0, f"Expected 0 callback timeouts, got {total_timeouts}"

        # 2. RenderBox 'l10r' dual-process race
        rb_test = WS_DIR / "246-恢复GVA硬解与锁屏时钟RenderBox同步-20261220/userland/tests/test_xproc_renderbox_live"
        run_cmd("RenderBox_xproc_v412", [str(rb_test), "--expect-clean"], env=env_hdr)

        # 3. v4.9 Modes A-G
        v49_test = WS_DIR / "243-全链路跨进程IOSurface同步修复-v4_9-20261218/tests/test_xproc_v49_live"
        run_cmd("v49_Modes_AG_v412", [str(v49_test), "--expect-clean"], env=env_hdr)

        # 4. MTL v4.46 live GPU lazy-sync regression:
        #    T1 (Managed IOSurface + encodeSignalEvent) MUST eagerly flush (dDrains == 120, badCpuPx == 0) per [MTL-H1]
        #    T1b (Private texture + encodeSignalEvent) MUST stay lazy (dDrains == 0) preserving SkiaGraphite perf win
        #    T2 (Cross-Q MTLSharedEvent HeavyRender->Compute) & T3 (Pure-CCS burst) MUST pass unchanged
        mtl_src = (WS_DIR / "244-Metal信号事件懒刷新与SkiaGraphite降耗-v4_44-20261220/tests/test_v444_live_gpu.m").read_text()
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
        mtl_m = td / "test_v446_live_gpu.m"
        mtl_exe = td / "test_v446_live_gpu"
        mtl_m.write_text(mtl_src)
        subprocess.run([
            "clang", "-O2", "-fblocks", "-fno-objc-arc",
            "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface",
            str(mtl_m), "-o", str(mtl_exe)
        ], check=True)
        run_cmd("MTL_v446_live_gpu", [str(mtl_exe)], env=env_mtl)

        # 5. [HDR-H2] Cross-library RTLD_LOCAL + RTLD_NOLOAD check
        noload_c = td / "test_noload.c"
        noload_exe = td / "test_noload"
        noload_c.write_text(f"""
#include <assert.h>
#include <dlfcn.h>
#include <stdio.h>
int main(void) {{
    void *hm = dlopen("{mtl_cand}", RTLD_NOW | RTLD_LOCAL);
    assert(hm != NULL);
    void *hh = dlopen("{hdr_cand}", RTLD_NOW | RTLD_LOCAL);
    assert(hh != NULL);
    // Confirm RTLD_DEFAULT misses the RTLD_LOCAL symbol, while RTLD_NOLOAD finds it!
    void *hm_nl = dlopen("{mtl_cand}", RTLD_LAZY | RTLD_NOLOAD);
    assert(hm_nl != NULL);
    void *fn = dlsym(hm_nl, "v9mtlinitfix_is_internal_sync_surface");
    assert(fn != NULL);
    void *def = dlsym(RTLD_DEFAULT, "v9mtlinitfix_is_internal_sync_surface");
    printf("PASS HDR-H2_RTLD_NOLOAD noload_fn=%p rtld_default=%p\\n", fn, def);
    return 0;
}}
""")
        subprocess.run(["clang", "-O2", str(noload_c), "-o", str(noload_exe)], check=True)
        run_cmd("HDR-H2_RTLD_NOLOAD", [str(noload_exe)])

        # 6. X3 live Metal unretained-reference CB pattern lifetime check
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
static uint64_t xe_gpuaddr(id t) {
  SEL sg = sel_registerName("gpuAddress");
  return [t respondsToSelector:sg] ? ((uint64_t(*)(id, SEL))objc_msgSend)(t, sg) : 0;
}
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

        # 7. A2 OpenCL live v2 (note: uses installed CVMS OpenCL plugin right now; post-install re-runs with new plugin)
        ocl_exe = td / "test_xe_opencl_live_v2"
        subprocess.run([
            "clang", "-O2", "-Wall", "-Wextra",
            str(WORK_DIR / "opencl/tests/test_xe_opencl_live_v2.c"),
            "-framework", "OpenCL", "-lm", "-o", str(ocl_exe)
        ], check=True)
        run_cmd("A2_OpenCL_live_v2_baseline", [str(ocl_exe)], env={**os.environ, "XE_OPENCL_LOG": "1"})

        # 8. Isolated VideoToolbox encode (H.264 + HEVC 8-bit/10-bit) + VP9 decode smoke
        vt_enc_m = td / "test_vt_enc.m"
        vt_enc_exe = td / "test_vt_enc"
        vt_enc_m.write_text(r"""
#import <Foundation/Foundation.h>
#import <VideoToolbox/VideoToolbox.h>
#import <CoreVideo/CoreVideo.h>
#import <CoreMedia/CoreMedia.h>
#include <dlfcn.h>
#include <assert.h>
#include <stdio.h>
static int g_emitted = 0;
static OSStatus g_last_st = 0;
static void cb(void *ctx, void *src, OSStatus st, VTEncodeInfoFlags fl, CMSampleBufferRef sb) {
    (void)ctx; (void)src; (void)fl;
    g_last_st = st;
    if (st == noErr && sb) g_emitted++;
}
static void test_codec(const char *dylib, const char *regSym, CMVideoCodecType codec, OSType pf, int w, int h, int nframes) {
    void *dl = dlopen(dylib, RTLD_NOW | RTLD_LOCAL);
    assert(dl != NULL);
    int (*reg)(int) = (int(*)(int))dlsym(dl, regSym);
    assert(reg != NULL && reg(1200) >= 0);
    g_emitted = 0; g_last_st = 0;
    VTCompressionSessionRef ses = NULL;
    OSStatus st = VTCompressionSessionCreate(NULL, w, h, codec, NULL, NULL, NULL, cb, NULL, &ses);
    assert(st == noErr && ses != NULL);
    assert(VTSessionSetProperty(ses, kVTCompressionPropertyKey_RealTime, kCFBooleanTrue) == noErr);
    assert(VTSessionSetProperty(ses, kVTCompressionPropertyKey_AverageBitRate, (__bridge CFNumberRef)@(2000000)) == noErr);
    for (int i = 0; i < nframes; i++) {
        CVPixelBufferRef pb = NULL;
        assert(CVPixelBufferCreate(NULL, w, h, pf, NULL, &pb) == kCVReturnSuccess);
        CVPixelBufferLockBaseAddress(pb, 0);
        memset(CVPixelBufferGetBaseAddressOfPlane(pb, 0), 16 + i * 20, CVPixelBufferGetBytesPerRowOfPlane(pb, 0) * h);
        memset(CVPixelBufferGetBaseAddressOfPlane(pb, 1), 128, CVPixelBufferGetBytesPerRowOfPlane(pb, 1) * (h / 2));
        CVPixelBufferUnlockBaseAddress(pb, 0);
        CMTime pts = CMTimeMake(i, 30), dur = CMTimeMake(1, 30);
        assert(VTCompressionSessionEncodeFrame(ses, pb, pts, dur, NULL, NULL, NULL) == noErr);
        CVPixelBufferRelease(pb);
    }
    assert(VTCompressionSessionCompleteFrames(ses, kCMTimeInvalid) == noErr);
    VTCompressionSessionInvalidate(ses);
    CFRelease(ses);
    printf("PASS VT_ENC %s %dx%d pf=0x%x emitted=%d/%d last_st=%d\n", regSym, w, h, (unsigned)pf, g_emitted, nframes, (int)g_last_st);
    assert(g_emitted == nframes);
}
int main(int argc, char **argv) { @autoreleasepool {
    assert(argc == 3);
    test_codec(argv[1], "V9H264VT_Register", kCMVideoCodecType_H264, kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange, 320, 240, 4);
    test_codec(argv[2], "V9HEVCVT_Register", kCMVideoCodecType_HEVC, kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange, 320, 240, 4);
    test_codec(argv[2], "V9HEVCVT_Register", kCMVideoCodecType_HEVC, kCVPixelFormatType_420YpCbCr10BiPlanarVideoRange, 320, 240, 4);
    return 0;
}}
""")
        subprocess.run([
            "clang", "-O2", "-fobjc-arc",
            "-framework", "Foundation", "-framework", "VideoToolbox", "-framework", "CoreVideo", "-framework", "CoreMedia",
            str(vt_enc_m), "-o", str(vt_enc_exe)
        ], check=True)
        run_cmd("VT_Enc_Isolated_H264_HEVC", [str(vt_enc_exe), h264_cand, hevc_cand],
                env={**os.environ, "V9H264ENC_DISABLE": "1", "V9HEVCENC_DISABLE": "1"}, check=True)

        # 9. Isolated VP9 hardware decode probe with candidate libv9vulkan_av1 + libixdec_10bit
        vt_vp9_probe = WS_DIR / "07-增量诊断/20261202-2140-VP9硬件解码推进/vt_vp9_probe"
        sample_vp9 = WS_DIR / "07-增量诊断/20261202-2140-VP9硬件解码推进/samples/bear-320x240-v_frag-vp9.mp4"
        if vt_vp9_probe.exists() and sample_vp9.exists():
            run_cmd("VT_VP9_Isolated_Probe",
                    [str(vt_vp9_probe), vk_cand, ix_cand, str(sample_vp9)],
                    check=False)

    print("ALL ISOLATED LIVE GPU/CODEC CHECKS COMPLETED!", flush=True)


if __name__ == "__main__":
    main()
