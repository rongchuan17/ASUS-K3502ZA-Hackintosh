#!/usr/bin/env python3
"""Run all Metal v4.44 offline unit, concurrency, equivalence, failure-injection,
and lazy consumer-side RCS->CCS sync tests in -O2, ASan+UBSan, and TSan."""
from pathlib import Path
import subprocess as sp
import tempfile
import sys

WS = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122")
V444 = WS / "244-Metal信号事件懒刷新与SkiaGraphite降耗-v4_44-20261220"
M_SRC = V444 / "source"

D46 = WS / "46-v430日用修正与v9bf3验证-20261215"
D189 = WS / "189-Metal同步快照-20261216"
D215 = WS / "215-Metal队列唤醒-20261216"

MODES = [
    ("O2", ["-O2"]),
    ("ASAN_UBSAN", ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]),
]

OBJC_FW = ["-fblocks", "-fno-objc-arc", "-fobjc-weak",
           "-framework", "Foundation", "-framework", "Metal",
           "-framework", "IOSurface", "-framework", "CoreFoundation"]

V444_LAZY_SYNC_TEST = r"""
#include <assert.h>

@interface FakeTexV444 : NSObject
@property (nonatomic) NSUInteger width;
@property (nonatomic) NSUInteger height;
@property (nonatomic) NSUInteger sampleCount;
@property (nonatomic) MTLTextureType textureType;
@property (nonatomic) MTLPixelFormat pixelFormat;
@property (nonatomic) MTLStorageMode storageMode;
@property (nonatomic) IOSurfaceRef iosurface;
@end
@implementation FakeTexV444
@end

@interface FakeAttV444 : NSObject
@property (nonatomic) MTLLoadAction loadAction;
@property (nonatomic) MTLStoreAction storeAction;
@property (nonatomic) NSUInteger level;
@property (nonatomic, assign) id texture;
@property (nonatomic, assign) id resolveTexture;
@end
@implementation FakeAttV444
@end

static uint64_t g_mock_render_calls = 0;
static uint64_t g_mock_blit_calls = 0;
static uint64_t g_mock_sync_calls = 0;

@interface FakeEncV444 : NSObject
@end
@implementation FakeEncV444
- (void)endEncoding {}
- (void)synchronizeResource:(id)res { (void)res; __atomic_fetch_add(&g_mock_sync_calls, 1, __ATOMIC_RELAXED); }
@end

@interface FakeDevV444 : NSObject
@end
@implementation FakeDevV444
@end

@interface FakeQueueV444 : NSObject
@end
@implementation FakeQueueV444
@end

@interface FakeCBV444 : NSObject
@property (nonatomic, assign) id device;
@property (nonatomic, assign) id commandQueue;
@property (nonatomic) MTLCommandBufferStatus status;
@end
@implementation FakeCBV444
@end

static FakeEncV444 *g_fake_enc = nil;
static id mock_render_enc(id cb, SEL sel, id desc) {
    (void)cb; (void)sel; (void)desc;
    __atomic_fetch_add(&g_mock_render_calls, 1, __ATOMIC_RELAXED);
    return g_fake_enc;
}
static id mock_blit_enc(id cb, SEL sel) {
    (void)cb; (void)sel;
    __atomic_fetch_add(&g_mock_blit_calls, 1, __ATOMIC_RELAXED);
    return g_fake_enc;
}

static void reset_v444_test_state(FakeDevV444 *dev) {
    g_mock_render_calls = 0;
    g_mock_blit_calls = 0;
    g_mock_sync_calls = 0;
    g_stat_bcs_drains = 0;
    g_stat_signal_drains = 0;
    g_stat_lazy_signal_skips = 0;
    g_stat_consumer_ccs_drains = 0;
    g_stat_rcs_to_ccs = 0;
    g_eager_signal_rcs_drain = 0;
    g_live_disabled = 0;
    g_sync_live_disabled = 0;
    g_live_forced = 1;
    // Pre-populate syncTex for our fake device so drain_rcs_samecb exercises real mock encoders
    os_unfair_lock_lock(&g_lock);
    int idx = find_or_reserve_device_slot_locked((void *)dev);
    assert(idx >= 0);
    if (!g_devices[idx].syncTex) {
        g_devices[idx].syncTex = (void *)[[FakeTexV444 new] retain];
    }
    os_unfair_lock_unlock(&g_lock);
}

int main(void) {
    @autoreleasepool {
        // Initialize selectors used by hooks
        g_sel_device            = sel_registerName("device");
        g_sel_commandQueue      = sel_registerName("commandQueue");
        g_sel_renderEncWithDesc = sel_registerName("renderCommandEncoderWithDescriptor:");
        g_sel_endEncoding       = sel_registerName("endEncoding");
        g_sel_syncResource      = sel_registerName("synchronizeResource:");
        g_sel_blitEnc           = sel_registerName("blitCommandEncoder");
        g_sel_status            = sel_registerName("status");
        g_orig_renderEncDesc    = mock_render_enc;
        g_orig_blitEnc          = mock_blit_enc;
        g_fake_enc              = [FakeEncV444 new];

        FakeDevV444 *dev = [FakeDevV444 new];
        FakeQueueV444 *q1 = [FakeQueueV444 new];
        FakeQueueV444 *q2 = [FakeQueueV444 new];
        reset_v444_test_state(dev);

        // 1. Verify v4.43 clearfix fast-path remains intact
        FakeTexV444 *t = [FakeTexV444 new];
        t.width = 1441; t.height = 811; t.sampleCount = 1;
        t.textureType = MTLTextureType2D; t.pixelFormat = MTLPixelFormatBGRA8Unorm;
        FakeAttV444 *a = [FakeAttV444 new];
        a.loadAction = MTLLoadActionClear; a.storeAction = MTLStoreActionStore;
        a.level = 0; a.texture = t;
        assert(v9clearfix_needs_att_with_tex((id)a, (id)t, NULL, NULL));
        t.width = 1440;
        assert(!v9clearfix_needs_att_with_tex((id)a, (id)t, NULL, NULL));
        [a release];
        [t release];

        // 2. Pure-RCS SkiaGraphite pattern: render -> encodeSignalEvent -> ZERO BCS drains!
        FakeCBV444 *cb1 = [FakeCBV444 new];
        cb1.device = dev; cb1.commandQueue = q1;
        CbTrackSlot rtmp;
        memset(&rtmp, 0, sizeof(rtmp));
        rtmp.has_private_write = 1;
        record_render_pass_scanned(cb1, &rtmp, true);

        drain_for_signal_event(cb1);
        assert(g_stat_bcs_drains == 0);
        assert(g_mock_render_calls == 0 && g_mock_blit_calls == 0 && g_mock_sync_calls == 0);
        assert(g_stat_lazy_signal_skips == 1);

        // Verify cb1 STILL retains ENGINE_RCS and has_rcs_write (needed for same-CB compute & SplitCB)
        CbTrackSlot snap1;
        assert(get_cb_snapshot(cb1, &snap1));
        assert(snap1.engine == ENGINE_RCS && snap1.has_rcs_write == 1);
        release_cb_snapshot(&snap1);

        // Same-CB compute AFTER encodeSignalEvent STILL performs same-CB RCS->CCS drain!
        sync_samecb_engine_transition_checked(cb1, ENGINE_CCS, "compute");
        assert(g_stat_bcs_drains == 1 && g_mock_render_calls == 1 && g_mock_blit_calls == 1 && g_mock_sync_calls == 1);
        take_cb_snapshot(cb1, NULL);

        // 3. Pure-CCS / SplitCB (no encodeWaitForEvent) -> ZERO consumer BCS drains!
        FakeCBV444 *cb2 = [FakeCBV444 new];
        cb2.device = dev; cb2.commandQueue = q2;
        sync_samecb_engine_transition_checked(cb2, ENGINE_CCS, "compute");
        assert(g_stat_consumer_ccs_drains == 0);
        assert(g_stat_bcs_drains == 1);
        take_cb_snapshot(cb2, NULL);

        // 4. Cross-queue / cross-process MTLEvent/MTLSharedEvent wait -> consumer CCS drains ONCE!
        FakeCBV444 *cb3 = [FakeCBV444 new];
        cb3.device = dev; cb3.commandQueue = q2;
        note_cb_event_wait(cb3);
        sync_samecb_engine_transition_checked(cb3, ENGINE_CCS, "compute");
        assert(g_stat_consumer_ccs_drains == 1);
        assert(g_stat_bcs_drains == 2);
        // Second computeEnc in cb3 without another waitEvent -> ZERO redundant drain!
        sync_samecb_engine_transition_checked(cb3, ENGINE_CCS, "compute");
        assert(g_stat_consumer_ccs_drains == 1);
        assert(g_stat_bcs_drains == 2);
        // Another waitEvent in cb3 resets has_ccs_ev_drained -> next computeEnc drains again!
        note_cb_event_wait(cb3);
        sync_samecb_engine_transition_checked(cb3, ENGINE_CCS, "compute");
        assert(g_stat_consumer_ccs_drains == 2);
        assert(g_stat_bcs_drains == 3);
        take_cb_snapshot(cb3, NULL);

        // 5. Encoderless signal-only CB still marks is_signal_only=1 (Test 18 contract)
        FakeCBV444 *cbSig = [FakeCBV444 new];
        cbSig.device = dev; cbSig.commandQueue = q1;
        drain_for_signal_event(cbSig);
        CbTrackSlot snapSig;
        assert(get_cb_snapshot(cbSig, &snapSig));
        assert(snapSig.is_signal_only == 1);
        release_cb_snapshot(&snapSig);
        take_cb_snapshot(cbSig, NULL);

        // 6. Legacy opt-in V9MTL_EAGER_SIGNAL_RCS_DRAIN=1 restores eager producer drain on signalEvent
        __atomic_store_n(&g_eager_signal_rcs_drain, 1, __ATOMIC_RELAXED);
        uint64_t bcs_before_eager = g_stat_bcs_drains;
        FakeCBV444 *cb4 = [FakeCBV444 new];
        cb4.device = dev; cb4.commandQueue = q1;
        record_render_pass_scanned(cb4, &rtmp, true);
        drain_for_signal_event(cb4);
        assert(g_stat_bcs_drains == bcs_before_eager + 1);
        assert(g_stat_signal_drains == 1);
        take_cb_snapshot(cb4, NULL);

        assert(g_cb_nodes == NULL && g_q_nodes == NULL);
        [cb1 release]; [cb2 release]; [cb3 release]; [cbSig release]; [cb4 release];
        [q1 release]; [q2 release]; [dev release];
        [g_fake_enc release];
        printf("PASS v444_lazy_sync pure_rcs=0bcs split_ccs=0bcs ev_wait_ccs=2 signal_only=1 eager_optin=ok\n");
    }
    return 0;
}
"""

