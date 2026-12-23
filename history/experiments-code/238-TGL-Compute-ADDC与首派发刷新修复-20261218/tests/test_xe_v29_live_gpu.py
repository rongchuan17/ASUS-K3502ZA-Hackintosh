#!/usr/bin/env python3
"""Live GPU verification of the exact production source/xe_compute_fix.h header
via a zero-intrusion DYLD_INSERT_LIBRARIES shim (zero system file modifications)."""
from pathlib import Path
import os
import subprocess as sp
import sys

WS = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122")
D238 = WS / "238-TGL-Compute-ADDC与首派发刷新修复-20261218"
X_SRC = D238 / "source"
SCRATCH = Path("/Users/a123456/.gemini/antigravity/brain/18dec883-2d7b-4ef8-8f8d-7cd92609d89e/scratch")
SHIM_SRC = D238 / "tests/_xe_v29_live_shim.m"
SHIM_DYLIB = D238 / "tests/_xe_v29_live_shim.dylib"

SHIM_CODE = r"""
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <mach-o/dyld.h>
#include "xe_compute_fix.h"

static void shim_on_add(const struct mach_header *mh, intptr_t slide) {
    (void)mh; (void)slide;
    (void)install_computefix();
}

__attribute__((constructor))
static void shim_init(void) {
    _dyld_register_func_for_add_image(shim_on_add);
    (void)install_computefix();
}

__attribute__((destructor))
static void shim_fini(void) {
    if (getenv("XE_SHIM_PRINT_STATS")) {
        uint64_t ap = 0, as = 0, pu = 0, pa = 0;
        xedrv_get_compute_fix_stats(&ap, &as, &pu, &pa);
        fprintf(stderr, "SHIM_STATS uuid_ok=%d addc_patched=%llu addc_skipped=%llu pc_upgraded=%llu pc_appended=%llu\n",
                g_cfix_uuid_ok, (unsigned long long)ap, (unsigned long long)as,
                (unsigned long long)pu, (unsigned long long)pa);
    }
}
"""

PROBES = [
    ("probe_ml_end2end",          "MiniRetinaFace + MiniRFDN + LargeConv"),
    ("probe_mystery12",           "Conv+Bias/Residual (20&64) + 10x MiniRetinaFace"),
    ("probe_bug2",                "Conv+Add/Leaky+Add/Concat (opt0 & opt1)"),
    ("probe_fused_add",           "3x3 Single-Weight Conv+Add + MiniRetinaFace"),
    ("probe_conv2d",              "Conv2D 8x8/16x16/32x32/64x64 sweep"),
    ("probe_conv2d_exact",        "Conv2D 3x3/5x5/7x7/s2/dil2/NCHW/Opt0/MPSCNN"),
    ("probe_dil_sweep",           "KW=3,5,6,7 x dilation 1..4 sweep"),
    ("probe_grid",                "Grid threshold 10x10..65x16 / 8x128..8x129"),
    ("probe_mulhi",               "Direct mulhi + KW=1..9 sweep"),
    ("probe_verify_no_second_bug","SIMD8/16/32 exactness cross-check"),
]


def count_results(name: str, out: str):
    p = f = 0
    for l in out.splitlines():
        if "[PASS]" in l or " PASS" in l or "(PASS)" in l or "\tPASS" in l or l.strip().endswith(" OK"):
            p += 1
        elif "[FAIL]" in l or " FAIL" in l or "(FAIL)" in l or "\tFAIL" in l or "WRONG!" in l:
            f += 1
        elif name == "probe_mystery12" and "iter=" in l and "e2=" in l:
            e2 = float(l.split("e2=")[1].split()[0])
            e3 = float(l.split("e3=")[1].split()[0])
            if e2 < 1e-4 and e3 < 1e-4:
                p += 1
            else:
                f += 1
        elif name == "probe_fused_add" and l.strip().startswith("ty") and "bad=" in l:
            if "bad=0/" in l:
                p += 1
            else:
                f += 1
    return p, f


def read_gpu_counters():
    p = sp.run(["ioreg", "-r", "-c", "IntelAccelerator", "-d", "1"], capture_output=True, text=True)
    res = {}
    for l in p.stdout.splitlines():
        for k in ("xe-rec-resets", "xe-wake-timeout-count", "xe-gpu-reset-diag-count"):
            if f'"{k}"' in l:
                res[k] = int(l.split("=")[1].strip())
    return res


def build_shim():
    SHIM_SRC.write_text(SHIM_CODE)
    sp.run([
        "/usr/bin/clang", "-arch", "x86_64", "-O2", "-dynamiclib", "-fblocks", "-fno-objc-arc",
        "-Wall", "-Wextra", "-Werror", "-I", str(X_SRC),
        "-framework", "Foundation", "-framework", "Metal",
        str(SHIM_SRC), "-o", str(SHIM_DYLIB),
    ], check=True)


