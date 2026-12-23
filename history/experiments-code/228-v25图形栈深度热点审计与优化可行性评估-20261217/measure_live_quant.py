#!/usr/bin/env python3
"""Read-only live quantification of v25 idle vs light 120Hz GT floor, power, ForceWake misses, and RCS/BCS rates.
Also runs a pre-warmed 5-round interleaved A/B Metal interposer overhead benchmark (zero system changes).
"""
from __future__ import annotations
import json, os, re, statistics, subprocess as sp, sys, time
from pathlib import Path

D228 = Path(__file__).resolve().parent
WS = D228.parent
D224 = WS / "224-v25呈现与稳定性验收-20261217"
sys.path.insert(0, str(D224))
import analyze, energy  # noqa: E402

SYSCTLS = [
    "debug.xepm.gt_adaptive",
    "debug.xepm.gt_min_mhz",
    "debug.xepm.gt_cur_floor_mhz",
    "debug.xepm.gt_busy_pct",
    "debug.xepm.fw_grace_ms",
    "debug.xepm.fw_grace_hits",
    "debug.xepm.fw_grace_misses",
    "debug.xepm.fw_grace_releases",
    "debug.xepm.async_defers",
    "debug.xepm.rcs_single_el_blocks",
    "debug.xepm.bcs_idlw",
    "debug.xepm.epp",
]

def read_sys() -> dict:
    out = {}
    for k in SYSCTLS:
        r = sp.run(["/usr/sbin/sysctl", "-n", k], capture_output=True, text=True)
        v = r.stdout.strip()
        out[k.split(".")[-1]] = int(v) if v.lstrip("-").isdigit() else v
    return out

def read_ioreg_submits() -> dict:
    r = sp.run(["/usr/sbin/ioreg", "-lw0"], capture_output=True, text=True)
    out = {}
    for k in ("perf-rb-submits-rcs", "perf-rb-submits-ccs", "perf-rb-submits-bcs", "ctx1-slot-repairs", "ctx2-target", "rec-resets", "wake-timeout-count"):
        m = re.search(rf'"xe-{re.escape(k)}" = (\d+)', r.stdout)
        if m:
            out[k] = int(m.group(1))
    return out

def sample_window(label: str, dur_s: float, cmd: list[str] | None = None) -> dict:
    s0 = read_sys()
    io0 = read_ioreg_submits()
    e0 = energy.getenergy()
    t0 = time.monotonic()

    floors, busys, temps = [], [], []
    proc = None
    frames_path = D228 / f"{label}_frames.txt"
    meta_path = D228 / f"{label}_meta.txt"
    f_out = f_err = None
    try:
        if cmd:
            f_out = frames_path.open("w")
            f_err = meta_path.open("w")
            proc = sp.Popen(cmd, stdout=f_out, stderr=f_err)
        while True:
            if proc is not None:
                if proc.poll() is not None:
                    break
                if time.monotonic() - t0 > max(dur_s, 15.0):
                    proc.terminate()
                    break
            elif time.monotonic() - t0 >= dur_s:
                break
            sn = read_sys()
            en = energy.getenergy()
            floors.append(sn["gt_cur_floor_mhz"])
            busys.append(sn["gt_busy_pct"])
            temps.append(en[2])
            time.sleep(0.2)
        if proc is not None:
            proc.wait(timeout=5)
    finally:
        if f_out: f_out.close()
        if f_err: f_err.close()

    dt = time.monotonic() - t0
    s1 = read_sys()
    io1 = read_ioreg_submits()
    e1 = energy.getenergy()

    pres_stats = None
    if cmd and frames_path.is_file():
        try:
            rows = [analyze.Row(*map(float, l.split())) for l in frames_path.read_text().splitlines() if l.strip()]
            if len(rows) > 80:
                pres_stats = analyze.measure(rows[60:], 120.0)
                pres_stats.pop("long", None)
        except Exception as exc:
            pres_stats = {"error": str(exc)}

    def watts(raw0, raw1, u_shift, elapsed_s):
        if elapsed_s <= 0:
            return None
        diff = raw1 - raw0 if raw1 >= raw0 else ((1 << 32) + raw1 - raw0)
        joules = diff * (0.5 ** u_shift)
        return round(joules / elapsed_s, 2)

    u_shift = e1[3]
    pkg_w = watts(e0[4], e1[4], u_shift, dt)
    ia_w = watts(e0[5], e1[5], u_shift, dt)
    gt_w = watts(e0[6], e1[6], u_shift, dt)
    d_hits = s1["fw_grace_hits"] - s0["fw_grace_hits"]
    d_miss = s1["fw_grace_misses"] - s0["fw_grace_misses"]
    d_rel = s1["fw_grace_releases"] - s0["fw_grace_releases"]
    d_rcs = io1.get("perf-rb-submits-rcs", 0) - io0.get("perf-rb-submits-rcs", 0)
    d_bcs = io1.get("perf-rb-submits-bcs", 0) - io0.get("perf-rb-submits-bcs", 0)
    d_ccs = io1.get("perf-rb-submits-ccs", 0) - io0.get("perf-rb-submits-ccs", 0)

    return {
        "label": label,
        "duration_s": round(dt, 2),
        "power_w": {"pkg_w": pkg_w, "ia_cpu_w": ia_w, "gt_gpu_w": gt_w},
        "raw_energy_before": e0,
        "raw_energy_after": e1,
        "gt_floor_mhz_samples": {
            "min": min(floors) if floors else None,
            "median": statistics.median(floors) if floors else None,
            "max": max(floors) if floors else None,
            "pct_at_1500": round(100.0 * sum(1 for x in floors if x >= 1500) / len(floors), 1) if floors else None,
        },
        "gt_busy_pct_samples": {
            "min": min(busys) if busys else None,
            "median": statistics.median(busys) if busys else None,
            "max": max(busys) if busys else None,
        },
        "temp_c": {"min": min(temps), "median": statistics.median(temps), "max": max(temps)} if temps else None,
        "submits": {
            "rcs": d_rcs, "bcs": d_bcs, "ccs": d_ccs,
            "rcs_per_s": round(d_rcs / dt, 1),
            "bcs_per_s": round(d_bcs / dt, 1),
            "bcs_share_pct": round(100.0 * d_bcs / max(d_rcs + d_bcs + d_ccs, 1), 1),
        },
        "fw_grace": {
            "grace_ms": s1["fw_grace_ms"],
            "hits": d_hits, "misses": d_miss, "releases": d_rel,
            "miss_rate_pct": round(100.0 * d_miss / max(d_hits + d_miss, 1), 1),
            "misses_per_s": round(d_miss / dt, 1),
        },
        "resets_delta": io1.get("rec-resets", 0) - io0.get("rec-resets", 0),
        "present_120hz": pres_stats,
    }

