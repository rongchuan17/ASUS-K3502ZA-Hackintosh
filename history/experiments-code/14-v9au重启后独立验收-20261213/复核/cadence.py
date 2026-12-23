"""Controlled P1-D1 60fps@120Hz cadence A/B test across live, disabled, candidate v9au, and phase-locked modes."""
import csv, json, math, os, statistics, subprocess
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
DIAG = BASE / "diag-d1-cadence"
EVIDENCE = BASE / "evidence"
BIN_PRESENT = DIAG / "present_bin"
BIN_PROBE = DIAG / "cadence_probe_bin"

X24 = str(BASE / "userland-libxedrv-v24/libxedrv.dylib")
V411 = str(BASE / "userland-v9mtlinitfix-v411/libv9mtlinitfix.dylib")
V46 = str(BASE / "userland-v9hdr10sync-v46/libv9hdr10sync.dylib")


def pct(xs, q):
    s = sorted(xs)
    return round(s[min(len(s) - 1, max(0, math.ceil(q * len(s)) - 1))], 3)


def analyze_csv(text, target_phases, skip=0.5):
    lines = text.splitlines()
    hdr = next(l for l in lines if l.startswith("# n="))
    rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(l for l in lines if not l.startswith("#"))]
    res = {"header": hdr, "phases": {}}
    period_ms = 1000.0 / 120.0
    for ph, label in target_phases.items():
        part = [r for r in rows if int(r["phase"]) == ph]
        if not part:
            continue
        t0, t1 = part[0]["tick"] + skip, part[-1]["tick"] - 0.1
        sub_rows = [r for r in part if t0 <= r["tick"] <= t1 and r["submit"] > 0 and r["shown"] > 0]
        if len(sub_rows) < 10:
            continue
        gaps = [1000.0 * (b["shown"] - a["shown"]) for a, b in zip(sub_rows, sub_rows[1:])]
        sub_gaps = [1000.0 * (b["submit"] - a["submit"]) for a, b in zip(sub_rows, sub_rows[1:])]
        lag = [1000.0 * (r["shown"] - r["tick"]) for r in sub_rows]
        phase_mod = [((1000.0 * r["shown"]) % period_ms) for r in sub_rows]
        hist = Counter(round(g / period_ms) for g in gaps)
        res["phases"][label] = {
            "frames": len(sub_rows),
            "gaps": len(gaps),
            "cycles": {str(k): v for k, v in sorted(hist.items())},
            "exact_2cycle_pct": round(100.0 * hist.get(2, 0) / len(gaps), 2),
            "mean_gap_ms": round(statistics.mean(gaps), 3),
            "gap_p50_ms": pct(gaps, 0.50),
            "gap_p95_ms": pct(gaps, 0.95),
            "gap_p99_ms": pct(gaps, 0.99),
            "sub_gap_p99_ms": pct(sub_gaps, 0.99),
            "tick_to_shown_p50_ms": pct(lag, 0.50),
            "tick_to_shown_p95_ms": pct(lag, 0.95),
            "mod_8_33ms_mean": round(statistics.mean(phase_mod), 3),
            "mod_8_33ms_stdev": round(statistics.stdev(phase_mod), 3),
        }
    return res


import sys
e=BASE/'证据'
for i,phase in enumerate([2],start=4) if len(sys.argv)>2 else enumerate([0,2,2,0]):
 out=subprocess.check_output([Path(sys.argv[1])/'cadence_probe','3','0','30',str(phase)],text=True,timeout=46)
 (e/f'cadence-{i}.csv').write_text(out)
 print(i,phase,analyze_csv(out,{phase:str(phase)}),flush=True)
