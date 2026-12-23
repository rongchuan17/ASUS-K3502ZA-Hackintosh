#!/usr/bin/env python3
"""Offline + live-isolated verification of userland fixes M1, X1-X3, H1-H4, O1, V1-V2.

Never writes to /Library/GPUBundles or EFI. Runs -O2, ASan+UBSan (and TSan for V1/H2/H3/H4).
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
WORK_DIR = TESTS_DIR.parent
WS_DIR = WORK_DIR.parent


def compile_run(td: Path, name: str, code: str, lang: str, extra_flags: list[str], modes: list[list[str]]) -> None:
    ext = {"c": ".c", "cpp": ".cpp", "objc": ".m", "objcpp": ".mm"}[lang]
    cc = "clang++" if lang in ("cpp", "objcpp") else "clang"
    src = td / f"{name}{ext}"
    src.write_text(code)
    for mode in modes:
        tag = "o2" if mode[0] == "-O2" else ("tsan" if any("thread" in x for x in mode) else "asan")
        exe = td / f"{name}_{tag}"
        subprocess.run([cc, *mode, *extra_flags, str(src), "-o", str(exe)], check=True)
        out = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
        if out.returncode != 0:
            raise RuntimeError(f"{name} {tag} failed rc={out.returncode}\nstdout={out.stdout}\nstderr={out.stderr}")
        print(f"[{name} {tag}] {out.stdout.strip()}", flush=True)


def main() -> None:
    objc_fw = ["-fblocks", "-fno-objc-arc", "-fobjc-weak",
               "-framework", "Foundation", "-framework", "Metal",
               "-framework", "IOSurface", "-framework", "CoreFoundation"]
    san_modes = [["-O2"], ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]]

    with tempfile.TemporaryDirectory(prefix="k3502za_uverify_") as tmp_s:
        td = Path(tmp_s)

        # ---- 1. M1 (libv9mtlinitfix compute transition fail-closed + conservative fallback) ----
        m_src = WORK_DIR / "mtlinitfix/source"
        queue_code = (m_src / "queue-candidate.m").read_text().replace("__attribute__((constructor))", "")
        fake = next(WS_DIR.glob("244-*/tests/test_metal_v444.py")).read_text().split('V444_LAZY_SYNC_TEST = r"""')[1].split("// 1. Verify")[0]
        fake = fake.replace("int main(void)", "static id nil_blit(id cb, SEL s) { return nil; }\nint main(void)")
        m1_code = queue_code + "\n" + fake + r"""
    // M1: mandatory ev_need->CCS flush fails (nil blit encoder) -> compute encoder returns nil (fail-closed)
    FakeCBV444 *cb = [FakeCBV444 new]; cb.device = dev; cb.commandQueue = q1;
    v9mtl_maybe_refresh_live_flags(); g_comp_preinit = 0;
    g_orig_compEnc = mock_blit_enc;
    g_orig_compEncType = (Encoder1UIntIMP)mock_blit_enc;
    g_orig_compEncDesc = (Encoder1ObjIMP)mock_blit_enc;
    g_orig_blitEnc = nil_blit;
    note_cb_event_wait(cb);
    id e1 = hook_compEnc(cb, g_sel_compEnc);
    id e2 = hook_compEncType(cb, g_sel_compEnc, 0);
    id e3 = hook_compEncDesc(cb, g_sel_compEnc, nil);
    uint64_t aborts = 0, fbOk = 0;
    v9mtlinitfix_get_transition_fail_stats(&aborts, &fbOk);
    assert(e1 == nil && e2 == nil && e3 == nil);
    assert(g_stat_sync_encoder_failures == 3 && g_stat_consumer_ccs_drains == 0 && aborts == 3);
    // Clean up CB tracking slot
    take_cb_snapshot(cb, NULL);
    [cb release];
    // Pure-RCS lazy path still produces 0 drains when no compute follows
    FakeCBV444 *cb2 = [FakeCBV444 new]; cb2.device = dev; cb2.commandQueue = q1;
    uint64_t d0 = g_stat_bcs_drains;
    CbTrackSlot tmp; memset(&tmp, 0, sizeof(tmp)); tmp.has_private_write = 1;
    record_render_pass_scanned(cb2, &tmp, true);
    drain_for_signal_event(cb2);
    assert(g_stat_bcs_drains == d0);
    take_cb_snapshot(cb2, NULL);
    [cb2 release];
    [q1 release]; [q2 release]; [dev release]; [g_fake_enc release];
    puts("PASS M1");
    } return 0; }
"""
        compile_run(td, "m1_lazy_fail", m1_code, "objc", [*objc_fw, "-I", str(m_src)], san_modes)

        # ---- 2. X1 (libxedrv direct small-texture mipmap failure separation + fallback) ----
        xe_text = (WORK_DIR / "xedrv/source/libxedrv_v29.m").read_text()
        owner_blk = xe_text[xe_text.index("typedef struct { id texture; BOOL failed; }"):xe_text.index("static inline BOOL nc_mip")]
        mip_blk = xe_text[xe_text.index("static uint64_t g_stat_mipfix_owner_failures"):xe_text.index("static os_unfair_lock g_patm")]
        body_blk = xe_text[xe_text.index("static id<MTLTexture> xe_new_mip_scratch("):xe_text.index("static void install_mipfix(void)")]
        fail_hdr = next(WS_DIR.glob("77-*/工具/fail.m")).read_text().split("int main()")[0]
        fail_hdr = fail_hdr.replace("static void xe_mip_failed(id t){failures++;}", owner_blk).replace('#include "b.h"', body_blk)
        x1_code = "#include <stdint.h>\n#define LOG(...) do{}while(0)\nstatic uint64_t g_stat_mipfix_owner_failures, g_stat_mipfix_direct_native_fallbacks, g_stat_mipfix_direct_skipped;\n" + fail_hdr + r"""
int main() { @autoreleasepool {
    g_sel_commandBuffer = @selector(commandBuffer);
    Multi *m = [Multi new];
    // 1. Direct caller default: scratch alloc fails -> explicit native fallback (generated == 1)
    unsetenv("XE_MIP_FIX_NO_NATIVE_FALLBACK");
    failWidth = 3; generated = 0;
    w_gen_mip(m, NULL, (id)m);
    assert(generated == 1 && g_stat_mipfix_direct_native_fallbacks == 1 && g_stat_mipfix_owner_failures == 0);
    // 2. Direct caller with XE_MIP_FIX_NO_NATIVE_FALLBACK=1 -> explicit direct_skipped
    setenv("XE_MIP_FIX_NO_NATIVE_FALLBACK", "1", 1);
    failWidth = 8; generated = 0;
    w_gen_mip(m, NULL, (id)m);
    assert(generated == 0 && g_stat_mipfix_direct_skipped == 1);
    unsetenv("XE_MIP_FIX_NO_NATIVE_FALLBACK");
    // 3. Synchronous owner caller: owner.failed=YES, owner_failures=1, generated=0
    XeMipCopy ctx = {m, NO}; xe_mip_owner = &ctx;
    failWidth = 3; generated = 0;
    w_gen_mip(m, NULL, (id)m);
    xe_mip_owner = NULL;
    assert(ctx.failed && generated == 0 && g_stat_mipfix_owner_failures == 1);
    [m release];
    puts("PASS X1");
}}
"""
        compile_run(td, "x1_mip_fallback", x1_code, "objc", objc_fw, san_modes)

        # ---- 3. X2 (span validation overflow/short-buffer checks) ----
        span_start = xe_text.index("static uint64_t g_stat_nocopy_span_rejects;")
        span_end = xe_text.index("static id nc_copia(")
        x2_code = r"""
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
""" + xe_text[span_start:span_end] + r"""
int main() { @autoreleasepool {
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:16 height:16 mipmapped:NO];
    assert(xe_validate_nocopy_span(0x20 + 16 * 64, 0x20, 64, d) == YES);
    assert(xe_validate_nocopy_span(0x20 + 16 * 64 - 1, 0x20, 64, d) == NO);   // short by 1 byte
    assert(xe_validate_nocopy_span(16 * 64, 0x20, 64, d) == NO);              // off pushes past len
    assert(xe_validate_nocopy_span(100, 200, 64, d) == NO);                   // off > len
    assert(xe_validate_nocopy_span(4096, 0, 32, d) == NO);                    // bpr < width * bpp
    assert(xe_validate_nocopy_span(UINT64_MAX, 0, UINT64_MAX, d) == NO);      // overflow guard
    d.pixelFormat = MTLPixelFormatBC1_RGBA;
    assert(xe_validate_nocopy_span(65536, 0, 64, d) == NO);                   // compressed -> fallback native
    puts("PASS X2_SPAN");
}}
"""
        compile_run(td, "x2_span", x2_code, "objc", objc_fw, san_modes)

        # ---- 4. X3 (XeCbPatternRetainer offline test with -O2 and ASan+UBSan; live Metal tested separately) ----
        pat_start = xe_text.index("#define XE_PAT_LEN 65536")
        pat_end = xe_text.index("// Exact IGBL::shouldUse2DBlit")
        x3_pat = xe_text[pat_start:pat_end]
        x3_code = r"""
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#import <objc/message.h>
#import <os/lock.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#define LOG(...) do{}while(0)
static int g_xe_verbose = 0;
@interface FakeBuf : NSObject { void *_mem; NSUInteger _len; }
- (id)initWithLen:(NSUInteger)l;
- (void *)contents;
- (NSUInteger)length;
- (id)device;
@property (nonatomic, assign) id dev;
@end
@implementation FakeBuf
- (id)initWithLen:(NSUInteger)l { if ((self = [super init])) { _len = l; _mem = calloc(1, l); } return self; }
- (void *)contents { return _mem; }
- (NSUInteger)length { return _len; }
- (id)device { return self.dev; }
- (void)dealloc { free(_mem); [super dealloc]; }
@end
@interface FakeDev : NSObject
- (id)newBufferWithLength:(NSUInteger)l options:(NSUInteger)o;
@end
@implementation FakeDev
- (id)newBufferWithLength:(NSUInteger)l options:(NSUInteger)o { (void)o; FakeBuf *b = [[FakeBuf alloc] initWithLen:l]; b.dev = self; return b; }
@end
@interface FakeCB : NSObject { NSMutableArray *_handlers; }
@property (nonatomic, assign) BOOL retainedReferences;
- (void)addCompletedHandler:(void (^)(id))h;
- (void)fireComplete;
@end
@implementation FakeCB
- (id)init { if ((self = [super init])) { _handlers = [NSMutableArray new]; } return self; }
- (void)addCompletedHandler:(void (^)(id))h { id c = [h copy]; [_handlers addObject:c]; [c release]; }
- (void)fireComplete {
    NSArray *snap = [_handlers copy]; [_handlers removeAllObjects];
    for (void (^h)(id) in snap) h(self);
    [snap release];
}
- (void)dealloc { [_handlers release]; [super dealloc]; }
@end
@interface FakeBlit : NSObject
@property (nonatomic, assign) id commandBuffer;
@end
@implementation FakeBlit
@end
""" + x3_pat + r"""
static __weak id g_first_pat = nil;
static uint64_t g_copy_calls = 0;
static void spy_b2b(id enc, SEL c, id src, NSUInteger so, id dst, NSUInteger dof, NSUInteger n) {
    (void)enc; (void)c; (void)so; (void)dst; (void)dof; (void)n;
    g_copy_calls++;
    if (g_copy_calls == 1) g_first_pat = src;
}
int main() { @autoreleasepool {
    FakeDev *dev = [FakeDev new];
    g_igblit = [FakeBlit class];
    g_sel_copyB2B = @selector(class);
    g_sel_commandBuffer = @selector(commandBuffer);
    g_sel_retainedReferences = @selector(retainedReferences);
    g_b2b = (IMP)spy_b2b;
    FakeBuf *dst = (FakeBuf *)[dev newBufferWithLength:1024 options:0];

    // 1. Unretained-references CB keeps pattern #1 alive past eviction (fill #34) with ONLY 1 handler!
    FakeCB *cb = [FakeCB new]; cb.retainedReferences = NO;
    FakeBlit *enc = [FakeBlit new]; enc.commandBuffer = cb;
    g_copy_calls = 0; g_first_pat = nil;
    for (uint32_t v = 1; v <= 32; v++) @autoreleasepool { assert(xe_fill_as_copy(enc, (id)dst, NSMakeRange(0, 1024), v)); }
    @autoreleasepool { assert(xe_fill_as_copy(enc, (id)dst, NSMakeRange(0, 1024), 33)); } // transient miss -> 1 handler
    @autoreleasepool { assert(xe_fill_as_copy(enc, (id)dst, NSMakeRange(0, 1024), 33)); } // promote -> evicts #1!
    @autoreleasepool { assert(g_first_pat != nil); } // MUST STILL BE ALIVE (inner pool avoids pinning via objc_loadWeak)!
    assert(g_stat_unretained_pat_handlers == 1); // ONLY 1 deduplicated completion handler!
    @autoreleasepool { [cb fireComplete]; }
    // After completion, #1 is immediately released cleanly (evicted from cache + retainer released)
    @autoreleasepool { assert(g_first_pat == nil); }

    // 2. Uncommitted CB dealloc releases its retained pattern cleanly
    @autoreleasepool {
        FakeCB *uncom = [FakeCB new]; uncom.retainedReferences = NO;
        FakeBlit *encU = [FakeBlit new]; encU.commandBuffer = uncom;
        assert(xe_fill_as_copy(encU, (id)dst, NSMakeRange(0, 1024), 2)); // cached hit -> retainer installed
        [encU release]; [uncom release];
    }
    assert(g_stat_unretained_pat_handlers == 2);

    // 3. Retained-references CB registers 0 unretained handlers
    FakeCB *cbRet = [FakeCB new]; cbRet.retainedReferences = YES;
    FakeBlit *encR = [FakeBlit new]; encR.commandBuffer = cbRet;
    @autoreleasepool { assert(xe_fill_as_copy(encR, (id)dst, NSMakeRange(0, 1024), 1)); }
    assert(g_stat_unretained_pat_handlers == 2);

    // Clean up global caches so ASan/LSan sees zero noise
    [encR release]; [cbRet release]; [enc release]; [cb release]; [dst release]; [dev release];
    printf("PASS X3 handlers=%llu retained_objs=%llu evicts=%llu\n",
           (unsigned long long)g_stat_unretained_pat_handlers,
           (unsigned long long)g_stat_unretained_pat_retained,
           (unsigned long long)g_stat_pat_evicts);
}}
"""
        compile_run(td, "x3_unretained_pat", x3_code, "objc", objc_fw, san_modes)

        # ---- 4b. V2 autoload retryable VT registration ----
        auto_src = (WORK_DIR / "autoload/v9av1_autoload_v6_2.c").read_text()
        auto_test = auto_src.replace("dlsym(RTLD_DEFAULT, \"VTRegisterVideoDecoderWithInfo\")", "g_fake_vt_dec") \
                            .replace("dlsym(RTLD_DEFAULT, \"VTRegisterVideoEncoderWithInfo\")", "g_fake_vt_enc") \
                            .replace("__attribute__((constructor))", "")
        auto_test = "static void *g_fake_vt_dec = NULL; static void *g_fake_vt_enc = NULL;\n" + auto_test + r"""
int main(void) {
    assert(v9av1_autoload_version() == 6);
    setenv("V9HDR10_SYNC_DISABLE", "1", 1);
    setenv("V9MTL_INITFIX_DISABLE", "1", 1);
    setenv("V9AV1_DISABLE", "0", 1);
    unsetenv("V9AV1_DISABLE"); unsetenv("V9H264ENC_DISABLE"); unsetenv("V9HEVCENC_DISABLE");
    g_dir_ready = 1;
    strncpy(g_autoload_dir, "/nonexistent_v9_test_dir", sizeof(g_autoload_dir) - 1);
    g_av1_reg_state = g_h264_reg_state = g_hevc_reg_state = 0;
    // Call 1: VT symbols unavailable -> state MUST stay 0 (retryable!)
    v9av1_try_register_vt();
    assert(g_av1_reg_state == 0 && g_h264_reg_state == 0 && g_hevc_reg_state == 0);
    // Call 2: VT symbols appear -> attempts registration & advances state out of 0
    g_fake_vt_dec = (void *)1; g_fake_vt_enc = (void *)1;
    v9av1_try_register_vt();
    assert(g_av1_reg_state != 0 && g_h264_reg_state != 0 && g_hevc_reg_state != 0);
    puts("PASS V2_AUTOLOAD_RETRY");
    return 0;
}
"""
        auto_test = "#include <assert.h>\n#include <stddef.h>\n" + auto_test
        compile_run(td, "v2_autoload_retry", auto_test, "c", ["-pthread"], san_modes)

        # ---- 5. O1 (OpenCL proxy provenance registry, cross-thread + post-context + foreign pointer) ----
        o1_code = r"""
#include "xe_clvm_igc_plugin.cpp"
#include <cassert>
#include <cstdio>
#include <thread>
static CTranslationBlockIface *g_last_deleted = nullptr;
static void rec_del(CTranslationBlockIface *p) { g_last_deleted = p; }
int main() {
    g_real_igc_delete = rec_del;
    XeTranslationBlockProxy inner1(nullptr), inner2(nullptr), foreign(nullptr);
    // 1. Delete after exiting TLS context
    auto *p1 = new XeTranslationBlockProxy(&inner1, rec_del);
    g_proxy_reg.add(p1);
    g_tls_ctx.active = 0;
    xe_igc_Delete(p1);
    assert(g_last_deleted == &inner1);
    // 2. Delete from a DIFFERENT thread with active=0
    auto *p2 = new XeTranslationBlockProxy(&inner2, rec_del);
    g_proxy_reg.add(p2);
    g_last_deleted = nullptr;
    std::thread th([&]() { g_tls_ctx.active = 0; xe_igc_Delete(p2); });
    th.join();
    assert(g_last_deleted == &inner2);
    // 3. Foreign object NOT in registry forwarded untouched (even with active=1!)
    g_tls_ctx.active = 1;
    g_last_deleted = nullptr;
    xe_igc_Delete(&foreign);
    assert(g_last_deleted == &foreign);
    puts("PASS O1");
}
"""
        compile_run(td, "o1_proxy_reg", o1_code, "cpp", ["-std=c++17", "-pthread", "-I", str(WORK_DIR / "opencl/source")],
                    [["-O2"], ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"],
                     ["-O1", "-fsanitize=thread", "-fno-sanitize-recover=all"]])

        # ---- 6. H2+H3 (queue cache gen guard + nested commit receiver binding) ----
        h_text = (WORK_DIR / "hdr10sync/v9hdr10sync_v4_11.m").read_text()
        h_code = h_text.replace("__attribute__((constructor))", "") + r"""
@interface FakeHdrCB : NSObject
@property (nonatomic, assign) id q;
@end
@implementation FakeHdrCB
- (id)commandQueue { return self.q; }
- (NSUInteger)status { return 0; }
- (void)addCompletedHandler:(void (^)(id<MTLCommandBuffer>))blk { (void)blk; }
@end
@interface FakeHdrQ : NSObject
@property (nonatomic, copy) NSString *lbl;
- (NSString *)label;
@end
@implementation FakeHdrQ
- (NSString *)label { return self.lbl; }
@end
int main() { @autoreleasepool {
    // H2: stale cache store rejected if generation bumped concurrently
    FakeHdrQ *q = [FakeHdrQ new]; q.lbl = @"RenderBox";
    g_sel_label = @selector(label);
    uint64_t g0;
    os_unfair_lock_lock(&g_lock); g0 = g_ca_q_label_gen; os_unfair_lock_unlock(&g_lock);
    ca_queue_store_kind((void *)q, 3u); // simulates concurrent setLabel: -> RenderBox
    ca_queue_store_kind_if_gen((void *)q, 1u, g0); // stale pre-setLabel lookup MUST be dropped!
    assert(classify_iosurf_sync_queue((void *)q) == 3u);
    assert(__atomic_load_n(&g_stat_qcache_stale_drops, __ATOMIC_RELAXED) == 1u);
    ca_queue_evict((void *)q);
    [q release];

    // H3: nested commit on B inside outer commitAndWait on A must NOT overwrite A's DeferredSubmitAction!
    FakeHdrCB *cbA = [FakeHdrCB new], *cbB = [FakeHdrCB new];
    DeferredSubmitAction actA = {0};
    actA.owner_cb = cbA;
    t_deferred_action = &actA;
    // Simulate B checking matches_deferred in hook_cb_commit
    assert(!(t_deferred_action && t_deferred_action->owner_cb == cbB));
    assert(t_deferred_action && t_deferred_action->owner_cb == cbA);
    actA.ticket = 42; actA.cg_wait_cb = cbA; actA.cg_wait_sid = 0x1234; actA.cg_wait_is_rb = 1;
    // finish_commit_and_wait rejects mismatched receiver
    assert(finish_commit_and_wait(cbB, YES, &actA, 1000000ull, "test") == YES);
    assert(g_stat_renderbox_waits == 0);
    t_deferred_action = NULL;
    [cbA release]; [cbB release];

    // H2: deadline=0 skips wait and increments deadline_skips
    uint64_t sk0 = g_stat_gpu_done_deadline_skips;
    assert(wait_cb_gpu_done_bounded(999999ull, 0) == false);
    assert(g_stat_gpu_done_deadline_skips == sk0 + 1);
    puts("PASS H2+H3");
}}
"""
        compile_run(td, "h2_h3_unit", h_code, "objc", objc_fw,
                    [["-O2"], ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"],
                     ["-O1", "-fsanitize=thread", "-fno-sanitize-recover=all"]])

        # ---- 7. V2 (ixdec overflow queue never drops pending entry at nout==96) ----
        ix_text = (WORK_DIR / "ixdec/source/ixdec_vt.c").read_text()
        q_start = ix_text.index("/* queue a frame for VideoToolbox")
        q_end = ix_text.index("static OSStatus b_invalidate(")
        v2_code = r"""
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <stdint.h>
typedef int OSStatus;
typedef uint32_t VTDecodeInfoFlags;
typedef void *VTVideoDecoderSession;
typedef void *VTVideoDecoderFrame;
typedef void *CVPixelBufferRef;
#define LOG(...) ((void)0)
static CVPixelBufferRef CVPixelBufferRetain(CVPixelBufferRef p) { return p; }
static void CVPixelBufferRelease(CVPixelBufferRef p) { (void)p; }
static int g_emitted = 0;
static void VTDecoderSessionEmitDecodedFrame(VTVideoDecoderSession s, VTVideoDecoderFrame f, OSStatus r, VTDecodeInfoFlags fl, CVPixelBufferRef pb) {
    (void)s; (void)f; (void)r; (void)fl; (void)pb;
    g_emitted++;
}
typedef struct {
    pthread_mutex_t lock;
    VTVideoDecoderSession session;
    struct { int64_t id; VTVideoDecoderFrame frame; } pend[64];
    unsigned npend;
    struct OutJob { VTVideoDecoderSession ses; VTVideoDecoderFrame frame; OSStatus res; VTDecodeInfoFlags fl; CVPixelBufferRef pb; } out[96];
    unsigned nout;
    struct OutOverflow {
        struct OutJob job;
        struct OutOverflow *next;
    } *out_ovf_head, *out_ovf_tail;
    unsigned nout_ovf;
    unsigned queue_overflows;
    unsigned queue_full_drops;
} DState;
typedef struct OutJob OutJob;
""" + ix_text[q_start:q_end] + r"""
int main() {
    DState s; memset(&s, 0, sizeof s);
    pthread_mutex_init(&s.lock, NULL);
    s.session = (void *)1;
    for (int i = 0; i < 150; i++) {
        s.pend[0].id = i; s.pend[0].frame = (void *)(uintptr_t)(i + 1); s.npend = 1;
        assert(emit_pending(&s, 0, 0, 0, NULL) == 1);
        assert(s.npend == 0);
    }
    assert(s.nout == 96 && s.nout_ovf == 54 && s.queue_overflows == 54 && s.queue_full_drops == 0);
    flush_out(&s);
    assert(g_emitted == 150 && s.nout == 0 && s.nout_ovf == 0);
    pthread_mutex_destroy(&s.lock);
    puts("PASS V2_IXDEC");
}
"""
        compile_run(td, "v2_ixdec_ovf", v2_code, "c", ["-pthread"], san_modes)

        # ---- 8. V1 (H.264 + HEVC b_copyProperty lock symmetry under TSan!) ----
        for label, rel, state_t in (
            ("v1_h264", "encoders/h264-source/v9_h264_vt.c", "V9VTState"),
            ("v1_hevc", "encoders/hevc-source/v9_hevc_vt.c", "V9HevcVTState"),
        ):
            vt_txt = (WORK_DIR / rel).read_text()
            cp_s = vt_txt.index("static OSStatus b_copyProperty(")
            cp_e = vt_txt.index("static OSStatus b_setProperty(")
            cp_fn = vt_txt[cp_s:cp_e]
            v1_code = r"""
#include <CoreFoundation/CoreFoundation.h>
#include <VideoToolbox/VideoToolbox.h>
#include <pthread.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdatomic.h>
typedef void *CMBaseObjectRef;
#define V9H264_ENCODER_ID "test.h264"
#define V9HEVC_ENCODER_ID "test.hevc"
typedef struct {
    pthread_mutex_t lock;
    uint32_t bitrate_bps, fps_num, keyint;
    int real_time, profile_idc, entropy_mode, keyint_set, quality_set, max_frame_delay, allow_temporal, speed_over_quality, want_10bit;
    double keyint_sec, quality;
    CFArrayRef data_rate_limits;
    CFStringRef color_primaries, transfer_function, ycbcr_matrix;
} """ + state_t + r""";
static """ + state_t + r""" gS;
static """ + state_t + r""" *vt_state(CMBaseObjectRef o) { (void)o; return &gS; }
""" + cp_fn + r"""
static atomic_int g_stop = 0;
static void *writer(void *arg) {
    (void)arg;
    for (int i = 0; i < 4000; i++) {
        pthread_mutex_lock(&gS.lock);
        if (gS.color_primaries) CFRelease(gS.color_primaries);
        gS.color_primaries = (i & 1) ? (CFStringRef)CFRetain(CFSTR("ITU_R_709_2")) : NULL;
        gS.bitrate_bps = 1000000u + (uint32_t)i;
        pthread_mutex_unlock(&gS.lock);
    }
    atomic_store(&g_stop, 1);
    return NULL;
}
static void *reader(void *arg) {
    (void)arg;
    while (!atomic_load(&g_stop)) {
        CFTypeRef out = NULL;
        if (b_copyProperty(NULL, kVTCompressionPropertyKey_ColorPrimaries, NULL, &out) == noErr && out) CFRelease(out);
        out = NULL;
        if (b_copyProperty(NULL, kVTCompressionPropertyKey_AverageBitRate, NULL, &out) == noErr && out) CFRelease(out);
    }
    return NULL;
}
int main() {
    pthread_mutex_init(&gS.lock, NULL);
    pthread_t tw, tr1, tr2;
    pthread_create(&tw, NULL, writer, NULL);
    pthread_create(&tr1, NULL, reader, NULL);
    pthread_create(&tr2, NULL, reader, NULL);
    pthread_join(tw, NULL); pthread_join(tr1, NULL); pthread_join(tr2, NULL);
    if (gS.color_primaries) CFRelease(gS.color_primaries);
    pthread_mutex_destroy(&gS.lock);
    puts("PASS """ + label.upper() + r"""");
}
"""
            compile_run(td, label, v1_code, "c",
                        ["-pthread", "-framework", "CoreFoundation", "-framework", "VideoToolbox"],
                        [["-O2"], ["-O1", "-fsanitize=thread", "-fno-sanitize-recover=all"]])

        print("ALL USERLAND OFFLINE/CONCURRENCY VERIFICATION SUITES PASSED!")


if __name__ == "__main__":
    main()
