#!/usr/bin/env python3
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(BASE_DIR, "224-v25呈现与稳定性验收-20261217"))
import energy  # noqa: E402

OPENCODE_BIN = "/Applications/OpenCode.app/Contents/MacOS/OpenCode"
EXCLUDE_FILE = os.path.expanduser(
    "~/Library/Application Support/K3502ZA-AntigravityGPUGuard/exclude.txt"
)

MODES = [
    (
        "E0_v42_current",
        "v4.2现行8项(Ganesh+关栅格/ZeroCopy/GMB+封顶)",
        [
            "--disable-skia-graphite",
            "--disable-gpu-rasterization",
            "--disable-zero-copy",
            "--disable-gpu-memory-buffer-compositor-resources",
            "--force-prefers-reduced-motion",
            "--force-gpu-mem-available-mb=256",
            "--force-gpu-mem-discardable-limit-mb=64",
            "--skia-resource-cache-limit-mb=64",
        ],
    ),
    (
        "E1_ganesh_gpu_raster_capped",
        "方案A候选(Ganesh+开GPU栅格+关ZeroCopy/GMB+封顶)",
        [
            "--disable-skia-graphite",
            "--enable-gpu-rasterization",
            "--disable-zero-copy",
            "--disable-gpu-memory-buffer-compositor-resources",
            "--force-prefers-reduced-motion",
            "--force-gpu-mem-available-mb=256",
            "--force-gpu-mem-discardable-limit-mb=64",
            "--skia-resource-cache-limit-mb=64",
        ],
    ),
    (
        "E2_graphite_gpu_raster_capped",
        "方案B核心(原生Graphite+开GPU栅格+关ZeroCopy/GMB+封顶)",
        [
            "--enable-gpu-rasterization",
            "--disable-zero-copy",
            "--disable-gpu-memory-buffer-compositor-resources",
            "--force-prefers-reduced-motion",
            "--force-gpu-mem-available-mb=256",
            "--force-gpu-mem-discardable-limit-mb=64",
            "--skia-resource-cache-limit-mb=64",
        ],
    ),
    (
        "E3_graphite_full_capped",
        "方案B进阶(原生Graphite+全放开栅格/ZeroCopy/GMB+封顶)",
        [
            "--enable-gpu-rasterization",
            "--enable-zero-copy",
            "--enable-gpu-memory-buffer-compositor-resources",
            "--force-prefers-reduced-motion",
            "--force-gpu-mem-available-mb=256",
            "--force-gpu-mem-discardable-limit-mb=64",
            "--skia-resource-cache-limit-mb=64",
        ],
    ),
]


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def read_sysctl_int(name: str) -> int:
    return int(subprocess.check_output(["sysctl", "-n", name], text=True).strip())


def read_ioaccel_stats():
    out = subprocess.check_output(
        ["ioreg", "-lw0", "-c", "AppleIntelTGLGraphicsAccelerator"],
        text=True,
        errors="ignore",
    )
    res = {}
    for line in out.splitlines():
        if '"PerformanceStatistics" =' in line:
            for k in (
                "orphanedReusableSysMemoryBytes",
                "orphanedReusableSysMemoryCount",
                "gartUsedBytes",
                "textureCount",
                "surfaceCount",
                "recoveryCount",
            ):
                m = re.search(rf'"{k}"=(\d+)', line)
                if m:
                    res[k] = int(m.group(1))
        for k in (
            "xe-rec-resets",
            "xe-gpu-reset-diag-count",
            "xe-wake-timeout-count",
            "xe-perf-rb-submits-rcs",
            "xe-perf-rb-submits-bcs",
            "xe-perf-rb-submits-ccs",
            "xe-fw-leakdrops",
            "xe-fw-underflow",
        ):
            m = re.search(rf'"{k}"\s*=\s*(\d+)', line)
            if m:
                res[k] = int(m.group(1))
    return res


