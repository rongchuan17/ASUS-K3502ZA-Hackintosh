#!/usr/bin/env python3
"""Run all Metal v4.42-v25 and Xe v27m-v25 offline unit, concurrency,
equivalence, and failure-injection tests in both -O2 and ASan+UBSan."""
from pathlib import Path
import subprocess as sp
import tempfile
import sys

WS = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122")
V25 = WS / "221-v25去噪日用版与全量收益整合-20261217"
M_SRC = V25 / "候选/metal-v442/source"
X_SRC = V25 / "候选/xe-v27m/source"

D46 = WS / "46-v430日用修正与v9bf3验证-20261215"
D68 = WS / "68-Xe纹理队列离线修复-20261216"
D77 = WS / "77-Xe多切片纹理复用-20261216"
D92 = WS / "92-Xe零填充并发-20261216"
D189 = WS / "189-Metal同步快照-20261216"
D215 = WS / "215-Metal队列唤醒-20261216"

MODES = [
    ("O2", ["-O2"]),
    ("ASAN_UBSAN", ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]),
]

OBJC_FW = ["-fblocks", "-fno-objc-arc", "-fobjc-weak",
           "-framework", "Foundation", "-framework", "Metal",
           "-framework", "IOSurface", "-framework", "CoreFoundation"]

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

        # ---- METAL TESTS ----
        # 1. 215/cross.m, 4. 215/host.m, 7. 189/test.m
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

        # 5. 215/dependency.m (appended after host.m helpers without host.m's main)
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

        # 2. 215/floors.m (with report_wake hook)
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

        # 3. 215/threads.m (with count_return hook)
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

        # 6. 215/queue.m (with checks counter)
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

        # 8. 46/boundary.m (M2 epoch bucket + rate guard boundaries)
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

        # ---- XE TESTS ----
        xe_src = (X_SRC / "libxedrv_v24.m").read_text()

        # 9. 77/mock.m (FIX=1, updated for v26 atomic pre-alloc failure semantics)
        d = td / "xe_mock77"
        d.mkdir()
        m77 = d / "mock1.m"
        m77.write_text(
            xe_src.replace("__attribute__((constructor)) static void xedrv17_init", "static void xedrv17_init")
            + "\n" + (D77 / "工具/mock.m").read_text()
        )
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-DFIX=1", "-I", str(X_SRC), "-fblocks", "-fno-objc-arc",
                     "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface",
                     "-framework", "CoreFoundation", str(m77), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] xe/mock77 ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line)
            logs.append(line)

        # 10. 77/fail.m (extract xe_new_mip_scratch + w_gen_mip as mip_b from v27m source)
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

        # 11. 92/mock.m (extract pattern cache + xe_zero_ready + xe_pattern_for_copy from v27m source)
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

    (V25 / "证据/userland-v25-tests.log").write_text("\n".join(logs) + "\n")
    print(f"ALL {len(logs)} USERLAND TEST RUNS PASSED.")

if __name__ == "__main__":
    main()
