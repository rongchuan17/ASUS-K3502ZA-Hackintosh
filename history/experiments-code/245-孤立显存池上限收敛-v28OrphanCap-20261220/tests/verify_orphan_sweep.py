#!/usr/bin/env python3
"""Live post-reboot verification of XE-ORPHANCAP 60-second SysMemory orphan pool sweep."""
import json
from pathlib import Path
import re
import subprocess as sp
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tests/test_orphan_sweep_live"

KEYS = [
    "orphanedReusableSysMemoryBytes",
    "orphanedReusableSysMemoryCount",
    "orphanedNonReusableSysMemoryBytes",
    "orphanedNonReusableSysMemoryCount",
    "orphanedReusableVidMemoryBytes",
    "gartUsedBytes",
    "inUseSysMemoryBytes",
    "recoveryCount",
]


def read_stats():
    out = sp.check_output(["ioreg", "-r", "-c", "IntelAccelerator", "-d", "1"], text=True, errors="ignore")
    # Use PerformanceStatistics (last block if both PerformanceStatisticsAccum and PerformanceStatistics exist)
    m_block = re.findall(r'"PerformanceStatistics"\s*=\s*\{([^}]+)\}', out)
    blob = m_block[-1] if m_block else out
    d = {}
    for k in KEYS:
        m = re.search(rf'"{k}"\s*=\s*(\d+)', blob)
        if m:
            d[k] = int(m.group(1))
    return d


def fmt(label, s):
    o_mb = s.get("orphanedReusableSysMemoryBytes", 0) / (1024 * 1024)
    o_cnt = s.get("orphanedReusableSysMemoryCount", 0)
    g_mb = s.get("gartUsedBytes", 0) / (1024 * 1024)
    inuse = s.get("inUseSysMemoryBytes", 0)
    underflow = inuse > (1 << 60)
    inuse_str = f"UNDERFLOW({inuse})" if underflow else f"{inuse / (1024 * 1024):.1f} MB"
    return (
        f"[{label:8s}] orphan={o_mb:6.1f} MB ({o_cnt:3d} objs) | "
        f"nonReuse={s.get('orphanedNonReusableSysMemoryBytes', 0)/(1024*1024):5.1f} MB | "
        f"gartUsed={g_mb:6.1f} MB | inUseSys={inuse_str} | rec={s.get('recoveryCount')}"
    )


def main():
    timeline = []
    s0 = read_stats()
    print(fmt("BEFORE", s0), flush=True)
    timeline.append({"t": 0.0, "label": "BEFORE", **s0})

    sp.run([str(BIN)], check=True)
    t_churn = time.monotonic()
    time.sleep(0.5)
    s_peak = read_stats()
    print(fmt("AFTER+0s", s_peak), flush=True)
    timeline.append({"t": 0.5, "label": "AFTER+0s", **s_peak})

    peak_bytes = s_peak.get("orphanedReusableSysMemoryBytes", 0)
    swept = False
    swept_at = None
    min_after_bytes = peak_bytes

    for sec in range(5, 76, 5):
        target = t_churn + sec
        dt = target - time.monotonic()
        if dt > 0:
            time.sleep(dt)
        sx = read_stats()
        cur = sx.get("orphanedReusableSysMemoryBytes", 0)
        if cur > peak_bytes:
            peak_bytes = cur
        if cur < min_after_bytes:
            min_after_bytes = cur
        print(fmt(f"T+{sec:02d}s", sx), flush=True)
        timeline.append({"t": float(sec), "label": f"T+{sec:02d}s", **sx})
        if peak_bytes - cur >= 180 * 1024 * 1024:
            swept = True
            swept_at = sec
            # Take one more sample 5s later to confirm steady low state
            time.sleep(5)
            s_post = read_stats()
            print(fmt(f"T+{sec+5:02d}s", s_post), flush=True)
            timeline.append({"t": float(sec + 5), "label": f"T+{sec+5:02d}s", **s_post})
            break

    last = timeline[-1]
    rec_ok = all(x.get("recoveryCount", 0) == 0 for x in timeline)
    inuse_ok = last.get("inUseSysMemoryBytes", 0) < (1 << 60)
    spike_mb = (peak_bytes - s0.get("orphanedReusableSysMemoryBytes", 0)) / (1024 * 1024)
    drop_mb = (peak_bytes - last.get("orphanedReusableSysMemoryBytes", 0)) / (1024 * 1024)

    summary = {
        "spike_mb": round(spike_mb, 2),
        "peak_orphan_mb": round(peak_bytes / (1024 * 1024), 2),
        "final_orphan_mb": round(last.get("orphanedReusableSysMemoryBytes", 0) / (1024 * 1024), 2),
        "drop_mb": round(drop_mb, 2),
        "swept": swept,
        "swept_at_sec": swept_at,
        "final_inuse_ok": inuse_ok,
        "recovery_count_zero": rec_ok,
        "timeline": timeline,
    }
    (ROOT / "tests/orphan_sweep_live.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(
        f"\nSUMMARY: spike=+{spike_mb:.1f} MB -> peak={summary['peak_orphan_mb']:.1f} MB -> "
        f"final={summary['final_orphan_mb']:.1f} MB (dropped {drop_mb:.1f} MB, swept={swept} at {swept_at}s) | "
        f"inUse_no_underflow={inuse_ok} | recoveryCount==0:{rec_ok}"
    )
    if not (spike_mb >= 180.0 and swept and inuse_ok and rec_ok):
        sys.exit(1)
    print("PASS: XE-ORPHANCAP 60s native sweep verified on live GPU!")


if __name__ == "__main__":
    main()
