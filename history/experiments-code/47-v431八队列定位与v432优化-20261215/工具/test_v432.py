import json
import os
import subprocess as sp
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WS = Path(__file__).resolve().parents[1]
EVIDENCE = WS / "证据"
SRC_V432 = WS / "候选/source"
V37_TOOLS = ROOT / "37-v9be2用户态等待与回收复核-20261215/工具"
V42_TOOLS = ROOT / "42-v9be2命令中止与队列退出复核-20261215/工具"


def sub(s, old, new, n=1):
    assert s.count(old) == n, f"Expected count={n} for {old!r}, got {s.count(old)}"
    return s.replace(old, new)


def build_transition_source():
    orig = (V37_TOOLS / "lifecycle.m").read_text().split("#ifdef MEASURE")[0]
    orig = sub(
        orig,
        "static void submit(id self,SEL cmd){",
        "static int transition=-1;\nstatic void submit(id self,SEL cmd){",
    )
    orig = sub(
        orig,
        "if(b->mode==2)@throw fault;",
        "if(transition>=0)b->state=(MTLCommandBufferStatus)transition;\n    if(b->mode==2)@throw fault;",
    )
    code = (V42_TOOLS / "nested.m").read_text()
    code = sub(code, "if(s==MTLCommandBufferStatusError){", "if(s==MTLCommandBufferStatusError && VER<428){")
    code = sub(
        code,
        "assert(leak==(VER>=427?0:10)&&preserved==60);",
        "assert(leak==(VER>=427?0:10)&&preserved==(VER>=428?70:60));",
    )
    code = sub(
        code,
        "b->mode=2;b->state=MTLCommandBufferStatusError;",
        "b->mode=2;b->state=MTLCommandBufferStatusNotEnqueued;transition=MTLCommandBufferStatusError;",
    )
    matrix_code = (V42_TOOLS / "matrix.m").read_text().replace("if(VER==428)", "if(VER>=428)")
    code = sub(code, "int main(void){", matrix_code + "\nint main(void){")
    code = sub(code, "nested();failed();delayed();", "nested();failed();matrix();delayed();")
    return orig + code


M123_DRIVER = r'''
#include "queue-candidate.m"
#include <assert.h>
#include <pthread.h>
#include <stdio.h>

@interface MockOddTex : NSObject
@end
@implementation MockOddTex
- (NSUInteger)sampleCount { return 1; }
- (MTLTextureType)textureType { return MTLTextureType2D; }
- (MTLPixelFormat)pixelFormat { return MTLPixelFormatRGBA8Unorm; }
- (NSUInteger)width { return 13; }
- (NSUInteger)height { return 13; }
@end

static int g_orig_render_calls = 0;
static id dummy_orig_render(id self, SEL cmd, id rp) {
    (void)self; (void)cmd; (void)rp;
    __atomic_fetch_add(&g_orig_render_calls, 1, __ATOMIC_RELAXED);
    return nil;
}

static void *bcs_worker(void *arg) {
    (void)arg;
    for (int i = 0; i < 500; i++) {
        bool fb = false, bp = false;
        (void)bcs_rate_guard_allow_tiered((i & 1) == 0, &fb, &bp);
    }
    return NULL;
}

int main(void) {
    @autoreleasepool {
        setenv("V9MTL_V432_FORCE", "1", 1);
        g_sel_device = @selector(device);

        // M1: NULL-pointer safety in v9depthfix stats APIs
        v9depthfix_extra_stats(NULL, NULL);
        v9depthfix_get_stats(NULL, NULL, NULL, NULL);
        uint64_t r = 99, sp = 99;
        v9depthfix_extra_stats(&r, &sp);
        assert(r == 0 && sp == 0);

        // M2: cached v9clearfix_disabled(), level >= 64 shift guard, renderTargetArrayLength > 1 guard
        assert(!v9clearfix_disabled());
        assert(!v9clearfix_disabled());
        MockOddTex *tex = [MockOddTex new];
        MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
        rp.colorAttachments[0].texture = (id<MTLTexture>)tex;
        rp.colorAttachments[0].loadAction = MTLLoadActionClear;
        rp.colorAttachments[0].storeAction = MTLStoreActionStore;
        rp.colorAttachments[0].level = 64; // Must not trigger UBSan shift-exponent UB!
        assert(!v9clearfix_needs_att(rp.colorAttachments[0], NULL, NULL));

        rp.colorAttachments[0].level = 0;
        assert(v9clearfix_needs_att(rp.colorAttachments[0], NULL, NULL));
        rp.renderTargetArrayLength = 2; // Layered pass must bypass v9clearfix pre-pass!
        id outDesc = v9clearfix_prepare_render((id)rp, rp, dummy_orig_render);
        assert(outDesc == rp && g_orig_render_calls == 0);
        [tex release];

        // M3: concurrent bcs_rate_guard_allow_tiered
        pthread_t th[4];
        for (int i = 0; i < 4; i++) assert(pthread_create(&th[i], NULL, bcs_worker, NULL) == 0);
        for (int i = 0; i < 4; i++) assert(pthread_join(th[i], NULL) == 0);

        printf("M1/M2/M3 targeted checks PASS\n");
    }
    return 0;
}
'''


