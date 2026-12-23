#!/usr/bin/env python3
"""Run all Xe v28 offline unit, concurrency, equivalence, and failure-injection
tests in both -O2 and ASan+UBSan."""
from pathlib import Path
import subprocess as sp
import tempfile
import sys

WS = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122")
V26 = WS / "229-v26全栈减负降耗两阶段构建与验收-20261217"
X_SRC = V26 / "stage1-userland/xe-v28/source"

D77 = WS / "77-Xe多切片纹理复用-20261216"
D92 = WS / "92-Xe零填充并发-20261216"

MODES = [
    ("O2", ["-O2"]),
    ("ASAN_UBSAN", ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]),
]

XE_V28_EXTRA_TEST = r"""
#include <assert.h>
#include <pthread.h>

static const struct { int op, ow, np, nw; } REF_MISC[21] = {
  {0,1,0,2},{1,1,2,2},{2,1,4,1},{3,2,5,2},{5,1,7,1},{6,1,8,1},{7,1,9,1},{8,1,10,1},{9,1,11,1},{10,1,12,1},{11,1,13,1},
  {12,1,14,1},{13,1,15,1},{14,1,16,1},{15,8,17,8},{23,3,25,3},{26,1,28,1},{27,4,32,4},{31,1,36,1},{32,1,37,1},{33,1,38,1}
};
static uint64_t ref_misc_to_old(uint64_t n) {
  uint64_t o = 0;
  for (int i = 0; i < 21; i++) {
    uint64_t v = (n >> REF_MISC[i].np) & ((1ULL << REF_MISC[i].nw) - 1);
    o |= (v & ((1ULL << REF_MISC[i].ow) - 1)) << REF_MISC[i].op;
  }
  return o;
}

typedef struct {
  id src; NSUInteger so; id dst; NSUInteger dof; NSUInteger n;
} B2BCall;
static B2BCall g_calls[16];
static int g_call_n;
static void mock_orig_b2b(id s, SEL c, id src, NSUInteger so, id dst, NSUInteger dof, NSUInteger n) {
  (void)s; (void)c;
  assert(g_call_n < 16);
  g_calls[g_call_n++] = (B2BCall){ src, so, dst, dof, n };
}

@interface MockBufV28 : NSObject { @public uint64_t ga; id dev; NSUInteger len; }
@end
@implementation MockBufV28
- (uint64_t)gpuAddress { return ga; }
- (id)device { return dev; }
- (NSUInteger)length { return len; }
@end

@interface MockEncV28 : NSObject { @public id dev; void (^comp)(id); }
@end
@implementation MockEncV28
- (id)commandBuffer { return self; }
- (id)newBufferWithLength:(NSUInteger)l options:(NSUInteger)o {
  (void)o;
  MockBufV28 *b = [MockBufV28 new]; b->ga = 0x1000000ULL; b->dev = self; b->len = l; return b;
}
- (void)addCompletedHandler:(void (^)(id))h {
  if (comp) [comp release];
  comp = [h copy];
}
- (void)finishCB {
  if (comp) { void (^h)(id) = comp; comp = nil; h(self); [h release]; }
}
@end

static void *tls_worker(void *arg) {
  (void)arg;
  XePdTls *tls = xe_pd_tls_get();
  assert(tls != NULL);
  for (int i = 0; i < 16; i++) {
    unsigned idx = (tls->pos++) & (RING - 1);
    if (!tls->slots[idx]) tls->slots[idx] = (uint8_t *)calloc(1, 0x400);
    tls->slots[idx][0] = (uint8_t)i;
  }
  return NULL;
}

int main(void) {
  @autoreleasepool {
    // 1. Exhaustive bit-for-bit verification of unrolled misc_to_old vs reference table
    uint64_t x = 0x123456789abcdef1ULL;
    assert(misc_to_old(0) == ref_misc_to_old(0));
    assert(misc_to_old(~0ULL) == ref_misc_to_old(~0ULL));
    for (int b = 0; b < 64; b++) {
      uint64_t m = 1ULL << b;
      assert(misc_to_old(m) == ref_misc_to_old(m));
    }
    for (int i = 0; i < 200000; i++) {
      x ^= x << 13; x ^= x >> 7; x ^= x << 17;
      assert(misc_to_old(x) == ref_misc_to_old(x));
    }

    // 2. Boundary verification of xe_b2b_2d_tail_len against disassembled copyBufferToBufferInternal + shouldUse2DBlit
    assert(xe_b2b_2d_tail_len(0) == 0);
    assert(xe_b2b_2d_tail_len(1) == 0);
    assert(xe_b2b_2d_tail_len(3) == 0);
    assert(xe_b2b_2d_tail_len(4) == 4);
    assert(xe_b2b_2d_tail_len(4092) == 4092);
    assert(xe_b2b_2d_tail_len(4095) == 0);
    assert(xe_b2b_2d_tail_len(4096) == 4096);
    assert(xe_b2b_2d_tail_len(4097) == 4097);         // row_bytes=4096 (mult of 4), total<=128K -> 2D!
    assert(xe_b2b_2d_tail_len(0x20000) == 0x20000);   // exactly 128 KiB -> 2D!
    assert(xe_b2b_2d_tail_len(0x20001) == 0);         // 128 KiB + 1 -> native 3D!
    assert(xe_b2b_2d_tail_len(262144) == 0);          // 256 KiB -> native 3D!
    assert(xe_b2b_2d_tail_len(4u << 20) == 0);        // 4 MiB -> native 3D!
    assert(xe_b2b_2d_tail_len(0x4000000) == 0);       // 64 MiB -> native 3D!
    assert(xe_b2b_2d_tail_len(0x4000fff) == 0);       // 64 MiB + 4095 -> native 3D!
    assert(xe_b2b_2d_tail_len(0x4001000) == 0x1000);  // 64 MiB + 4 KiB -> tail 4 KiB is 2D!
    assert(xe_b2b_2d_tail_len(0x4020000) == 0x20000); // 64 MiB + 128 KiB -> tail 128 KiB is 2D!
    assert(xe_b2b_2d_tail_len(0x4020001) == 0);       // 64 MiB + 128 KiB + 1 -> tail > 128 KiB -> native 3D!
    assert(xe_b2b_2d_tail_len(0x8000000) == 0);       // 128 MiB -> native 3D!

    // 3. w_b2b mock dispatch verification (device buffers, heap 0x20 offset buffers, >128KiB native 3D, 64MiB+tail split)
    g_igblit = [MockEncV28 class];
    g_b2b = (IMP)mock_orig_b2b;
    g_sel_commandBuffer = @selector(commandBuffer);
    g_sel_gpuAddress = @selector(gpuAddress);
    g_copia_nativa = 0;

    MockEncV28 *enc = [MockEncV28 new];
    MockBufV28 *bDevA = [MockBufV28 new]; bDevA->ga = 0x2000000ULL; bDevA->dev = enc; bDevA->len = 0x5000000;
    MockBufV28 *bDevB = [MockBufV28 new]; bDevB->ga = 0x3000000ULL; bDevB->dev = enc; bDevB->len = 0x5000000;
    MockBufV28 *bHeap32 = [MockBufV28 new]; bHeap32->ga = 0x4000020ULL; bHeap32->dev = enc; bHeap32->len = 0x100000;

    // Case A: 256 KiB at 0->0 -> MUST pass straight through to native 3D (1 call, 0 bounce)!
    g_call_n = 0;
    w_b2b(enc, NULL, (id)bDevA, 0, (id)bDevB, 0, 262144);
    assert(g_call_n == 1 && g_calls[0].src == bDevA && g_calls[0].dst == bDevB && g_calls[0].n == 262144);

    // Case B: 64 KiB at 4->4 -> non-64B aligned -> MUST pass straight through to native 3D!
    g_call_n = 0;
    w_b2b(enc, NULL, (id)bDevA, 4, (id)bDevB, 4, 65536);
    assert(g_call_n == 1 && g_calls[0].so == 4 && g_calls[0].dof == 4 && g_calls[0].n == 65536);

    // Case C: 128 KiB at 0->0 -> aligned & <=128K -> MUST bounce via tmp offset 4 (2 calls)!
    g_call_n = 0;
    w_b2b(enc, NULL, (id)bDevA, 0, (id)bDevB, 0, 131072);
    assert(g_call_n == 2);
    assert(g_calls[0].src == bDevA && g_calls[0].so == 0 && g_calls[0].dof == 4 && g_calls[0].n == 131072);
    assert(g_calls[1].src == g_calls[0].dst && g_calls[1].so == 4 && g_calls[1].dst == bDevB && g_calls[1].dof == 0 && g_calls[1].n == 131072);
    [enc finishCB];

    // Case D: Heap buffer at gpuAddress 0x4000020 with so=32 -> eff_so = 0x4000040 (64B aligned!) to bDevB dof=0, 4 KiB
    // Old v27m MISSED THIS ((32-0)&63 != 0)! v28 MUST intercept & bounce!
    g_call_n = 0;
    w_b2b(enc, NULL, (id)bHeap32, 32, (id)bDevB, 0, 4096);
    assert(g_call_n == 2 && g_calls[0].so == 32 && g_calls[0].dof == 4 && g_calls[1].so == 4 && g_calls[1].dof == 0);
    [enc finishCB];

    // Case E: 64 MiB + 16 KiB at 0->0 -> prefix 64 MiB native 3D (1 call) + tail 16 KiB bounced (2 calls) = 3 calls!
    g_call_n = 0;
    w_b2b(enc, NULL, (id)bDevA, 0, (id)bDevB, 0, 0x4004000);
    assert(g_call_n == 3);
    assert(g_calls[0].src == bDevA && g_calls[0].dst == bDevB && g_calls[0].so == 0 && g_calls[0].dof == 0 && g_calls[0].n == 0x4000000);
    assert(g_calls[1].src == bDevA && g_calls[1].so == 0x4000000 && g_calls[1].dof == 4 && g_calls[1].n == 0x4000);
    assert(g_calls[2].src == g_calls[1].dst && g_calls[2].so == 4 && g_calls[2].dst == bDevB && g_calls[2].dof == 0x4000000 && g_calls[2].n == 0x4000);
    [enc finishCB];

    // Verify Tier 0 pool reuse (hits >= 2, misses == 1, Tier 1/2 == 0)
    uint64_t t0h=0, t0m=0, t1h=0, t1m=0, t2h=0, t2m=0;
    xedrv_get_cache_stats_v23(NULL, &t0h, &t0m, &t1h, &t1m, &t2h, &t2m);
    assert(t0m == 1 && t0h == 2 && t1h == 0 && t1m == 0 && t2h == 0 && t2m == 0);

    // Release pooled T0 buffer cleanly for ASan leak cleanliness
    os_unfair_lock_lock(&g_patm);
    XeDevBlitCache *dc = xe_dev_cache_locked((id)enc);
    while (dc && dc->poolT0N > 0) { [dc->poolT0[--dc->poolT0N] release]; dc->poolT0[dc->poolT0N] = nil; }
    os_unfair_lock_unlock(&g_patm);
    [bHeap32 release]; [bDevB release]; [bDevA release]; [enc release];

    // 4. Verify pd_wrapper TLS destructor cleans up across 16 short-lived worker threads (checked by ASan/LSan)
    for (int i = 0; i < 16; i++) {
      pthread_t th;
      assert(pthread_create(&th, NULL, tls_worker, NULL) == 0);
      assert(pthread_join(th, NULL) == 0);
    }

    printf("PASS xe_v28_extra misc=200066 b2b_boundaries=18 heap32=intercepted split64M=3calls t0_hits=%llu tls_threads=16\n", t0h);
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

def main():
    logs = []
    xe_src = (X_SRC / "libxedrv_v24.m").read_text()
    xe_no_ctor = xe_src.replace("__attribute__((constructor)) static void xedrv17_init", "static void xedrv17_init")

    with tempfile.TemporaryDirectory() as td_str:
        td = Path(td_str)

        # 1. xe/mock77
        d = td / "xe_mock77"
        d.mkdir()
        m77 = d / "mock1.m"
        m77.write_text(xe_no_ctor + "\n" + (D77 / "工具/mock.m").read_text())
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-DFIX=1", "-I", str(X_SRC), "-fblocks", "-fno-objc-arc",
                     "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface",
                     "-framework", "CoreFoundation", str(m77), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] xe/mock77 ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line)
            logs.append(line)

        # 2. xe/fail77
        d = td / "xe_fail77"
        d.mkdir()
        s_idx = xe_src.index("static id<MTLTexture> xe_new_mip_scratch(")
        e_idx = xe_src.index("static void install_mipfix(void)")
        snippet = xe_src[s_idx:e_idx].replace("static void w_gen_mip(", "static void mip_b(")
        (d / "b.h").write_text(snippet)
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-fblocks", "-fno-objc-arc", "-I", str(d),
                     str(D77 / "工具/fail.m"), "-framework", "Foundation", "-framework", "Metal", "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] xe/fail77 ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line)
            logs.append(line)

        # 3. xe/zero92
        d = td / "xe_zero92"
        d.mkdir()
        s_idx = xe_src.index("#define XE_PAT_LEN 65536")
        e_idx = xe_src.index("static BOOL xe_fill_as_copy(")
        (d / "zero.inc").write_text(xe_src[s_idx:e_idx])
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-fblocks", "-fno-objc-arc", "-Werror",
                     "-framework", "Foundation", "-framework", "Metal",
                     "-I", str(d), '-DINPUT="zero.inc"', "-DNEW=1",
                     str(D92 / "工具/mock.m"), "-o", str(out)])
            reps = "50000" if label == "O2" else "1000"
            res = run_cmd([str(out), reps])
            line = f"[PASS] xe/zero92 ({label}): {' | '.join(res.splitlines())}"
            print(line)
            logs.append(line)

        # 4. xe/v28_extra
        d = td / "xe_v28_extra"
        d.mkdir()
        ex = d / "extra.m"
        ex.write_text(xe_no_ctor + "\n" + XE_V28_EXTRA_TEST)
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-I", str(X_SRC), "-fblocks", "-fno-objc-arc",
                     "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface",
                     "-framework", "CoreFoundation", str(ex), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] xe/v28_extra ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line)
            logs.append(line)

    (V26 / "tests/xe_v28_offline.log").write_text("\n".join(logs) + "\n")
    print(f"ALL {len(logs)} XE v28 TEST RUNS PASSED.")

if __name__ == "__main__":
    main()
