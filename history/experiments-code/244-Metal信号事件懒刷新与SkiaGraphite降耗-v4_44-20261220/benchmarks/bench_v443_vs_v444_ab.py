#!/usr/bin/env python3
import ctypes, json, os, re, statistics, struct, subprocess, time
from pathlib import Path

DIR = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/244-Metal信号事件懒刷新与SkiaGraphite降耗-v4_44-20261220")
BIN = str(DIR / "benchmarks/bench_graphite_120hz")
V444_DYLIB = str(DIR / "libv9mtlinitfix.dylib")

lib = ctypes.CDLL(None)

def read_xepm_raw(name):
    v = ctypes.create_string_buffer(256)
    sz = ctypes.c_size_t(256)
    if lib.sysctlbyname(("debug.xepm." + name).encode(), v, ctypes.byref(sz), None, 0) != 0:
        return None
    return v.raw[:sz.value]

def read_energy():
    t = time.monotonic()
    raw = read_xepm_raw("sensors")
    version, n, tj, h, u, pkg, ia, gt = struct.unpack("<4I64xI4x3Q", raw)
    scale = 1.0 / (1 << u)
    return {
        "t": t,
        "pkg_j": pkg * scale,
        "ia_j": ia * scale,
        "gt_j": gt * scale,
        "pkg_t": h,
        "gt_floor": int.from_bytes(read_xepm_raw("gt_cur_floor_mhz"), "little"),
        "gt_busy": int.from_bytes(read_xepm_raw("gt_busy_pct"), "little"),
        "single_el": int.from_bytes(read_xepm_raw("single_el_blocks"), "little"),
        "rcs_single_el": int.from_bytes(read_xepm_raw("rcs_single_el_blocks"), "little"),
        "async_defers": int.from_bytes(read_xepm_raw("async_defers"), "little"),
    }

def read_ioreg():
    out = subprocess.check_output(["ioreg", "-r", "-c", "IntelAccelerator", "-d", "1"], text=True, errors="ignore")
    res = {}
    for k in [
        "xe-perf-rb-submits-rcs",
        "xe-perf-rb-submits-bcs",
        "xe-perf-rb-submits-ccs",
        "xe-fw-hold-render-ms",
        "xe-fw-hold-blitter-ms",
        "xe-fw-bcs-render-isolated",
        "recoveryCount",
    ]:
        m = re.search(rf'"{k}"\s*=\s*(\d+)', out)
        if m:
            res[k] = int(m.group(1))
    return res

def run_leg(label, extra_env):
    env = os.environ.copy()
    env.update(extra_env)
    e0 = read_energy()
    io0 = read_ioreg()
    out = subprocess.check_output([BIN, "360", "1440", "900"], env=env, text=True).strip()
    e1 = read_energy()
    io1 = read_ioreg()
    dt = max(e1["t"] - e0["t"], 1e-6)
    kv = dict(tok.split("=", 1) for tok in out.split()[1:] if "=" in tok)
    rec = {
        "label": label,
        "dylib": kv.get("dylib", "?"),
        "enc_avg_us": float(kv["enc_avg_us"]),
        "cpu_total_ms": float(kv["cpu_total_ms"]),
        "bcs_drains": int(kv["bcs_drains"]),
        "pkg_w": round((e1["pkg_j"] - e0["pkg_j"]) / dt, 2),
        "ia_w": round((e1["ia_j"] - e0["ia_j"]) / dt, 2),
        "gt_w": round((e1["gt_j"] - e0["gt_j"]) / dt, 2),
        "pkg_t": e1["pkg_t"],
        "gt_floor": e1["gt_floor"],
        "gt_busy": e1["gt_busy"],
        "rcs": io1["xe-perf-rb-submits-rcs"] - io0["xe-perf-rb-submits-rcs"],
        "bcs": io1["xe-perf-rb-submits-bcs"] - io0["xe-perf-rb-submits-bcs"],
        "bcs_iso": io1["xe-fw-bcs-render-isolated"] - io0["xe-fw-bcs-render-isolated"],
        "single_el": e1["single_el"] - e0["single_el"],
        "async_defers": e1["async_defers"] - e0["async_defers"],
        "recovery": io1.get("recoveryCount", 0),
    }
    print(f"[{label}] enc={rec['enc_avg_us']:.1f}us cpu={rec['cpu_total_ms']:.1f}ms drains={rec['bcs_drains']} "
          f"RCS={rec['rcs']} BCS={rec['bcs']} bcs_iso={rec['bcs_iso']} single_el={rec['single_el']} "
          f"GT={rec['gt_w']:.2f}W PKG={rec['pkg_w']:.2f}W floor={rec['gt_floor']}MHz T={rec['pkg_t']}C rec={rec['recovery']}")
    return rec

rows = {"v443": [], "v444": []}
v444_env = {
    "V9MTL_INITFIX_DISABLE": "1",
    "V9MTL_V444_FORCE": "1",
    "DYLD_INSERT_LIBRARIES": V444_DYLIB,
}

for r in range(3):
    print(f"=== Round {r+1} ===")
    if r % 2 == 0:
        rows["v443"].append(run_leg("v4.43_live", {}))
        time.sleep(1.2)
        rows["v444"].append(run_leg("v4.44_cand", v444_env))
    else:
        rows["v444"].append(run_leg("v4.44_cand", v444_env))
        time.sleep(1.2)
        rows["v443"].append(run_leg("v4.43_live", {}))
    time.sleep(1.2)

summary = {}
for k in ["v443", "v444"]:
    summary[k] = {
        m: round(statistics.median([x[m] for x in rows[k]]), 2)
        for m in ["enc_avg_us", "cpu_total_ms", "bcs_drains", "rcs", "bcs", "bcs_iso", "single_el", "async_defers", "gt_w", "pkg_w", "pkg_t", "gt_floor"]
    }
print("\n=== MEDIAN SUMMARY (3 interleaved rounds) ===")
print(json.dumps(summary, indent=2))
(DIR / "benchmarks/v443_vs_v444_ab.json").write_text(json.dumps({"rounds": rows, "median": summary}, indent=2) + "\n")