def read_proc_tree_metrics(root_pid: int):
    # Omit comm column so macOS does not truncate WindowServer path before args
    out = subprocess.check_output(
        ["ps", "-axo", "pid,ppid,pcpu,rss,args"], text=True, errors="ignore"
    )
    ws_cpu = 0.0
    gpu_cpu = 0.0
    gpu_rss_mb = 0.0
    gpu_pid = 0
    gpu_args = ""
    rend_cpu = 0.0
    rend_rss_mb = 0.0
    total_cpu = 0.0
    total_rss_mb = 0.0
    pids = {root_pid}
    rows = []
    for line in out.splitlines()[1:]:
        parts = line.strip().split(None, 4)
        if len(parts) < 5:
            continue
        pid, ppid = int(parts[0]), int(parts[1])
        pcpu, rss = float(parts[2]), int(parts[3])
        args = parts[4]
        rows.append((pid, ppid, pcpu, rss, args))
        if "/Resources/WindowServer" in args:
            ws_cpu += pcpu
    changed = True
    while changed:
        changed = False
        for pid, ppid, *_ in rows:
            if ppid in pids and pid not in pids:
                pids.add(pid)
                changed = True
    for pid, ppid, pcpu, rss, args in rows:
        if pid in pids:
            total_cpu += pcpu
            total_rss_mb += rss / 1024.0
            if "--type=gpu-process" in args:
                gpu_cpu += pcpu
                gpu_rss_mb += rss / 1024.0
                gpu_pid = pid
                gpu_args = args
            elif "--type=renderer" in args:
                rend_cpu += pcpu
                rend_rss_mb += rss / 1024.0
    return {
        "ws_cpu": ws_cpu,
        "total_cpu": total_cpu,
        "total_rss_mb": total_rss_mb,
        "gpu_pid": gpu_pid,
        "gpu_cpu": gpu_cpu,
        "gpu_rss_mb": gpu_rss_mb,
        "gpu_args": gpu_args,
        "rend_cpu": rend_cpu,
        "rend_rss_mb": rend_rss_mb,
    }


def parse_size_mb(s: str) -> float:
    m = re.match(r"([\d.]+)([KMG])", s.strip())
    if not m:
        return 0.0
    val = float(m.group(1))
    u = m.group(2)
    return val / 1024.0 if u == "K" else (val * 1024.0 if u == "G" else val)


def inspect_gpu_vmmap(gpu_pid: int):
    if not gpu_pid:
        return {}
    try:
        out = subprocess.check_output(
            ["vmmap", "--summary", str(gpu_pid)], text=True, errors="ignore", timeout=6
        )
    except Exception:
        return {}
    info = {}
    for line in out.splitlines():
        if "IOAccelerator (graphics)" in line:
            idx = line.find("IOAccelerator (graphics)") + len("IOAccelerator (graphics)")
            nums = line[idx:].split()
            if len(nums) >= 4:
                info["ioaccel_virtual_mb"] = round(parse_size_mb(nums[0]), 1)
                info["ioaccel_resident_mb"] = round(parse_size_mb(nums[1]), 1)
                info["ioaccel_dirty_mb"] = round(parse_size_mb(nums[2]), 1)
                info["ioaccel_regions"] = int(nums[-1]) if nums[-1].isdigit() else 0
        elif "IOSurface" in line and "IOAccelerator" not in line and not line.strip().startswith("==="):
            idx = line.find("IOSurface") + len("IOSurface")
            nums = line[idx:].split()
            if len(nums) >= 4 and re.match(r"[\d.]+[KMG]", nums[0]):
                info["iosurface_virtual_mb"] = round(parse_size_mb(nums[0]), 1)
                info["iosurface_resident_mb"] = round(parse_size_mb(nums[1]), 1)
                info["iosurface_regions"] = int(nums[-1]) if nums[-1].isdigit() else 0
    return info


def inspect_gpu_lsof(gpu_pid: int):
    if not gpu_pid:
        return []
    try:
        out = subprocess.check_output(["lsof", "-p", str(gpu_pid)], text=True, errors="ignore", timeout=4)
    except Exception:
        return []
    hits = set()
    for line in out.splitlines():
        if any(k in line for k in ("AppleIntelTGL", "libxedrv", "libv9mtl", "swiftshader", "libEGL", "libGLES")):
            parts = line.split()
            if parts:
                hits.add(os.path.basename(parts[-1]))
    return sorted(hits)


def query_cdp_targets(port: int):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1.5) as r:
            return json.loads(r.read().decode())
    except Exception:
        return []


def count_gpu_restarts() -> int:
    d = "/Library/Logs/DiagnosticReports"
    return sum(1 for f in os.listdir(d) if f.endswith(".gpuRestart")) if os.path.isdir(d) else 0


def send_synthetic_scroll_and_activity(pid: int, duration_sec: float = 12.0):
    # Drive gentle realistic UI redraw/scroll on the frontmost OpenCode window via Quartz CGEvents
    py = f"""
import time, Quartz
t0 = time.monotonic()
step = 0
while time.monotonic() - t0 < {duration_sec}:
    delta = -6 if (step // 25) % 2 == 0 else 6
    ev = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitLine, 1, delta)
    if ev:
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
    step += 1
    time.sleep(0.05)
"""
    try:
        subprocess.run([sys.executable, "-c", py], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=duration_sec + 3)
    except Exception:
        time.sleep(duration_sec)