def run_cmd(argv, timeout=60):
    p = sp.run(argv, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        print("FAIL:", " ".join(map(str, argv)), file=sys.stderr)
        print(p.stdout, file=sys.stderr)
        print(p.stderr, file=sys.stderr)
        sys.exit(1)
    return p.stdout.strip()

def prep_metal_dir(dst):
    dst.mkdir(parents=True, exist_ok=True)
    for f in M_SRC.glob("*.m"):
        (dst / f.name).write_text(f.read_text().replace("__attribute__((constructor))", ""))

def main():
    logs = []
    with tempfile.TemporaryDirectory() as td_str:
        td = Path(td_str)

        simple_metal = [
            ("metal/cross", D215 / "工具/cross.m"),
            ("metal/host", D215 / "工具/host.m"),
            ("metal/transition_source_4352", D189 / "工具/test.m"),
        ]
        for name, test_file in simple_metal:
            d = td / name.replace("/", "_")
            prep_metal_dir(d)
            q = d / "queue-candidate.m"
            q.write_text(q.read_text() + "\n" + test_file.read_text())
            for label, flags in MODES:
                out = d / f"bin_{label}"
                run_cmd(["clang", *flags, "-Werror", *OBJC_FW, str(q), "-o", str(out)])
                res = run_cmd([str(out)])
                summary = res.splitlines()[-1] if res else "ok"
                line = f"[PASS] {name} ({label}): {summary}"
                print(line)
                logs.append(line)

        # v4.44 dedicated lazy-sync unit test (O2 + ASan+UBSan + TSan!)
        d = td / "metal_v444_lazy_sync"
        prep_metal_dir(d)
        q = d / "queue-candidate.m"
        q.write_text(q.read_text() + "\n" + V444_LAZY_SYNC_TEST)
        for label, flags in [*MODES, ("TSAN", ["-O1", "-fsanitize=thread"])]:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-Wall", "-Wno-unused-function", "-Werror", *OBJC_FW, str(q), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] metal/v444_lazy_sync ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line)
            logs.append(line)

        # dependency.m
        d = td / "metal_dependency"
        prep_metal_dir(d)
        host_txt = (D215 / "工具/host.m").read_text()
        host_helpers = host_txt[:host_txt.index("\nint main(void){")]
        dep_file = d / "dependency.m"
        dep_file.write_text((d / "queue-candidate.m").read_text() + "\n" + host_helpers + "\n" + (D215 / "工具/dependency.m").read_text())
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-Werror", *OBJC_FW, "-I", str(d), str(dep_file), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] metal/dependency ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line)
            logs.append(line)

        # floors.m
        d = td / "metal_floors"
        prep_metal_dir(d)
        q_txt = (d / "queue-candidate.m").read_text()
        anchor = "static inline uint32_t pace_stripe_idx"
        inject = (
            "static unsigned seen;\n"
            "static int report_wake(pthread_cond_t *cv){for(unsigned i=0;i<16;i++)"
            "if(cv==&g_pace_stripes[i].cv)seen|=1u<<i;return pthread_cond_broadcast(cv);}\n"
            "#define pthread_cond_broadcast report_wake\n"
        )
        assert anchor in q_txt
        (d / "full.m").write_text(q_txt.replace(anchor, inject + anchor, 1) + "\n" + (D215 / "工具/floors.m").read_text())
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-Werror", *OBJC_FW, "-I", str(d), str(d / "full.m"), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] metal/floors ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line)
            logs.append(line)

        # threads.m
        d = td / "metal_threads"
        prep_metal_dir(d)
        q_txt = (d / "queue-candidate.m").read_text()
        anchor = "static void pace_multi_queue_inflight("
        inject = (
            "static _Thread_local unsigned tid; static unsigned wake[8];\n"
            "static int count_return(pthread_cond_t *cv,pthread_mutex_t *mtx,const struct timespec *d)"
            "{int r=pthread_cond_timedwait_relative_np(cv,mtx,d);wake[tid]++;return r;}\n"
            "#define pthread_cond_timedwait_relative_np count_return\n"
        )
        assert anchor in q_txt
        (d / "full.m").write_text(q_txt.replace(anchor, inject + anchor, 1) + "\n" + (D215 / "工具/threads.m").read_text())
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-Werror", *OBJC_FW, "-I", str(d), str(d / "full.m"), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] metal/threads ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line)
            logs.append(line)

        # queue.m
        d = td / "metal_queue"
        prep_metal_dir(d)
        q_txt = (d / "queue-candidate.m").read_text()
        a1 = "static void wait_queue_inflight("
        a2 = "bool conflict=queue_conflict_locked(q,mask,any,before);"
        assert a1 in q_txt and a2 in q_txt
        q_txt = q_txt.replace(a1, "static int checks=0;\n" + a1, 1)
        q_txt = q_txt.replace(a2, "__atomic_fetch_add(&checks,1,__ATOMIC_RELAXED);\n        " + a2, 1)
        (d / "queue-candidate.m").write_text(q_txt + "\n" + (D215 / "工具/queue.m").read_text())
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-DLANE=1", *OBJC_FW, str(d / "queue-candidate.m"), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] metal/queue ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line)
            logs.append(line)

        # boundary.m
        d = td / "metal_boundary"
        prep_metal_dir(d)
        s = (d / "queue-candidate.m").read_text()
        i = s.index("static bool bcs_rate_guard_allow_tiered(")
        j = s.index("    if (critical) {", i)
        key = "uint64_t now = (uint64_t)ts.tv_sec;"
        assert s[i:j].count(key) == 1
        s = s[:i] + "static uint64_t fake_sec;\n" + s[i:j].replace(key, "uint64_t now = fake_sec;") + s[j:]
        (d / "queue-candidate.m").write_text(s)
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-fno-objc-arc", "-fblocks", "-I", str(d),
                     str(D46 / "工具/boundary.m"), "-framework", "Foundation", "-framework", "Metal",
                     "-framework", "CoreFoundation", "-framework", "IOSurface", "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] metal/boundary ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line)
            logs.append(line)

    (V444 / "tests/metal_v444_offline.log").write_text("\n".join(logs) + "\n")
    print(f"ALL {len(logs)} METAL v4.44 TEST RUNS PASSED.")

if __name__ == "__main__":
    main()