def run_warm_ab(rounds: int = 5) -> dict:
    bin_p = D228 / "bench_interposer_overhead"
    modes = [
        ("default_v25", {}),
        ("no_hdr10sync", {"V9HDR10_SYNC_DISABLE": "1"}),
        ("no_mtl_no_hdr", {"V9MTL_INITFIX_DISABLE": "1", "V9HDR10_SYNC_DISABLE": "1"}),
    ]
    # Dedicated warm-up (discarded) so GT/CPU clocks & caches are steady
    sp.run([str(bin_p)], capture_output=True, timeout=30)
    per_mode = {m: [] for m, _ in modes}
    for rd in range(rounds):
        for name, extra in modes:
            env = os.environ.copy()
            env.update(extra)
            r = sp.run([str(bin_p)], env=env, capture_output=True, text=True, timeout=30)
            if r.returncode != 0:
                raise RuntimeError(f"{name} failed: {r.stderr}")
            per_mode[name].append(json.loads(r.stdout.strip()))
    summary = {}
    for name, runs in per_mode.items():
        summary[name] = {
            "t1_rp2000_sub_ms": round(statistics.median(x["t1_rp2000"]["sub_ms"] for x in runs), 2),
            "t1_rp2000_cpu_ms": round(statistics.median(x["t1_rp2000"]["cpu_ms"] for x in runs), 2),
            "t2_blit_rp1000_sub_ms": round(statistics.median(x["t2_blit_rp1000"]["sub_ms"] for x in runs), 2),
            "t2_blit_rp1000_cpu_ms": round(statistics.median(x["t2_blit_rp1000"]["cpu_ms"] for x in runs), 2),
            "t3_tex500_all_ms": round(statistics.median(x["t3_tex500"]["all_ms"] for x in runs), 2),
            "t3_tex500_cpu_ms": round(statistics.median(x["t3_tex500"]["cpu_ms"] for x in runs), 2),
            "t4_iosurf800_sub_ms": round(statistics.median(x["t4_iosurf800"]["sub_ms"] for x in runs), 2),
            "t4_iosurf800_cpu_ms": round(statistics.median(x["t4_iosurf800"]["cpu_ms"] for x in runs), 2),
            "t5_mq4x400_all_ms": round(statistics.median(x["t5_mq4x400"]["all_ms"] for x in runs), 2),
            "t5_mq4x400_cpu_ms": round(statistics.median(x["t5_mq4x400"]["cpu_ms"] for x in runs), 2),
        }
    return {"rounds": rounds, "median": summary, "raw": per_mode}

def main():
    print("[1/3] Sampling 6s desktop idle...", flush=True)
    idle = sample_window("live_idle", 6.0, None)
    print("[2/3] Sampling light 120Hz present scroll...", flush=True)
    pres = sample_window("live_present_120hz", 8.0, [str(D224 / "present"), "scroll"])
    print("[3/3] Running warm 5-round A/B interposer microbenchmark...", flush=True)
    ab = run_warm_ab(5)

    out = {"idle": idle, "present_120hz": pres, "warm_ab": ab}
    (D228 / "live_quantification.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    # Print compact view
    compact = {
        "idle": {k: v for k, v in idle.items() if k not in ("raw_energy_before", "raw_energy_after")},
        "present_120hz": {k: v for k, v in pres.items() if k not in ("raw_energy_before", "raw_energy_after")},
        "warm_ab_median": ab["median"],
    }
    print(json.dumps(compact, indent=2), flush=True)

if __name__ == "__main__":
    main()