def run_gpu_tests():
    assert SHIM_DYLIB.exists(), "Build shim first with --build-only"
    logs = []
    c_before = read_gpu_counters()
    logs.append(f"GPU counters before: {c_before}")

    tot_p0 = tot_f0 = tot_p1 = tot_f1 = 0
    hdr = f"{'Probe':28s} | {'BEFORE (v26)':16s} | {'AFTER (v29 h)':16s} | Stats"
    logs.append(hdr)
    logs.append("-" * 105)
    print(hdr)
    print("-" * 105)
    for name, _ in PROBES:
        exe = str(SCRATCH / name)
        r0 = sp.run([exe], capture_output=True, text=True, timeout=20)
        p0, f0 = count_results(name, r0.stdout)

        env = os.environ.copy()
        env["DYLD_INSERT_LIBRARIES"] = str(SHIM_DYLIB)
        env["XE_SHIM_PRINT_STATS"] = "1"
        r1 = sp.run([exe], env=env, capture_output=True, text=True, timeout=20)
        p1, f1 = count_results(name, r1.stdout)
        st_line = next((l for l in r1.stderr.splitlines() if l.startswith("SHIM_STATS")), "")
        tot_p0 += p0; tot_f0 += f0; tot_p1 += p1; tot_f1 += f1
        line = f"{name:28s} | PASS={p0:2d} FAIL={f0:2d} | PASS={p1:2d} FAIL={f1:2d} | {st_line}"
        print(line)
        logs.append(line)
        assert f1 == 0, f"Unexpected failure in {name}:\n{r1.stdout}"
        assert "uuid_ok=1" in st_line, f"UUID verification failed in {name}: {st_line}"

    tot_line = f"{'TOTAL':28s} | PASS={tot_p0:3d} FAIL={tot_f0:2d}| PASS={tot_p1:3d} FAIL={tot_f1:2d}"
    print("-" * 105)
    print(tot_line)
    logs.append("-" * 105)
    logs.append(tot_line)
    assert tot_p1 == 118 and tot_f1 == 0

    # 20x consecutive stress test
    env = os.environ.copy()
    env["DYLD_INSERT_LIBRARIES"] = str(SHIM_DYLIB)
    env["XE_SHIM_PRINT_STATS"] = "1"
    ok20 = 0
    for i in range(20):
        r = sp.run([str(SCRATCH / "probe_ml_end2end")], env=env, capture_output=True, text=True, timeout=20)
        assert r.returncode == 0, f"Stress iter {i} failed:\n{r.stdout}"
        ok20 += 1
    s_line = f"[PASS] 20x consecutive probe_ml_end2end stress: {ok20}/20 PASS"
    print(s_line); logs.append(s_line)

    # Kill-switch verification
    env_no_addc = os.environ.copy()
    env_no_addc["DYLD_INSERT_LIBRARIES"] = str(SHIM_DYLIB)
    env_no_addc["XE_DISABLE_ADDC_FIX"] = "1"
    env_no_addc["XE_SHIM_PRINT_STATS"] = "1"
    rk1 = sp.run([str(SCRATCH / "probe_conv2d")], env=env_no_addc, capture_output=True, text=True, timeout=20)
    pk1, fk1 = count_results("probe_conv2d", rk1.stdout)
    st_k1 = next((l for l in rk1.stderr.splitlines() if l.startswith("SHIM_STATS")), "")
    assert fk1 == 10 and "addc_patched=0" in st_k1, f"ADDC kill switch unexpected: {pk1}/{fk1} {st_k1}"

    env_no_pc = os.environ.copy()
    env_no_pc["DYLD_INSERT_LIBRARIES"] = str(SHIM_DYLIB)
    env_no_pc["XE_DISABLE_COMPUTE_PC_FIX"] = "1"
    env_no_pc["XE_SHIM_PRINT_STATS"] = "1"
    rk2 = sp.run([str(SCRATCH / "probe_conv2d")], env=env_no_pc, capture_output=True, text=True, timeout=20)
    pk2, fk2 = count_results("probe_conv2d", rk2.stdout)
    st_k2 = next((l for l in rk2.stderr.splitlines() if l.startswith("SHIM_STATS")), "")
    assert pk2 == 14 and fk2 == 0 and "pc_upgraded=0 pc_appended=0" in st_k2, f"PC kill switch unexpected: {pk2}/{fk2} {st_k2}"

    k_line = f"[PASS] Kill-switches verified: XE_DISABLE_ADDC_FIX ({st_k1}) & XE_DISABLE_COMPUTE_PC_FIX ({st_k2})"
    print(k_line); logs.append(k_line)

    c_after = read_gpu_counters()
    assert c_after == c_before, f"GPU counters changed! before={c_before} after={c_after}"
    g_line = f"[PASS] GPU reset/timeout counters unchanged: {c_after}"
    print(g_line); logs.append(g_line)

    # Cleanup temp shim artifacts after recording log
    SHIM_SRC.unlink(missing_ok=True)
    SHIM_DYLIB.unlink(missing_ok=True)
    (D238 / "tests/xe_v29_live_gpu.log").write_text("\n".join(logs) + "\n")
    print("ALL LIVE GPU VERIFICATION CHECKS PASSED.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--build-only"]:
        build_shim()
        print("Built shim:", SHIM_DYLIB)
    elif sys.argv[1:] == ["--run-only"]:
        run_gpu_tests()
    else:
        build_shim()
        run_gpu_tests()
