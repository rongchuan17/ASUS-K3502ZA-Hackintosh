import json
import os
import re
import statistics
import subprocess as sp
import struct
import time
from pathlib import Path

WS = Path(__file__).resolve().parents[1]
ROOT = WS.parent
BIN = Path("/tmp/bench_metal_ab")

LIBS = {
    "v4.17": (
        Path("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib"),
        {"V9MTL_V417_FORCE": "1", "V9MTL_INITFIX_LOG": "1"},
    ),
    "v4.28": (
        ROOT / "42-v9be2命令中止与队列退出复核-20261215/候选/metal-v428/libv9mtlinitfix.dylib",
        {"V9MTL_INITFIX_DISABLE": "1", "V9MTL_V428_FORCE": "1", "V9MTL_INITFIX_LOG": "1"},
    ),
    "v4.30": (
        WS / "候选/metal-v430/libv9mtlinitfix.dylib",
        {"V9MTL_INITFIX_DISABLE": "1", "V9MTL_V430_FORCE": "1", "V9MTL_INITFIX_LOG": "1"},
    ),
}


def read_sensors():
    b = sp.check_output(["/usr/sbin/sysctl", "-b", "debug.xepm.sensors"])
    fields = struct.unpack("<IIII32B32BIIQQQ", b)
    ver, ncpu, tjmax, pkg_temp = fields[0], fields[1], fields[2], fields[3]
    cores = list(fields[4 : 4 + min(ncpu, 32)])
    eunit, epkg, eia, egt = fields[68], fields[70], fields[71], fields[72]
    scale = 2.0 ** (-eunit) if eunit < 32 else 0.0
    return {
        "ver": ver,
        "ncpu": ncpu,
        "tjmax_c": tjmax,
        "temp_c": pkg_temp,
        "max_core_c": max(cores) if cores else pkg_temp,
        "pkg_j": epkg * scale,
        "ia_j": eia * scale,
        "gt_j": egt * scale,
        "t": time.monotonic(),
    }


def read_ioreg_counters():
    out = sp.check_output(["/usr/sbin/ioreg", "-r", "-c", "IntelAccelerator", "-w", "0"], text=True)
    def extract(key):
        m = re.search(rf'"{key}"\s*=\s*(\d+)', out)
        return int(m.group(1)) if m else 0
    return {
        "xe-rec-resets": extract("xe-rec-resets"),
        "xe-wake-timeout-count": extract("xe-wake-timeout-count"),
    }


def safety_guard(baseline_counters):
    s = read_sensors()
    c = read_ioreg_counters()
    max_t = max(s["temp_c"], s["max_core_c"])
    if max_t >= 95:
        raise RuntimeError(f"ABORT: Thermal guard tripped at {max_t}C >= 95C")
    for k in ("xe-rec-resets", "xe-wake-timeout-count"):
        if c[k] != baseline_counters[k]:
            raise RuntimeError(f"ABORT: {k} incremented {baseline_counters[k]} -> {c[k]}")
    return s, c


def parse_result_lines(stdout: str):
    rows = []
    for line in stdout.splitlines():
        if not line.startswith("RESULT "):
            continue
        item = {}
        for tok in line.split()[1:]:
            k, v = tok.split("=", 1)
            try:
                item[k] = int(v)
            except ValueError:
                try:
                    item[k] = float(v)
                except ValueError:
                    item[k] = v
        rows.append(item)
    return rows


