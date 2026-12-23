#!/usr/bin/env python3
"""Read-only 12-second profiler for Safari / WebKit.WebContent / WebKit.GPU / WindowServer + GPU counters.

Never modifies any system or browser files, and never accesses browser cookies, history, or DOM.
"""
from __future__ import annotations

import json
import re
import subprocess as sp
import sys
import time
from datetime import datetime
from pathlib import Path

D227 = Path(__file__).resolve().parent
WS = D227.parent
D224 = WS / "224-v25呈现与稳定性验收-20261217"
sys.path.insert(0, str(D224))
import energy  # noqa: E402

SYSCTL_KEYS = [
    "debug.xepm.single_el_blocks",
    "debug.xepm.rcs_single_el_blocks",
    "debug.xepm.async_defers",
    "debug.xepm.async_ccs_defers",
    "debug.xepm.async_hw_waits",
    "debug.xepm.csb_sem_fix_n",
    "debug.xepm.csb_sem_fix_bcs",
]


def read_ps() -> list[dict]:
    r = sp.run(["/bin/ps", "-Ao", "pid=,pcpu=,rss=,time=,comm="], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ps failed (rc={r.returncode}): {r.stderr.strip()}")
    rows = []
    for ln in r.stdout.splitlines():
        parts = ln.strip().split(None, 4)
        if len(parts) < 5:
            continue
        pid, pcpu, rss, cputime, comm = parts
        base = Path(comm).name
        if any(k in base for k in ("WindowServer", "Safari", "WebKit.WebContent", "WebKit.GPU")):
            # parse mm:ss.cc or h:mm:ss
            tsec = 0.0
            try:
                tp = cputime.split(":")
                if len(tp) == 2:
                    tsec = int(tp[0]) * 60 + float(tp[1])
                elif len(tp) == 3:
                    tsec = int(tp[0]) * 3600 + int(tp[1]) * 60 + float(tp[2])
            except Exception:
                pass
            rows.append({
                "pid": int(pid),
                "pcpu": float(pcpu),
                "rss_mb": round(int(rss) / 1024.0, 1),
                "cputime_s": round(tsec, 2),
                "name": base,
            })
    return rows


def read_gpu_counters() -> dict:
    r = sp.run(["/usr/sbin/ioreg", "-lw0"], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError("ioreg returned empty/error")
    out = {}
    want = {
        "perf-rb-submits-rcs", "perf-rb-submits-ccs", "perf-rb-submits-bcs",
        "rec-resets", "wake-timeout-count", "bcs5-count", "csb-sem-fix-bcs",
        "csb-invalid-bank-guards",
    }
    for k, v in re.findall(r'"xe-([^"]+)" = (\d+)', r.stdout):
        if k in want:
            out[k] = int(v)
    for k in SYSCTL_KEYS:
        p = sp.run(["/usr/sbin/sysctl", "-n", k], capture_output=True, text=True)
        if p.returncode == 0 and p.stdout.strip().isdigit():
            out[k.split(".")[-1]] = int(p.stdout.strip())
    return out


def top_stack_lines(sample_path: Path, max_lines: int = 35) -> list[str]:
    if not sample_path.is_file():
        return []
    txt = sample_path.read_text(errors="replace").splitlines()
    in_sort = False
    out = []
    for ln in txt:
        if ln.startswith("Sort by top of stack"):
            in_sort = True
            continue
        if in_sort:
            if ln.startswith("Binary Images:"):
                break
            if ln.strip():
                out.append(ln)
            if len(out) >= max_lines:
                break
    return out


def main():
    dur = float(sys.argv[1]) if len(sys.argv) > 1 else 12.0
    # Fail fast before sleeping if sandbox blocks ps/ioreg
    ps0 = read_ps()
    gpu0 = read_gpu_counters()
    e0 = energy.getenergy()

    ts = datetime.now().strftime("%H%M%S")
    out_dir = D227 / f"capture_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[capture_{ts}] STARTED ({dur:.0f}s). Please scroll p.t-baozi.cc/torrents.php in Safari NOW!", flush=True)
    t_start = time.monotonic()

    timeline = []
    cputime_start = {r["pid"]: r["cputime_s"] for r in ps0}
    sample_procs = []
    sampled_pids = set()

    while True:
        elapsed = time.monotonic() - t_start
        if elapsed >= dur:
            break
        cur = read_ps()
        e_now = energy.getenergy()
        timeline.append({
            "t": round(elapsed, 2),
            "temp_c": e_now[2],
            "procs": [
                {"pid": r["pid"], "name": r["name"], "pcpu": r["pcpu"], "cputime_s": r["cputime_s"]}
                for r in cur
                if r["pcpu"] >= 1.0 or r["name"] in ("WindowServer", "com.apple.WebKit.GPU", "Safari")
            ],
        })

        # At t >= 3.5s, launch 4-second `sample` on hottest WebContent + WebKit.GPU
        if elapsed >= 3.5 and not sample_procs:
            wc = [r for r in cur if r["name"] == "com.apple.WebKit.WebContent"]
            wc.sort(key=lambda r: (r["cputime_s"] - cputime_start.get(r["pid"], r["cputime_s"]), r["pcpu"]), reverse=True)
            gpu_p = [r for r in cur if r["name"] == "com.apple.WebKit.GPU"]
            safari_p = [r for r in cur if r["name"] == "Safari"]

            targets = []
            if wc:
                targets.append(("webcontent_hot", wc[0]["pid"]))
                if len(wc) > 1 and (wc[1]["pcpu"] >= 5.0 or (wc[1]["cputime_s"] - cputime_start.get(wc[1]["pid"], wc[1]["cputime_s"])) > 0.2):
                    targets.append(("webcontent_2", wc[1]["pid"]))
            if gpu_p:
                targets.append(("webkit_gpu", gpu_p[0]["pid"]))
            if safari_p:
                targets.append(("safari", safari_p[0]["pid"]))

            for label, pid in targets:
                if pid in sampled_pids:
                    continue
                sampled_pids.add(pid)
                sf = out_dir / f"sample_{label}_{pid}.txt"
                p = sp.Popen(["/usr/bin/sample", str(pid), "4", "1", "-file", str(sf)],
                             stdout=sp.PIPE, stderr=sp.PIPE, text=True)
                sample_procs.append((label, pid, sf, p))
                print(f"[capture_{ts}] Sampling {label} (pid={pid}) for 4s...", flush=True)

        time.sleep(0.5)

    for label, pid, sf, p in sample_procs:
        try:
            p.communicate(timeout=10)
        except sp.TimeoutExpired:
            p.kill()
            p.communicate()

    ps1 = read_ps()
    gpu1 = read_gpu_counters()
    e1 = energy.getenergy()
    total_dt = time.monotonic() - t_start

    # Compute CPU deltas per PID
    by_pid0 = {r["pid"]: r for r in ps0}
    cpu_deltas = []
    for r in ps1:
        prev = by_pid0.get(r["pid"])
        dc = round(r["cputime_s"] - (prev["cputime_s"] if prev else 0.0), 2)
        peaks = [
            p["pcpu"]
            for tick in timeline
            for p in tick["procs"]
            if p["pid"] == r["pid"]
        ]
        cpu_deltas.append({
            "pid": r["pid"],
            "name": r["name"],
            "rss_mb": r["rss_mb"],
            "cpu_delta_s": dc,
            "avg_cpu_pct": round(dc / total_dt * 100.0, 1) if total_dt > 0 else 0.0,
            "peak_pcpu": max(peaks) if peaks else r["pcpu"],
        })
    cpu_deltas.sort(key=lambda x: (x["cpu_delta_s"], x["peak_pcpu"]), reverse=True)

    gpu_deltas = {k: gpu1[k] - gpu0.get(k, 0) for k in sorted(gpu1)}
    pkg_w = round((e1[0] - e0[0]) / total_dt, 2) if total_dt > 0 else None
    gt_w = round((e1[1] - e0[1]) / total_dt, 2) if total_dt > 0 else None

    stacks = {}
    for label, pid, sf, _ in sample_procs:
        stacks[f"{label}_{pid}"] = top_stack_lines(sf, 25)

    report = {
        "capture_dir": str(out_dir),
        "duration_s": round(total_dt, 2),
        "pkg_avg_w": pkg_w,
        "gt_avg_w": gt_w,
        "temp_max_c": max((t["temp_c"] for t in timeline), default=e1[2]),
        "gpu_deltas": gpu_deltas,
        "gpu_rates_per_s": {
            "rcs_per_s": round(gpu_deltas.get("perf-rb-submits-rcs", 0) / total_dt, 1),
            "ccs_per_s": round(gpu_deltas.get("perf-rb-submits-ccs", 0) / total_dt, 1),
            "bcs_per_s": round(gpu_deltas.get("perf-rb-submits-bcs", 0) / total_dt, 1),
        },
        "process_cpu_summary": cpu_deltas,
        "top_of_stack": stacks,
    }
    (out_dir / "summary.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "timeline.json").write_text(json.dumps(timeline, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
