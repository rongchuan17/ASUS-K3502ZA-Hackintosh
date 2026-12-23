#!/usr/bin/env python3
"""Read-only live stutter diagnostic for K3502ZA v26."""
import datetime as dt
import re
import subprocess as sp
import time
from pathlib import Path

KEYS = [
    "gt-adaptive", "gt-cur-floor-mhz", "gt-busy-pct",
    "gt-freq-apple", "gt-freq-n",
    "fw-grace-ms", "fw-grace-hits", "fw-grace-misses", "fw-grace-releases",
    "fw-grace-flushes", "fw-hold-render-ms", "fw-hold-blitter-ms",
    "fw-count", "fw-active-submitters", "fw-underflow", "fw-leakdrops",
    "perf-rb-submits-rcs", "perf-rb-submits-ccs", "perf-rb-submits-bcs",
    "ctx1-init-calls", "ctx1-init-flush-ns", "ctx1-slot-calls", "ctx1-slot-flush-ns",
    "ctx2-target", "ctx2-guard", "ctx2-changed", "ctx2-header", "ctx2-unmapped", "ctx2-different",
    "rec-resets", "wake-timeout-count", "gpu-reset-diag-count", "stranded-wakes",
    "bcs5-count", "bcs5-expired", "csb-invalid-bank-guards",
]


def sample_ioreg():
    raw = sp.check_output(["/usr/sbin/ioreg", "-lw0"], text=True, errors="replace", timeout=20)
    nums = {k: int(v) for k, v in re.findall(r'"xe-([^"]+)" = (\d+)', raw)}
    # Also grab Apple GPU Accelerator PerformanceStatistics if present
    perf = {}
    m = re.search(r'"PerformanceStatistics" = \{([^}]+)\}', raw)
    if m:
        for k, v in re.findall(r'"([^"]+)"=(\d+)', m.group(1)):
            perf[k] = int(v)
    return nums, perf


def main():
    print("=== 1. System Load, Power & Thermal ===")
    for cmd in [
        ["/usr/bin/uptime"],
        ["/usr/bin/pmset", "-g", "batt"],
        ["/usr/bin/pmset", "-g", "therm"],
        ["/usr/bin/memory_pressure", "-Q"],
    ]:
        p = sp.run(cmd, capture_output=True, text=True)
        print(f"$ {' '.join(cmd)}")
        print((p.stdout + p.stderr).strip())

    print("\n=== 2. Top 15 CPU Processes ===")
    p = sp.run(["/bin/ps", "-Arco", "pid,%cpu,%mem,comm"], capture_output=True, text=True)
    for ln in p.stdout.splitlines()[:16]:
        print(ln)

    print("\n=== 3. 5-Second Live GPU Telemetry Delta (1s interval) ===")
    samples = []
    for i in range(6):
        t0 = time.monotonic()
        nums, perf = sample_ioreg()
        samples.append((t0, nums, perf))
        if i == 0:
            print("Initial PerformanceStatistics:", perf)
            print("Initial key counters:", {k: nums.get(k) for k in KEYS if k in nums})
            # Check any other gt/freq/flip/idle keys
            extra_gt = {k: v for k, v in sorted(nums.items()) if any(x in k for x in ("gt", "freq", "flip", "idle", "emr", "cursor", "sleep", "wait", "hang", "stall", "preempt"))}
            print("All GT/freq/flip/idle/wait keys:", extra_gt)
        else:
            dt_s = samples[i][0] - samples[i - 1][0]
            prev, cur = samples[i - 1][1], samples[i][1]
            prev_p, cur_p = samples[i - 1][2], samples[i][2]
            rcs = (cur.get("perf-rb-submits-rcs", 0) - prev.get("perf-rb-submits-rcs", 0)) / dt_s
            bcs = (cur.get("perf-rb-submits-bcs", 0) - prev.get("perf-rb-submits-bcs", 0)) / dt_s
            ccs = (cur.get("perf-rb-submits-ccs", 0) - prev.get("perf-rb-submits-ccs", 0)) / dt_s
            fwh = (cur.get("fw-grace-hits", 0) - prev.get("fw-grace-hits", 0)) / dt_s
            fwm = (cur.get("fw-grace-misses", 0) - prev.get("fw-grace-misses", 0)) / dt_s
            fwr = (cur.get("fw-grace-releases", 0) - prev.get("fw-grace-releases", 0)) / dt_s
            fw_ren_ms = (cur.get("fw-hold-render-ms", 0) - prev.get("fw-hold-render-ms", 0)) / dt_s
            fw_blt_ms = (cur.get("fw-hold-blitter-ms", 0) - prev.get("fw-hold-blitter-ms", 0)) / dt_s
            gt_f = cur.get("gt-cur-floor-mhz")
            gt_b = cur.get("gt-busy-pct")
            dev_util = cur_p.get("Device Utilization %", cur_p.get("GPU Activity(%)", "NA"))
            ren_util = cur_p.get("Renderer Utilization %", "NA")
            print(
                f"t+{i}s: floor={gt_f}MHz busy={gt_b}% | rcs={rcs:.0f}/s bcs={bcs:.0f}/s ccs={ccs:.0f}/s | "
                f"fw_hit={fwh:.0f}/s fw_miss={fwm:.0f}/s fw_rel={fwr:.0f}/s holdR={fw_ren_ms:.0f}ms/s holdB={fw_blt_ms:.0f}ms/s | "
                f"devUtil={dev_util} renUtil={ren_util}"
            )
        if i < 5:
            time.sleep(max(0.0, 1.0 - (time.monotonic() - t0)))

    print("\n=== 4. Recent DiagnosticReports (last 30m) ===")
    cutoff = time.time() - 1800
    diag_dir = Path("/Library/Logs/DiagnosticReports")
    if diag_dir.is_dir():
        recent = [p for p in sorted(diag_dir.iterdir()) if p.is_file() and p.stat().st_mtime >= cutoff]
        print(f"Count={len(recent)}")
        for p in recent[-15:]:
            print(" ", dt.datetime.fromtimestamp(p.stat().st_mtime).isoformat(), p.name)

    print("\n=== 5. Recent Kernel / NootedGreen / WindowServer Log Warnings (last 10m) ===")
    p = sp.run(
        [
            "/usr/bin/log", "show", "--last", "10m", "--style", "compact",
            "--predicate",
            '(process == "kernel" AND (eventMessage CONTAINS "ngreen" OR eventMessage CONTAINS "Intel" OR eventMessage CONTAINS "CTX" OR eventMessage CONTAINS "HANG" OR eventMessage CONTAINS "reset" OR eventMessage CONTAINS "timeout" OR eventMessage CONTAINS "GT" OR eventMessage CONTAINS "FW")) '
            'OR (process == "WindowServer" AND (messageType >= 16 OR eventMessage CONTAINS "drop" OR eventMessage CONTAINS "stall" OR eventMessage CONTAINS "timeout" OR eventMessage CONTAINS "commit"))',
        ],
        capture_output=True, text=True, timeout=25,
    )
    lines = p.stdout.splitlines()
    print(f"Matched log lines: {len(lines)}")
    for ln in lines[-35:]:
        print(" ", ln)


if __name__ == "__main__":
    main()
