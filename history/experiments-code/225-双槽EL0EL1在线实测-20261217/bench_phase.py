#!/usr/bin/env python3
"""Run one controlled multi-context (120Hz present + concurrent Metal workers) phase
under the currently active debug.xepm.* sysctl state. Never modifies EFI or system files."""
from pathlib import Path
import json, math, os, re, statistics, subprocess as sp, sys, time

DIR = Path(__file__).resolve().parent
WS = DIR.parent
D224 = WS / "224-v25呈现与稳定性验收-20261217"
sys.path.insert(0, str(D224))
import analyze, energy, health

SYSCTL_KEYS = [
    "debug.xepm.single_el",
    "debug.xepm.rcs_single_el",
    "debug.xepm.async_idle",
    "debug.xepm.async_ccs",
    "debug.xepm.single_el_blocks",
    "debug.xepm.rcs_single_el_blocks",
    "debug.xepm.rcs_el1_seen",
    "debug.xepm.async_defers",
    "debug.xepm.async_ccs_defers",
    "debug.xepm.async_hw_waits",
    "debug.xepm.wait_pri_wins",
    "debug.xepm.csb_sem_fix_n",
    "debug.xepm.csb_sem_fix_bcs",
    "debug.xepm.rec_801_seen",
]

def read_sysctls():
    out = {}
    for k in SYSCTL_KEYS:
        p = sp.run(["/usr/sbin/sysctl", "-n", k], capture_output=True, text=True)
        out[k.split(".")[-1]] = int(p.stdout.strip()) if p.returncode == 0 and p.stdout.strip().lstrip("-").isdigit() else p.stdout.strip()
    return out

def ws_cpu():
    p = sp.run(["/bin/ps", "-Ao", "comm,%cpu"], capture_output=True, text=True)
    for ln in p.stdout.splitlines():
        if "WindowServer" in ln:
            parts = ln.strip().split()
            try:
                return float(parts[-1])
            except Exception:
                pass
    return None

def run_phase(tag, run_burst=True):
    out = DIR / tag
    if out.exists():
        raise FileExistsError(f"Output dir already exists: {out}")
    out.mkdir(parents=True)

    sys_before = read_sysctls()
    h_before = health.snapshot(out / "before.json")
    print(f"[{tag}] sysctl before: single_el={sys_before['single_el']} rcs_single_el={sys_before['rcs_single_el']} async_idle={sys_before['async_idle']}", flush=True)

    # Brief thermal check (avoid starting above 82C)
    for _ in range(40):
        t = energy.getenergy()[2]
        if t <= 82:
            break
        time.sleep(0.25)

    # Part 1: 120Hz present scroll + 2 concurrent separate-process Metal workers
    ws_samples = []
    temps = []
    w_procs = []
    p_frames = (out / "frames").open("w")
    p_meta = (out / "meta").open("w")
    try:
        for i in range(2):
            w_procs.append(sp.Popen([str(DIR / "worker"), "4.8", str(i)], stdout=sp.PIPE, stderr=sp.PIPE, text=True))
        time.sleep(0.15)
        pres = sp.Popen([str(D224 / "present"), "scroll"], stdout=p_frames, stderr=p_meta)
        t0 = time.monotonic()
        aborted = None
        while pres.poll() is None:
            e = energy.getenergy()
            temps.append(e[2])
            c = ws_cpu()
            if c is not None:
                ws_samples.append(c)
            if e[2] >= 94:
                aborted = f"thermal_abort_{e[2]}C"
                pres.terminate()
                break
            if time.monotonic() - t0 > 15:
                aborted = "present_timeout_15s"
                pres.terminate()
                break
            time.sleep(0.15)
        pres.wait(timeout=5)
        worker_results = []
        for idx, wp in enumerate(w_procs):
            try:
                so, se = wp.communicate(timeout=10)
            except sp.TimeoutExpired:
                wp.kill()
                so, se = wp.communicate()
                aborted = aborted or f"worker_{idx}_timeout"
            worker_results.append({"rc": wp.returncode, "stdout": so.strip(), "stderr": se.strip()})
    finally:
        p_frames.close()
        p_meta.close()

    # Part 2: Optional 6-second 3-process heavy multi-context burst (RCS+BCS+CCS)
    burst_results = []
    if run_burst and not aborted:
        b_procs = [sp.Popen([str(DIR / "worker"), "6.0", str(10 + i)], stdout=sp.PIPE, stderr=sp.PIPE, text=True) for i in range(3)]
        t0 = time.monotonic()
        while any(bp.poll() is None for bp in b_procs):
            e = energy.getenergy()
            temps.append(e[2])
            if e[2] >= 95:
                aborted = f"burst_thermal_abort_{e[2]}C"
                for bp in b_procs:
                    if bp.poll() is None:
                        bp.terminate()
                break
            if time.monotonic() - t0 > 15:
                aborted = "burst_timeout_15s"
                for bp in b_procs:
                    if bp.poll() is None:
                        bp.kill()
                break
            time.sleep(0.2)
        for idx, bp in enumerate(b_procs):
            so, se = bp.communicate(timeout=5)
            burst_results.append({"rc": bp.returncode, "stdout": so.strip(), "stderr": se.strip()})

    time.sleep(1.1)
    sys_after = read_sysctls()
    h_after = health.snapshot(out / "after.json")

    # Parse presentation frames if present finished cleanly
    pres_stats = None
    try:
        rows = [analyze.Row(*map(float, l.split())) for l in (out / "frames").read_text().splitlines() if l.strip()]
        if len(rows) > 80:
            pres_stats = analyze.measure(rows[60:], 120.0)
            pres_stats.pop("long", None)
    except Exception as exc:
        pres_stats = {"parse_error": str(exc)}

    deltas = {}
    for k in sys_before:
        if isinstance(sys_before[k], int) and isinstance(sys_after[k], int):
            deltas[k] = sys_after[k] - sys_before[k]

    counter_deltas = {}
    for k in [
        "perf-rb-submits-rcs", "perf-rb-submits-ccs", "perf-rb-submits-bcs",
        "rec-resets", "gpu-reset-diag-count", "csb-invalid-bank-guards",
        "wake-timeout-count", "bcs5-count", "bcs5-expired", "stranded-wakes",
        "rcs-single-el-blocks", "rcs-el1-seen", "csb-sem-fix-n", "csb-sem-fix-bcs",
    ]:
        if k in h_before["counters"] and k in h_after["counters"]:
            counter_deltas[k] = h_after["counters"][k] - h_before["counters"][k]

    summary = {
        "tag": tag,
        "aborted": aborted,
        "sysctl_before": sys_before,
        "sysctl_after": sys_after,
        "sysctl_deltas": deltas,
        "counter_deltas": counter_deltas,
        "health_before_notes": h_before["notes"],
        "health_after_notes": h_after["notes"],
        "gpu_restarts_before": h_before["reports"],
        "gpu_restarts_after": h_after["reports"],
        "ws_cpu_median": round(statistics.median(ws_samples), 2) if ws_samples else None,
        "ws_cpu_max": round(max(ws_samples), 2) if ws_samples else None,
        "temp_max_c": max(temps) if temps else None,
        "present_120hz": pres_stats,
        "workers_with_present": worker_results,
        "burst_3x_workers": burst_results,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2), flush=True)

if __name__ == "__main__":
    tag = sys.argv[1]
    run_burst = ("--no-burst" not in sys.argv[2:])
    run_phase(tag, run_burst=run_burst)