def main():
    assert BIN.exists(), f"Missing {BIN}"
    base_s = read_sensors()
    base_c = read_ioreg_counters()
    if base_s["temp_c"] is not None and base_s["temp_c"] >= 95:
        raise RuntimeError(f"Initial temp too high: {base_s['temp_c']}C")

    order = ["v4.17", "v4.28", "v4.30", "v4.30", "v4.28", "v4.17", "v4.17", "v4.28", "v4.30"]
    trials = []
    seen_versions = {}

    for idx, ver in enumerate(order):
        lib_path, extra_env = LIBS[ver]
        assert lib_path.exists(), f"Missing {lib_path}"
        env = dict(os.environ)
        env["DYLD_INSERT_LIBRARIES"] = str(lib_path)
        for k, v in extra_env.items():
            env[k] = v

        pre_s, pre_c = safety_guard(base_c)
        proc = sp.run([str(BIN), "all"], env=env, capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            raise RuntimeError(f"Benchmark {ver} failed rc={proc.returncode}: {proc.stderr}")
        post_s, post_c = safety_guard(base_c)

        installed_line = ""
        for ln in proc.stderr.splitlines():
            if "installed hooks" in ln:
                installed_line = ln
        if installed_line:
            seen_versions[ver] = installed_line

        rows = parse_result_lines(proc.stdout)
        assert len(rows) == 6, f"Expected 6 result lines, got {len(rows)}: {proc.stdout}"
        dt_s = max(post_s["t"] - pre_s["t"], 1e-6)
        pkg_w = (post_s["pkg_j"] - pre_s["pkg_j"]) / dt_s
        gt_w = (post_s["gt_j"] - pre_s["gt_j"]) / dt_s
        trials.append({
            "trial": idx,
            "version": ver,
            "pre_sensors": pre_s,
            "post_sensors": post_s,
            "pkg_w": round(pkg_w, 3),
            "gt_w": round(gt_w, 3),
            "rows": rows,
            "stderr_hook": installed_line,
        })
        print(
            f"trial {idx} ({ver}): temp={post_s['temp_c']}C/{post_s['max_core_c']}C "
            f"pkg={pkg_w:.2f}W gt={gt_w:.2f}W | commit_cpu_ns={rows[0]['commit_cpu_ns']} | "
            f"enc_cpu_ns={rows[1]['enc_cpu_ns']} | mq4x4_cbs_s={rows[4]['cbs_per_s']} | pace120_hit={rows[5]['hit_pct']}%"
        )

    summary = {}
    modes = [
        ("commit_overhead", None, ["total_wall_ms", "commit_cpu_ns", "commit_wall_mean_ns", "p50_ns", "p99_ns"]),
        ("render_enc_overhead", None, ["enc_cpu_ns", "enc_wall_mean_ns", "p50_ns", "p99_ns"]),
        ("multiqueue_2x2", (2, 2), ["wall_ms", "cbs_per_s", "p50_us", "p99_us"]),
        ("multiqueue_4x2", (2, 4), ["wall_ms", "cbs_per_s", "p50_us", "p99_us"]),
        ("multiqueue_4x4", (4, 4), ["wall_ms", "cbs_per_s", "p50_us", "p99_us"]),
        ("pacing_120hz", None, ["hit_pct", "gpu_p50_us", "gpu_p99_us", "interval_p50_ms", "interval_p99_ms"]),
    ]

    for ver in ("v4.17", "v4.28", "v4.30"):
        v_trials = [t for t in trials if t["version"] == ver]
        v_sum = {}
        for mname, tq, fields in modes:
            matched = []
            for t in v_trials:
                for r in t["rows"]:
                    if mname.startswith("multiqueue"):
                        if r["mode"] == "multiqueue" and (r["threads"], r["queues"]) == tq:
                            matched.append(r)
                    elif r["mode"] == mname:
                        matched.append(r)
            v_sum[mname] = {f: round(statistics.median([x[f] for x in matched]), 3) for f in fields}
        v_sum["power"] = {
            "pkg_w_median": round(statistics.median([t["pkg_w"] for t in v_trials]), 3),
            "gt_w_median": round(statistics.median([t["gt_w"] for t in v_trials]), 3),
            "max_temp_c": max(t["post_sensors"]["max_core_c"] for t in v_trials),
        }
        summary[ver] = v_sum

    out_obj = {
        "baseline_sensors": base_s,
        "baseline_counters": base_c,
        "post_counters": read_ioreg_counters(),
        "hook_identities": seen_versions,
        "summary_median": summary,
        "trials": trials,
    }
    out_path = WS / "证据/metal-ab-benchmark-v430.json"
    out_path.write_text(json.dumps(out_obj, indent=2) + "\n")
    print("\nMEDIAN SUMMARY:")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
