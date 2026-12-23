#!/usr/bin/env python3
"""Native post-install GPU verification for installed Xe v29 in /Library/GPUBundles
(ZERO DYLD_INSERT_LIBRARIES)."""
from pathlib import Path
import os
import subprocess as sp

D238 = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/238-TGL-Compute-ADDC与首派发刷新修复-20261218")
SCRATCH = Path("/Users/a123456/.gemini/antigravity/brain/18dec883-2d7b-4ef8-8f8d-7cd92609d89e/scratch")

PROBES = [
    "probe_ml_end2end",
    "probe_mystery12",
    "probe_bug2",
    "probe_fused_add",
    "probe_conv2d",
    "probe_conv2d_exact",
    "probe_dil_sweep",
    "probe_grid",
    "probe_mulhi",
    "probe_verify_no_second_bug",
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


def main():
    assert "DYLD_INSERT_LIBRARIES" not in os.environ
    logs = []
    c0 = read_gpu_counters()
    logs.append(f"GPU counters before native verify: {c0}")
    tot_p = tot_f = 0
    for name in PROBES:
        r = sp.run([str(SCRATCH / name)], capture_output=True, text=True, timeout=20)
        p, f = count_results(name, r.stdout)
        tot_p += p; tot_f += f
        line = f"[{'PASS' if f == 0 else 'FAIL'}] native {name:28s}: PASS={p:2d} FAIL={f:2d} (rc={r.returncode})"
        print(line); logs.append(line)
        assert f == 0, f"Native failure in {name}:\n{r.stdout}"
    tline = f"NATIVE TOTAL: PASS={tot_p} FAIL={tot_f}"
    print(tline); logs.append(tline)
    assert tot_p == 118 and tot_f == 0

    for i in range(20):
        r = sp.run([str(SCRATCH / "probe_ml_end2end")], capture_output=True, text=True, timeout=20)
        assert r.returncode == 0, f"Native stress iter {i} failed:\n{r.stdout}"
    sline = "[PASS] native 20x probe_ml_end2end stress: 20/20 PASS"
    print(sline); logs.append(sline)

    c1 = read_gpu_counters()
    assert c1 == c0, f"GPU counters changed: {c0} -> {c1}"
    gline = f"[PASS] GPU reset/timeout counters unchanged: {c1}"
    print(gline); logs.append(gline)

    (D238 / "tests/xe_v29_postinstall_native.log").write_text("\n".join(logs) + "\n")
    print("ALL NATIVE POST-INSTALL CHECKS PASSED.")


if __name__ == "__main__":
    main()