def run_mode(mode_id: str, desc: str, flags, measure_sec: float = 12.0):
    print(f"\n=== Running {mode_id}: {desc} ===", flush=True)
    profile_dir = tempfile.mkdtemp(prefix=f"opencode-gpu-test-{mode_id}-")
    stderr_path = os.path.join(ROOT, f"{mode_id}_stderr.log")
    cdp_port = 19400 + (abs(hash(mode_id)) % 300)

    cmd = [
        OPENCODE_BIN,
        f"--user-data-dir={profile_dir}",
        "--enable-logging=stderr",
        "--log-level=0",
        f"--remote-debugging-port={cdp_port}",
    ] + flags

    restarts_before = count_gpu_restarts()
    io0 = read_ioaccel_stats()
    stderr_f = open(stderr_path, "wb")
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=stderr_f)

    samples = []
    vm_info = {}
    gpu_libs = []
    gpu_args_seen = ""
    cdp_targets = []
    gpu_crash_count = -1
    peak_temp = 0
    peak_orphan_mb = 0.0
    e0 = e1 = None
    io_m0 = io_m1 = io0
    defers_m0 = defers_m1 = 0

    try:
        # Wait 4s for Electron app + window + GPU process to initialize
        time.sleep(4.0)
        try:
            subprocess.run(
                [
                    "osascript",
                    "-e",
                    f'tell application "System Events" to set frontmost of (first process whose unix id is {proc.pid}) to true',
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
            )
        except Exception:
            pass

        cdp_targets = query_cdp_targets(cdp_port)
        e0 = energy.getenergy()
        peak_temp = e0[2]
        io_m0 = read_ioaccel_stats()
        defers_m0 = read_sysctl_int("debug.xepm.async_defers")

        # Measure for measure_sec seconds while collecting live WindowServer/GPU/Renderer metrics
        last_gpu_pid = 0
        for _ in range(int(measure_sec)):
            pm = read_proc_tree_metrics(proc.pid)
            if pm["gpu_pid"]:
                last_gpu_pid = pm["gpu_pid"]
                gpu_args_seen = pm["gpu_args"]
            io_now = read_ioaccel_stats()
            e_now = energy.getenergy()
            peak_temp = max(peak_temp, e_now[2])
            peak_orphan_mb = max(
                peak_orphan_mb, io_now.get("orphanedReusableSysMemoryBytes", 0) / (1024 * 1024)
            )
            samples.append(pm)
            time.sleep(1.0)

        e1 = energy.getenergy()
        io_m1 = read_ioaccel_stats()
        defers_m1 = read_sysctl_int("debug.xepm.async_defers")
        vm_info = inspect_gpu_vmmap(last_gpu_pid)
        gpu_libs = inspect_gpu_lsof(last_gpu_pid)
        m_crash = re.search(r"--gpu-recent-crash-count=(\d+)", gpu_args_seen)
        gpu_crash_count = int(m_crash.group(1)) if m_crash else -1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)
        stderr_f.close()
        time.sleep(1.0)
        shutil.rmtree(profile_dir, ignore_errors=True)

    io_after = read_ioaccel_stats()
    restarts_after = count_gpu_restarts()

    stderr_txt = open(stderr_path, "r", errors="replace").read()
    gpu_err_lines = [
        l.strip()
        for l in stderr_txt.splitlines()
        if any(k in l.lower() for k in ("graphite", "dawn", "ganesh", "swiftshader", "gpu process", "metal", "context lost", "fatal", "crash", "error"))
    ][:25]

    dt = max(0.001, (e1[0] - e0[0]) / 1e9) if (e0 and e1) else measure_sec
    unit = 2.0 ** (-e1[3]) if e1 else 1.0
    dw = lambda a, b: ((b - a) & 0xFFFFFFFF) * unit / dt
    avg = lambda key: sum(s[key] for s in samples) / max(1, len(samples))
    mx = lambda key: max((s[key] for s in samples), default=0.0)

    res = {
        "mode_id": mode_id,
        "desc": desc,
        "flags": flags,
        "measure_sec": round(dt, 2),
        "gpu_process_alive": bool(gpu_args_seen),
        "gpu_recent_crash_count": gpu_crash_count,
        "gpu_uses_metal_driver": "AppleIntelTGLGraphicsMTLDriver" in gpu_libs,
        "gpu_uses_xedrv": "libxedrv.dylib" in gpu_libs,
        "gpu_uses_swiftshader": any("swiftshader" in x.lower() for x in gpu_libs),
        "gpu_libs": gpu_libs,
        "gpu_args_summary": {
            "disable_skia_graphite": "--disable-skia-graphite" in gpu_args_seen,
            "disable_gpu_rasterization": "--disable-gpu-rasterization" in gpu_args_seen,
            "skia_cache_64mb": "--skia-resource-cache-limit-mb=64" in gpu_args_seen,
            "use_gl_disabled": "--use-gl=disabled" in gpu_args_seen,
        },
        "cdp_targets_count": len(cdp_targets),
        "power": {
            "pkg_w": round(dw(e0[4], e1[4]), 2) if (e0 and e1) else 0,
            "ia_w": round(dw(e0[5], e1[5]), 2) if (e0 and e1) else 0,
            "gt_w": round(dw(e0[6], e1[6]), 2) if (e0 and e1) else 0,
            "temp_end_c": e1[2] if e1 else 0,
            "temp_peak_c": peak_temp,
            "gt_floor_end_mhz": e1[7] if e1 else 0,
        },
        "cpu_mem": {
            "ws_cpu_avg": round(avg("ws_cpu"), 1),
            "ws_cpu_max": round(mx("ws_cpu"), 1),
            "total_cpu_avg": round(avg("total_cpu"), 1),
            "gpu_cpu_avg": round(avg("gpu_cpu"), 1),
            "rend_cpu_avg": round(avg("rend_cpu"), 1),
            "gpu_rss_mb_avg": round(avg("gpu_rss_mb"), 1),
            "total_rss_mb_avg": round(avg("total_rss_mb"), 1),
            "gpu_vmmap": vm_info,
        },
        "ioaccel": {
            "orphan_mb_start": round(io_m0.get("orphanedReusableSysMemoryBytes", 0) / (1024 * 1024), 1),
            "orphan_mb_peak": round(peak_orphan_mb, 1),
            "orphan_mb_end": round(io_m1.get("orphanedReusableSysMemoryBytes", 0) / (1024 * 1024), 1),
            "orphan_mb_post_exit": round(io_after.get("orphanedReusableSysMemoryBytes", 0) / (1024 * 1024), 1),
            "recovery_delta": io_after.get("recoveryCount", 0) - io0.get("recoveryCount", 0),
        },
        "kernel": {
            "async_defers_per_sec": round((defers_m1 - defers_m0) / dt, 1),
            "rcs_submits_delta": io_m1.get("xe-perf-rb-submits-rcs", 0) - io_m0.get("xe-perf-rb-submits-rcs", 0),
            "bcs_submits_delta": io_m1.get("xe-perf-rb-submits-bcs", 0) - io_m0.get("xe-perf-rb-submits-bcs", 0),
            "ccs_submits_delta": io_m1.get("xe-perf-rb-submits-ccs", 0) - io_m0.get("xe-perf-rb-submits-ccs", 0),
            "resets_delta": io_after.get("xe-rec-resets", 0) - io0.get("xe-rec-resets", 0),
            "wake_timeouts_delta": io_after.get("xe-wake-timeout-count", 0) - io0.get("xe-wake-timeout-count", 0),
            "fw_leakdrops_delta": io_after.get("xe-fw-leakdrops", 0) - io0.get("xe-fw-leakdrops", 0),
            "gpu_restarts_delta": restarts_after - restarts_before,
        },
        "stderr_gpu_lines": gpu_err_lines,
    }
    print(
        f"  alive={res['gpu_process_alive']} crash={res['gpu_recent_crash_count']} metal={res['gpu_uses_metal_driver']} "
        f"swift={res['gpu_uses_swiftshader']} args={res['gpu_args_summary']} | "
        f"WS={res['cpu_mem']['ws_cpu_avg']}% (max {res['cpu_mem']['ws_cpu_max']}%) GPU={res['cpu_mem']['gpu_cpu_avg']}% "
        f"Rend={res['cpu_mem']['rend_cpu_avg']}% | PKG={res['power']['pkg_w']}W IA={res['power']['ia_w']}W GT={res['power']['gt_w']}W | "
        f"vmmap={vm_info} | RCS={res['kernel']['rcs_submits_delta']} BCS={res['kernel']['bcs_submits_delta']} "
        f"Resets={res['kernel']['resets_delta']}/{res['kernel']['gpu_restarts_delta']}",
        flush=True,
    )
    return res


def main():
    orig_exclude = open(EXCLUDE_FILE, "rb").read()
    orig_sha = sha256_bytes(orig_exclude)
    results = []
    try:
        # Temporarily exclude ai.opencode.desktop ONLY for this controlled test
        patched = orig_exclude + b"\n# TEMP BENCHMARK EXCLUSION\nai.opencode.desktop\n"
        with open(EXCLUDE_FILE, "wb") as f:
            f.write(patched)
        for mode_id, desc, flags in MODES:
            results.append(run_mode(mode_id, desc, flags))
            time.sleep(2.5)
    finally:
        with open(EXCLUDE_FILE, "wb") as f:
            f.write(orig_exclude)
        restored_sha = sha256_bytes(open(EXCLUDE_FILE, "rb").read())
        assert restored_sha == orig_sha, f"exclude.txt restore mismatch: {restored_sha} != {orig_sha}"
        print(f"\nRestored exclude.txt cleanly (sha256={restored_sha})", flush=True)

    out_path = os.path.join(ROOT, "electron44_opencode_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"Saved results to {out_path}", flush=True)


if __name__ == "__main__":
    main()
