#!/usr/bin/env python3
"""Run all Metal v4.43 offline unit, concurrency, equivalence, and failure-injection
tests in both -O2 and ASan+UBSan."""
from pathlib import Path
import subprocess as sp
import tempfile
import sys

WS = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122")
V26 = WS / "229-v26全栈减负降耗两阶段构建与验收-20261217"
M_SRC = V26 / "stage1-userland/metal-v443/source"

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

V443_EXTRA_TEST = r"""
#include <assert.h>

@interface FakeTexV443 : NSObject
@property (nonatomic) NSUInteger width;
@property (nonatomic) NSUInteger height;
@property (nonatomic) NSUInteger sampleCount;
@property (nonatomic) MTLTextureType textureType;
@property (nonatomic) MTLPixelFormat pixelFormat;
@property (nonatomic) MTLStorageMode storageMode;
@property (nonatomic) IOSurfaceRef iosurface;
@end
@implementation FakeTexV443
@end

@interface FakeAttV443 : NSObject
@property (nonatomic) MTLLoadAction loadAction;
@property (nonatomic) MTLStoreAction storeAction;
@property (nonatomic) NSUInteger level;
@property (nonatomic, assign) id texture;
@property (nonatomic, assign) id resolveTexture;
@end
@implementation FakeAttV443
@end

int main(void) {
    @autoreleasepool {
        // 1. Verify v9clearfix_needs_att_with_tex 8-align fast-reject & oddxodd match
        FakeTexV443 *t = [FakeTexV443 new];
        t.width = 1440; t.height = 810; t.sampleCount = 1;
        t.textureType = MTLTextureType2D; t.pixelFormat = MTLPixelFormatBGRA8Unorm;
        FakeAttV443 *a = [FakeAttV443 new];
        a.loadAction = MTLLoadActionClear; a.storeAction = MTLStoreActionStore;
        a.level = 0; a.texture = t;
        // 1440 % 8 == 0 -> fast reject
        assert(!v9clearfix_needs_att((id)a, NULL, NULL));
        assert(!v9clearfix_needs_att_with_tex((id)a, (id)t, NULL, NULL));
        // 1441 x 816 -> height % 8 == 0 -> fast reject
        t.width = 1441; t.height = 816;
        assert(!v9clearfix_needs_att((id)a, NULL, NULL));
        // 1441 x 811 -> both odd -> needs clearfix!
        t.width = 1441; t.height = 811;
        NSUInteger ow = 0, oh = 0;
        assert(v9clearfix_needs_att_with_tex((id)a, (id)t, &ow, &oh));
        assert(ow == 1441 && oh == 811);
        // level >= 64 -> safe reject (no UB shift)
        a.level = 64;
        assert(!v9clearfix_needs_att_with_tex((id)a, (id)t, NULL, NULL));
        a.level = 0;
        // MSAA sampleCount=4 -> reject
        t.sampleCount = 4;
        assert(!v9clearfix_needs_att_with_tex((id)a, (id)t, NULL, NULL));
        t.sampleCount = 1;
        // StoreActionDontCare -> reject
        a.storeAction = MTLStoreActionDontCare;
        assert(!v9clearfix_needs_att((id)a, NULL, NULL));
        [a release];
        [t release];

        // 2. Verify cleanup_cb_dealloc lock-free empty fast path & single-lock removal
        assert(g_cb_nodes == NULL && g_q_nodes == NULL);
        uint64_t avoided0 = g_stat_spurious_wakes_avoided;
        cleanup_cb_dealloc((void *)0x12340);
        assert(g_stat_spurious_wakes_avoided == avoided0 + 1);

        // Insert a CB slot & inflight ticket, verify cleanup_cb_dealloc cleans both under one lock
        void *fake_q = (void *)0x20000;
        void *fake_cb = (void *)0x30000;
        os_unfair_lock_lock(&g_eng_lock);
        CbTrackSlot *s = find_or_alloc_cb_locked(fake_cb, fake_q, true, NULL, NULL);
        assert(s != NULL);
        s->engine = ENGINE_RCS; s->engine_mask = (1u << ENGINE_RCS);
        os_unfair_lock_unlock(&g_eng_lock);
        uint64_t tk = reserve_q_inflight(fake_q, fake_cb, (1u << ENGINE_RCS), true, false);
        assert(tk != 0 && g_cb_nodes != NULL && g_q_nodes != NULL);
        cleanup_cb_dealloc(fake_cb);
        assert(g_cb_nodes == NULL && g_q_nodes == NULL);

        // 3. Verify complete_q_inflight early-break when pace_active_stripes == 0
        uint64_t t1 = reserve_q_inflight(fake_q, (void *)0x30010, (1u << ENGINE_RCS), true, false);
        uint64_t t2 = reserve_q_inflight(fake_q, (void *)0x30020, (1u << ENGINE_RCS), true, false);
        assert(pace_active_stripes == 0);
        complete_q_inflight(t1);
        complete_q_inflight(t2);
        assert(g_q_nodes == NULL);

        // 4. Verify v9depthfix NULL stats safety
        v9depthfix_get_stats(NULL, NULL, NULL, NULL);
        v9depthfix_extra_stats(NULL, NULL);

        printf("PASS v443_extra clearfix+dealloc_fast+complete_earlybreak+depth_null\n");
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

        # v4.43 dedicated extra unit test
        d = td / "metal_v443_extra"
        prep_metal_dir(d)
        q = d / "queue-candidate.m"
        q.write_text(q.read_text() + "\n" + V443_EXTRA_TEST)
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-Werror", *OBJC_FW, str(q), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] metal/v443_extra ({label}): {res.splitlines()[-1] if res else 'ok'}"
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

    (V26 / "tests/metal_v443_offline.log").write_text("\n".join(logs) + "\n")
    print(f"ALL {len(logs)} METAL v4.43 TEST RUNS PASSED.")

if __name__ == "__main__":
    main()