def compile_and_run(tmp: Path, name: str, driver_code: str, checked: bool, measure: bool = False):
    folder = tmp / f"{name}-{'checked' if checked else 'fast'}"
    folder.mkdir(parents=True, exist_ok=True)
    for p in SRC_V432.glob("*.m"):
        s = p.read_text().replace("__attribute__((constructor))", "")
        assert "__attribute__((constructor" not in s
        if p.name == "queue-candidate.m" and measure:
            s = "static unsigned long long normal_lock,split_lock,notifier,publish;\n" + s
            s = s.replace(
                "os_unfair_lock_lock(&g_eng_lock);",
                "__atomic_fetch_add(&normal_lock,1,__ATOMIC_RELAXED);os_unfair_lock_lock(&g_eng_lock);",
            )
            s = sub(
                s,
                "pthread_mutex_lock(&split->mtx);\n        __atomic_fetch_add(&split->waiters",
                "__atomic_fetch_add(&split_lock,1,__ATOMIC_RELAXED);pthread_mutex_lock(&split->mtx);\n        __atomic_fetch_add(&split->waiters",
            )
            for key, counter in [
                ("signal_split_waiters_if_any(void *q)", "notifier"),
                ("publish_q_inflight(uint64_t ticket)", "publish"),
            ]:
                s = sub(
                    s,
                    key + " {",
                    key + " {\n    __atomic_fetch_add(&" + counter + ",1,__ATOMIC_RELAXED);",
                )
        (folder / p.name).write_text(s)
    driver_code=driver_code.replace("g_split_waiters","split_for(&token[0])->waiters").replace("g_split_mtx","split_for(&token[0])->mtx")
    (folder / "driver.m").write_text(driver_code)
    exe = folder / "run"
    opts = ["-DVER=432", "-DNEW", "-DEARLY"]
    if checked:
        opts += ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
    if measure:
        opts += ["-DMEASURE"]
    sp.run(
        [
            "/usr/bin/clang",
            "-O1" if checked else "-O2",
            "-fblocks",
            "-fno-objc-arc","-fobjc-weak",
            "-I",
            str(folder),
            "-framework",
            "Foundation",
            "-framework",
            "Metal",
            "-framework",
            "IOSurface",
            "-framework",
            "CoreFoundation",
            *opts,
            str(folder / "driver.m"),
            "-o",
            str(exe),
        ],
        check=True,
    )
    out = sp.check_output([str(exe)], text=True, timeout=45)
    return out


def main():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    lifecycle_src = (V37_TOOLS / "lifecycle.m").read_text()
    lifecycle_prefix = lifecycle_src.split("#ifdef MEASURE")[0]
    late_src = (V37_TOOLS / "late.m").read_text().replace('#include "lifecycle.m"', lifecycle_prefix)
    race_src = lifecycle_prefix + "\n" + (V42_TOOLS / "race.m").read_text()
    transition_src = build_transition_source()

    results = {}
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        suites = [
            ("transition", transition_src, False),
            ("lifecycle", lifecycle_src, True),
            ("late", late_src, False),
            ("race", race_src, False),
            ("m1_m2_m3", M123_DRIVER, False),
        ]
        for name, code, measure in suites:
            for checked in (False, True):
                mode = "checked" if checked else "fast"
                out = compile_and_run(tmp, name, code, checked=checked, measure=measure)
                log_path = EVIDENCE / f"v432-{name}-{mode}.log"
                log_path.write_text(out)
                if name == "transition":
                    assert "wrong_receiver=0 unacknowledged=0 missed_conflict=0" in out, out
                    assert "matrix=1680 expected=80 removed=80 extra=0 missing=0" in out, out
                    assert "PASS" in out, out
                elif name == "race":
                    assert "waits=72 timeouts=0 PASS" in out, out
                elif name == "late":
                    assert "old_preserved=1" in out or "PASS" in out, out
                elif name == "m1_m2_m3":
                    assert "M1/M2/M3 targeted checks PASS" in out, out
                results[f"{name}-{mode}"] = {
                    "passed": True,
                    "log": str(log_path),
                    "tail": out.strip().splitlines()[-1] if out.strip() else "",
                }
                print(f"{name}-{mode}: PASS -> {results[f'{name}-{mode}']['tail']}")

    (EVIDENCE / "v432-correctness.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
