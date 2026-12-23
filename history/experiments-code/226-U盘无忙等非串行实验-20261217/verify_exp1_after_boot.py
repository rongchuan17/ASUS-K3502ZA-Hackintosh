#!/usr/bin/env python3
"""Post-USB-boot verification & 4-way benchmark comparison for Experiment 1 (-ngreennoelsqidle).

Reads 225 baselines (read-only), runs the exact same 120Hz present + 2xWorker + 6s 3xWorker burst,
audits GPU health & .gpuRestart signatures (0xc01dbead / 0x7a000004), and writes results into 226/.
"""
from __future__ import annotations

import json
import re
import statistics
import subprocess as sp
import sys
import time
from datetime import datetime
from pathlib import Path

D226 = Path(__file__).resolve().parent
WS = D226.parent
D224 = WS / "224-v25呈现与稳定性验收-20261217"
D225 = WS / "225-双槽EL0EL1在线实测-20261217"

sys.path.insert(0, str(D224))
import analyze, energy, health  # noqa: E402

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


def read_sysctl_str(key: str) -> str:
    p = sp.run(["/usr/sbin/sysctl", "-n", key], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else ""


def read_sysctls() -> dict:
    out = {}
    for k in SYSCTL_KEYS:
        val = read_sysctl_str(k)
        out[k.split(".")[-1]] = int(val) if val.lstrip("-").isdigit() else val
    return out


def check_boot_env(strict: bool = True) -> dict:
    boot_args = read_sysctl_str("kern.bootargs")
    tokens = boot_args.split()
    boot_uuid = read_sysctl_str("kern.bootsessionuuid")
    sys_now = read_sysctls()

    ioreg = sp.run(["/usr/sbin/ioreg", "-lw0"], capture_output=True, text=True)
    m_build = re.search(r'"asus-bcs-wake-source-build"\s*=\s*"([^"]+)"', ioreg.stdout)
    build_tag = m_build.group(1) if m_build else "unknown"
    km = sp.run(["/usr/bin/kmutil", "showloaded", "--list-only", "--bundle-identifier", "com.StezzaPilot.NootedGreen"],
                capture_output=True, text=True)
    kext_uuid_ok = "4DA38511-F43B-3AA6-80CD-AAC38385F06C" in km.stdout

    checks = {
        "has_ngreennoelsqidle": "-ngreennoelsqidle" in tokens,
        "has_disablegfxpreemption": "-disablegfxpreemption" in tokens,
        "no_ngreenasyncidle": "-ngreenasyncidle" not in tokens,
        "async_idle_is_0": sys_now.get("async_idle") == 0,
        "single_el_is_0": sys_now.get("single_el") == 0,
        "rcs_single_el_is_0": sys_now.get("rcs_single_el") == 0,
        "v25_kext_build_ok": build_tag == "v25-v9bf3-bcs5-ctx2",
        "v25_kext_uuid_ok": kext_uuid_ok,
    }
    env = {
        "boot_session_uuid": boot_uuid,
        "boot_args": boot_args,
        "v25_build_tag": build_tag,
        "sysctls": sys_now,
        "checks": checks,
        "all_pass": all(checks.values()),
    }
    print("=== Boot Environment Check ===")
    print(json.dumps(env, indent=2, ensure_ascii=False))
    if strict and not env["all_pass"]:
        failed = [k for k, v in checks.items() if not v]
        raise RuntimeError(f"Boot environment does NOT match Experiment 1! Failed checks: {failed}")
    return env


def scan_gpu_restarts() -> list[dict]:
    diag_dir = Path("/Library/Logs/DiagnosticReports")
    if not diag_dir.is_dir():
        return []
    found = []
    for p in sorted(diag_dir.glob("*gpuRestart*")):
        txt = p.read_text(errors="replace")
        sigs = re.findall(r"Signature:\s*0x[0-9a-fA-F]+|\b0xc01dbead\b|\b0x7a000004\b", txt, re.I)
        found.append({
            "file": p.name,
            "mtime": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds"),
            "matches": sorted(set(sigs)),
        })
    return found


def run_benchmark(tag: str) -> dict:
    runs_dir = D226 / "runs"
    runs_dir.mkdir(exist_ok=True)
    out = runs_dir / tag
    if out.exists():
        raise FileExistsError(f"Output directory already exists: {out}")
    out.mkdir(parents=True)

    sys_before = read_sysctls()
    h_before = health.measure()
    (out / "before.json").write_text(json.dumps(h_before, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    restarts_before = scan_gpu_restarts()

    # Wait briefly if hot (>82C)
    for _ in range(40):
        t = energy.getenergy()[2]
        if t <= 82:
            break
        time.sleep(0.25)

    temps = []
    w_procs = []
    p_frames = (out / "frames").open("w")
    p_meta = (out / "meta").open("w")
    aborted = None
    try:
        for i in range(2):
            w_procs.append(sp.Popen([str(D225 / "worker"), "4.8", str(i)], stdout=sp.PIPE, stderr=sp.PIPE, text=True))
        time.sleep(0.15)
        pres = sp.Popen([str(D224 / "present"), "scroll"], stdout=p_frames, stderr=p_meta)
        t0 = time.monotonic()
        while pres.poll() is None:
            e = energy.getenergy()
            temps.append(e[2])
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

    # 6-second 3-process heavy concurrent burst
    burst_results = []
    if not aborted:
        b_procs = [sp.Popen([str(D225 / "worker"), "6.0", str(10 + i)], stdout=sp.PIPE, stderr=sp.PIPE, text=True)
                   for i in range(3)]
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
        for bp in b_procs:
            so, se = bp.communicate(timeout=5)
            burst_results.append({"rc": bp.returncode, "stdout": so.strip(), "stderr": se.strip()})

    time.sleep(1.1)
    sys_after = read_sysctls()
    h_after = health.measure()
    (out / "after.json").write_text(json.dumps(h_after, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    restarts_after = scan_gpu_restarts()

    pres_stats = None
    try:
        rows = [analyze.Row(*map(float, l.split())) for l in (out / "frames").read_text().splitlines() if l.strip()]
        if len(rows) > 80:
            pres_stats = analyze.measure(rows[60:], 120.0)
            pres_stats.pop("long", None)
    except Exception as exc:
        pres_stats = {"parse_error": str(exc)}

    deltas = {
        k: sys_after[k] - sys_before[k]
        for k in sys_before
        if isinstance(sys_before[k], int) and isinstance(sys_after[k], int)
    }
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
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "aborted": aborted,
        "sysctl_before": sys_before,
        "sysctl_after": sys_after,
        "sysctl_deltas": deltas,
        "counter_deltas": counter_deltas,
        "health_before_issues": h_before["issues"],
        "health_after_issues": h_after["issues"],
        "health_before_notes": h_before["notes"],
        "health_after_notes": h_after["notes"],
        "gpu_restarts_before": h_before["reports"],
        "gpu_restarts_after": h_after["reports"],
        "gpu_restart_files_before": restarts_before,
        "gpu_restart_files_after": restarts_after,
        "temp_max_c": max(temps) if temps else None,
        "present_120hz": pres_stats,
        "workers_with_present": worker_results,
        "burst_3x_workers": burst_results,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


def _parse_workers(items: list[dict]) -> dict:
    parsed = []
    for it in items:
        try:
            parsed.append(json.loads(it["stdout"]))
        except Exception:
            pass
    if not parsed:
        return {"ok": 0, "err": -1, "p50": None, "p99": None, "max": None}
    return {
        "ok": sum(x.get("ok", 0) for x in parsed),
        "err": sum(x.get("err", 0) for x in parsed),
        "p50": round(statistics.median(x["p50_ms"] for x in parsed), 3),
        "p99": round(max(x["p99_ms"] for x in parsed), 3),
        "max": round(max(x["max_ms"] for x in parsed), 3),
    }


def build_comparison_md(exp1: dict, env: dict) -> str:
    cols = [
        ("A. v25 默认单槽", json.loads((D225 / "baseline_single_el" / "summary.json").read_text())),
        ("B0. 半放开双槽", json.loads((D225 / "test_dual_el" / "summary.json").read_text())),
        ("B1. async_idle=0 忙等", json.loads((D225 / "test_native_all" / "summary.json").read_text())),
        ("Exp1. -ngreennoelsqidle", exp1),
    ]

    def fmt_row(label: str, fn) -> str:
        vals = [fn(s) for _, s in cols]
        return f"| {label} | " + " | ".join(vals) + " |"

    def w2(s):
        return _parse_workers(s.get("workers_with_present", []))

    def w3(s):
        return _parse_workers(s.get("burst_3x_workers", []))

    def pres(s):
        return s.get("present_120hz") or {}

    base_burst = w3(cols[0][1])["ok"] or 1

    lines = [
        "# ASUS K3502ZA · 实验 1（`-ngreennoelsqidle`，无忙等非串行）四组实测对照",
        "",
        f"> 测试时间：{exp1.get('timestamp')} · Boot Session `{env.get('boot_session_uuid')}` · Kext `{env.get('v25_build_tag')}`",
        f"> `boot-args`: `{env.get('boot_args')}`",
        "",
        "| 指标 | " + " | ".join(name for name, _ in cols) + " |",
        "|---|---:|---:|---:|---:|",
        fmt_row("120 Hz 呈现 FPS", lambda s: f"{pres(s).get('fps', 0):.3f}"),
        fmt_row("120 Hz 帧间隔 P99 (ms)", lambda s: f"{pres(s).get('interval', {}).get('p99', 0):.3f}"),
        fmt_row(">12 ms 掉帧数", lambda s: f"{pres(s).get('longCount', '-')} ({pres(s).get('longPct', 0):.2f}%)"),
        fmt_row("Drawable Acquire P99 (ms)", lambda s: f"{pres(s).get('acquire', {}).get('p99', 0):.3f}"),
        fmt_row("Present `tickToShow` P99 (ms)", lambda s: f"{pres(s).get('tickToShow', {}).get('p99', 0):.3f}"),
        fmt_row("伴随呈现 2×Worker 吞吐 / Max", lambda s: f"{w2(s)['ok']:,} / {w2(s)['max']} ms"),
        fmt_row("**3×Worker 6s 爆发总吞吐**", lambda s: f"**{w3(s)['ok']:,}** ({(w3(s)['ok']-base_burst)/base_burst*100:+.1f}%)"),
        fmt_row("3×Worker P50 / P99 / Max (ms)", lambda s: f"{w3(s)['p50']} / {w3(s)['p99']} / {w3(s)['max']}"),
        fmt_row("RCS / CCS / BCS 提交数", lambda s: f"{s['counter_deltas'].get('perf-rb-submits-rcs',0):,} / {s['counter_deltas'].get('perf-rb-submits-ccs',0):,} / {s['counter_deltas'].get('perf-rb-submits-bcs',0):,}"),
        fmt_row("`rcs_el1_seen` 增量", lambda s: f"{s['sysctl_deltas'].get('rcs_el1_seen', 0):,}"),
        fmt_row("`async_defers` / `hw_waits`", lambda s: f"{s['sysctl_deltas'].get('async_defers', 0):,} / {s['sysctl_deltas'].get('async_hw_waits', 0):,}"),
        fmt_row("GPU 重置 / 超时 / `.gpuRestart`", lambda s: f"{s['counter_deltas'].get('rec-resets', 0)} / {s['counter_deltas'].get('wake-timeout-count', 0)} / {s.get('gpu_restarts_after', 0) - s.get('gpu_restarts_before', 0)}"),
        fmt_row("最高温度 (°C)", lambda s: f"{s.get('temp_max_c', '-')}"),
        "",
    ]
    if exp1.get("gpu_restart_files_after"):
        lines.append("## `.gpuRestart` 检测明细")
        for item in exp1["gpu_restart_files_after"]:
            lines.append(f"- `{item['file']}` ({item['mtime']}): matches={item['matches']}")
        lines.append("")
    return "\n".join(lines)


def main():
    if "--check-only" in sys.argv:
        check_boot_env(strict=False)
        return
    env = check_boot_env(strict=True)
    tag = f"exp1_{datetime.now().strftime('%H%M%S')}"
    summary = run_benchmark(tag)
    md = build_comparison_md(summary, env)
    out_md = D226 / "exp1_comparison.md"
    out_md.write_text(md, encoding="utf-8")
    print("\n" + md)
    print(f"\nSaved comparison to: {out_md}")


if __name__ == "__main__":
    main()
