#!/usr/bin/env python3
"""Read-only live v26 quantification (mirrors 228/measure_live_quant.py without modifying 228/)."""
from __future__ import annotations
import json, re, statistics, subprocess as sp, sys, time
from pathlib import Path

D229 = Path(__file__).resolve().parents[1]
WS = D229.parent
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
    for k in (
        "perf-rb-submits-rcs", "perf-rb-submits-ccs", "perf-rb-submits-bcs",
        "ctx1-slot-calls", "ctx1-slot-flush-ns", "ctx2-target",
        "rec-resets", "wake-timeout-count",
    ):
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
    frames_path = D229 / "benchmarks" / f"{label}_frames.txt"
    meta_path = D229 / "benchmarks" / f"{label}_meta.txt"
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
        if f_out:
            f_out.close()
        if f_err:
            f_err.close()

    dt_s = time.monotonic() - t0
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
        return round((diff * (0.5 ** u_shift)) / elapsed_s, 2)

    u_shift = e1[3]
    d_hits = s1["fw_grace_hits"] - s0["fw_grace_hits"]
    d_miss = s1["fw_grace_misses"] - s0["fw_grace_misses"]
    d_rel = s1["fw_grace_releases"] - s0["fw_grace_releases"]
    d_rcs = io1.get("perf-rb-submits-rcs", 0) - io0.get("perf-rb-submits-rcs", 0)
    d_bcs = io1.get("perf-rb-submits-bcs", 0) - io0.get("perf-rb-submits-bcs", 0)
    d_ccs = io1.get("perf-rb-submits-ccs", 0) - io0.get("perf-rb-submits-ccs", 0)

    return {
        "label": label,
        "duration_s": round(dt_s, 2),
        "sysctl_end": s1,
        "power_w": {
            "pkg_w": watts(e0[4], e1[4], u_shift, dt_s),
            "ia_cpu_w": watts(e0[5], e1[5], u_shift, dt_s),
            "gt_gpu_w": watts(e0[6], e1[6], u_shift, dt_s),
        },
        "gt_floor_mhz_samples": {
            "min": min(floors) if floors else None,
            "median": statistics.median(floors) if floors else None,
            "max": max(floors) if floors else None,
            "pct_at_1500": round(100.0 * sum(1 for x in floors if x >= 1500) / len(floors), 1) if floors else None,
            "raw": floors,
        },
        "gt_busy_pct_samples": {
            "min": min(busys) if busys else None,
            "median": statistics.median(busys) if busys else None,
            "max": max(busys) if busys else None,
            "raw": busys,
        },
        "temp_c": {"min": min(temps), "median": statistics.median(temps), "max": max(temps)} if temps else None,
        "submits": {
            "rcs": d_rcs, "bcs": d_bcs, "ccs": d_ccs,
            "rcs_per_s": round(d_rcs / dt_s, 1),
            "bcs_per_s": round(d_bcs / dt_s, 1),
            "bcs_share_pct": round(100.0 * d_bcs / max(d_rcs + d_bcs + d_ccs, 1), 1),
        },
        "fw_grace": {
            "grace_ms": s1["fw_grace_ms"],
            "hits": d_hits, "misses": d_miss, "releases": d_rel,
            "miss_rate_pct": round(100.0 * d_miss / max(d_hits + d_miss, 1), 1),
            "misses_per_s": round(d_miss / dt_s, 1),
        },
        "resets_delta": io1.get("rec-resets", 0) - io0.get("rec-resets", 0),
        "present_120hz": pres_stats,
    }


def main():
    print("Current debug.xepm sysctls:", json.dumps(read_sys()), flush=True)
    idle = sample_window("v26_live_current", 5.0, None)
    pres = sample_window("v26_live_present_120hz", 8.0, [str(D224 / "present"), "scroll"])
    out = {"current": idle, "present_120hz": pres}
    (D229 / "benchmarks/v26_live_diag.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2), flush=True)


if __name__ == "__main__":
    main()
