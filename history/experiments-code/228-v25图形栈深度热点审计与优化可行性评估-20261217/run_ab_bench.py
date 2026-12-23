#!/usr/bin/env python3
"""Run isolated A/B Metal interposer overhead microbenchmarks using env vars only (zero system edits)."""
from __future__ import annotations
import json, os, statistics, subprocess as sp, sys
from pathlib import Path

D228 = Path(__file__).resolve().parent
BIN = D228 / "bench_interposer_overhead"

MODES = [
    ("default_v25", {}),
    ("no_mq_pace", {"V9MTL_MQ_PACE": "0"}),
    ("no_hdr10sync", {"V9HDR10_SYNC_DISABLE": "1"}),
    ("no_mtl_no_hdr", {"V9MTL_INITFIX_DISABLE": "1", "V9HDR10_SYNC_DISABLE": "1"}),
]

def run_one(extra_env: dict[str, str]) -> dict:
    env = os.environ.copy()
    env.update(extra_env)
    r = sp.run([str(BIN)], env=env, capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError(f"bench failed rc={r.returncode}: {r.stderr.strip()}")
    return json.loads(r.stdout.strip())

def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    results = {}
    # Interleave modes across rounds to cancel thermal drift
    per_mode = {name: [] for name, _ in MODES}
    for rd in range(rounds):
        for name, extra in MODES:
            res = run_one(extra)
            per_mode[name].append(res)
            print(f"[round {rd+1}/{rounds}] {name:14s}: rp2000_sub={res['t1_rp2000']['sub_ms']:.1f}ms ({res['t1_rp2000']['cpu_ms']:.1f}ms CPU) "
                  f"blit+rp={res['t2_blit_rp1000']['sub_ms']:.1f}ms tex500={res['t3_tex500']['all_ms']:.1f}ms "
                  f"iosurf800={res['t4_iosurf800']['sub_ms']:.1f}ms mq4x400={res['t5_mq4x400']['all_ms']:.1f}ms", flush=True)

    summary = {}
    for name, runs in per_mode.items():
        summary[name] = {
            "t1_rp2000_sub_ms": round(statistics.median(x["t1_rp2000"]["sub_ms"] for x in runs), 2),
            "t1_rp2000_cpu_ms": round(statistics.median(x["t1_rp2000"]["cpu_ms"] for x in runs), 2),
            "t1_rp2000_all_ms": round(statistics.median(x["t1_rp2000"]["all_ms"] for x in runs), 2),
            "t2_blit_rp1000_sub_ms": round(statistics.median(x["t2_blit_rp1000"]["sub_ms"] for x in runs), 2),
            "t2_blit_rp1000_cpu_ms": round(statistics.median(x["t2_blit_rp1000"]["cpu_ms"] for x in runs), 2),
            "t2_blit_rp1000_all_ms": round(statistics.median(x["t2_blit_rp1000"]["all_ms"] for x in runs), 2),
            "t3_tex500_all_ms": round(statistics.median(x["t3_tex500"]["all_ms"] for x in runs), 2),
            "t3_tex500_cpu_ms": round(statistics.median(x["t3_tex500"]["cpu_ms"] for x in runs), 2),
            "t4_iosurf800_sub_ms": round(statistics.median(x["t4_iosurf800"]["sub_ms"] for x in runs), 2),
            "t4_iosurf800_cpu_ms": round(statistics.median(x["t4_iosurf800"]["cpu_ms"] for x in runs), 2),
            "t4_iosurf800_all_ms": round(statistics.median(x["t4_iosurf800"]["all_ms"] for x in runs), 2),
            "t5_mq4x400_all_ms": round(statistics.median(x["t5_mq4x400"]["all_ms"] for x in runs), 2),
            "t5_mq4x400_cpu_ms": round(statistics.median(x["t5_mq4x400"]["cpu_ms"] for x in runs), 2),
            "raw": runs,
        }
    (D228 / "ab_interposer_results.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print("\n=== MEDIAN SUMMARY ===")
    for name, s in summary.items():
        clean = {k: v for k, v in s.items() if k != "raw"}
        print(f"{name:14s}: {json.dumps(clean)}")

if __name__ == "__main__":
    main()
