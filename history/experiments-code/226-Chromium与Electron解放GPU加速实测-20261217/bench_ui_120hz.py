#!/usr/bin/env python3
import http.server
import json
import os
import re
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(BASE_DIR, "224-v25呈现与稳定性验收-20261217"))
import energy  # noqa: E402

EDGE_BIN = "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
HTML_PATH = os.path.join(ROOT, "ui_120hz.html")

MODES = [
    (
        "U0_guard_restricted",
        "v4.2同款限流(关GPU栅格/ZeroCopy/GMB+显存封顶)",
        [
            "--disable-gpu-rasterization",
            "--disable-zero-copy",
            "--disable-gpu-memory-buffer-compositor-resources",
            "--force-gpu-mem-available-mb=256",
            "--force-gpu-mem-discardable-limit-mb=64",
            "--skia-resource-cache-limit-mb=64",
        ],
    ),
    (
        "U1_gpu_raster_only_capped",
        "仅放开GPU栅格化(保留关ZeroCopy/GMB+显存封顶)",
        [
            "--enable-gpu-rasterization",
            "--disable-zero-copy",
            "--disable-gpu-memory-buffer-compositor-resources",
            "--force-gpu-mem-available-mb=256",
            "--force-gpu-mem-discardable-limit-mb=64",
            "--skia-resource-cache-limit-mb=64",
        ],
    ),
    (
        "U2_full_gpu_capped",
        "全放开GPU栅格+ZeroCopy+GMB(保留v4.2显存封顶)",
        [
            "--enable-gpu-rasterization",
            "--enable-zero-copy",
            "--enable-gpu-memory-buffer-compositor-resources",
            "--force-gpu-mem-available-mb=256",
            "--force-gpu-mem-discardable-limit-mb=64",
            "--skia-resource-cache-limit-mb=64",
        ],
    ),
    (
        "U3_full_gpu_uncapped",
        "完全原生裸跑(全放开+无显存封顶)",
        [
            "--enable-gpu-rasterization",
            "--enable-zero-copy",
            "--enable-gpu-memory-buffer-compositor-resources",
        ],
    ),
]


def read_sysctl_int(name):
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
                "iosurfaceTextureCreationCount",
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


def read_proc_tree_metrics(root_pid):
    # -axo includes ALL users (critical for _windowserver WindowServer!)
    out = subprocess.check_output(
        ["ps", "-axo", "pid,ppid,pcpu,rss,comm,args"], text=True, errors="ignore"
    )
    ws_cpu = 0.0
    gpu_cpu = 0.0
    gpu_rss_mb = 0.0
    gpu_pid = 0
    rend_cpu = 0.0
    rend_rss_mb = 0.0
    total_edge_cpu = 0.0
    total_edge_rss_mb = 0.0
    pids = {root_pid}
    rows = []
    for line in out.splitlines()[1:]:
        parts = line.strip().split(None, 5)
        if len(parts) < 5:
            continue
        pid, ppid = int(parts[0]), int(parts[1])
        pcpu, rss = float(parts[2]), int(parts[3])
        comm = parts[4]
        args = parts[5] if len(parts) > 5 else comm
        rows.append((pid, ppid, pcpu, rss, comm, args))
        if comm.endswith("/WindowServer") or comm == "WindowServer":
            ws_cpu += pcpu
    changed = True
    while changed:
        changed = False
        for pid, ppid, *_ in rows:
            if ppid in pids and pid not in pids:
                pids.add(pid)
                changed = True
    for pid, ppid, pcpu, rss, comm, args in rows:
        if pid in pids:
            total_edge_cpu += pcpu
            total_edge_rss_mb += rss / 1024.0
            if "--type=gpu-process" in args:
                gpu_cpu += pcpu
                gpu_rss_mb += rss / 1024.0
                gpu_pid = pid
            elif "--type=renderer" in args:
                rend_cpu += pcpu
                rend_rss_mb += rss / 1024.0
    return {
        "ws_cpu": ws_cpu,
        "edge_total_cpu": total_edge_cpu,
        "edge_total_rss_mb": total_edge_rss_mb,
        "gpu_pid": gpu_pid,
        "gpu_cpu": gpu_cpu,
        "gpu_rss_mb": gpu_rss_mb,
        "rend_cpu": rend_cpu,
        "rend_rss_mb": rend_rss_mb,
    }


def parse_size_mb(s):
    m = re.match(r"([\d.]+)([KMG])", s.strip())
    if not m:
        return 0.0
    val = float(m.group(1))
    u = m.group(2)
    if u == "K":
        return val / 1024.0
    if u == "M":
        return val
    if u == "G":
        return val * 1024.0
    return 0.0


def inspect_gpu_vmmap(gpu_pid):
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
            parts = line.split()
            # REGION TYPE  VIRTUAL  RESIDENT  DIRTY  SWAPPED ...
            # IOAccelerator (graphics)  123.4M  ...  COUNT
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


class ReportStore:
    def __init__(self):
        self.event = threading.Event()
        self.payload = None


def start_server(store):
    with open(HTML_PATH, "rb") as f:
        html_bytes = f.read()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_GET(self):
            if self.path.startswith("/ui"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.end_headers()
                self.wfile.write(html_bytes)
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self):
            if self.path == "/report":
                n = int(self.headers.get("Content-Length", "0"))
                store.payload = json.loads(self.rfile.read(n).decode("utf-8"))
                store.event.set()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")
            else:
                self.send_response(404)
                self.end_headers()

    httpd = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


def count_gpu_restarts():
    d = "/Library/Logs/DiagnosticReports"
    return sum(1 for f in os.listdir(d) if f.endswith(".gpuRestart")) if os.path.isdir(d) else 0


def run_mode(mode_id, desc, flags, duration_ms=16000, warmup_ms=2500):
    print(f"\n=== Running {mode_id}: {desc} ===", flush=True)
    store = ReportStore()
    httpd, port = start_server(store)
    profile_dir = tempfile.mkdtemp(prefix=f"edge-ui-test-{mode_id}-")
    url = f"http://127.0.0.1:{port}/ui?mode={mode_id}&duration={duration_ms}&warmup={warmup_ms}"
    cmd = [
        EDGE_BIN,
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-sync",
        "--disable-background-networking",
        "--disable-component-update",
        "--window-size=1360,760",
        "--window-position=40,40",
        f"--app={url}",
    ] + flags

    restarts_before = count_gpu_restarts()
    io0 = read_ioaccel_stats()

    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    vm_info = {}
    try:
        time.sleep(warmup_ms / 1000.0 + 0.5)
        try:
            subprocess.run(
                ["osascript", "-e", f'tell application "System Events" to set frontmost of (first process whose unix id is {proc.pid}) to true'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
            )
        except Exception:
            pass

        e0 = energy.getenergy()
        io_m0 = read_ioaccel_stats()
        defers_m0 = read_sysctl_int("debug.xepm.async_defers")

        samples = []
        peak_orphan_mb = 0.0
        peak_temp = e0[2]
        last_gpu_pid = 0
        t_start = time.monotonic()

        while not store.event.is_set() and (time.monotonic() - t_start) < (duration_ms / 1000.0 + 18.0):
            pm = read_proc_tree_metrics(proc.pid)
            if pm["gpu_pid"]:
                last_gpu_pid = pm["gpu_pid"]
            io_now = read_ioaccel_stats()
            e_now = energy.getenergy()
            peak_temp = max(peak_temp, e_now[2])
            peak_orphan_mb = max(peak_orphan_mb, io_now.get("orphanedReusableSysMemoryBytes", 0) / (1024 * 1024))
            samples.append(pm)
            time.sleep(1.0)

        e1 = energy.getenergy()
        io_m1 = read_ioaccel_stats()
        defers_m1 = read_sysctl_int("debug.xepm.async_defers")
        vm_info = inspect_gpu_vmmap(last_gpu_pid)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)
        time.sleep(1.0)
        shutil.rmtree(profile_dir, ignore_errors=True)
        httpd.shutdown()

    io_after = read_ioaccel_stats()
    restarts_after = count_gpu_restarts()

    dt = max(0.001, (e1[0] - e0[0]) / 1e9)
    unit = 2.0 ** (-e1[3])
    dw = lambda a, b: ((b - a) & 0xFFFFFFFF) * unit / dt
    avg = lambda key: sum(s[key] for s in samples) / max(1, len(samples))
    mx = lambda key: max((s[key] for s in samples), default=0.0)

    res = {
        "mode_id": mode_id,
        "desc": desc,
        "flags": flags,
        "measure_sec": round(dt, 2),
        "page_report": store.payload,
        "power": {
            "pkg_w": round(dw(e0[4], e1[4]), 2),
            "ia_w": round(dw(e0[5], e1[5]), 2),
            "gt_w": round(dw(e0[6], e1[6]), 2),
            "temp_end_c": e1[2],
            "temp_peak_c": peak_temp,
            "gt_floor_end_mhz": e1[7],
        },
        "cpu_mem": {
            "ws_cpu_avg": round(avg("ws_cpu"), 1),
            "ws_cpu_max": round(mx("ws_cpu"), 1),
            "edge_total_cpu_avg": round(avg("edge_total_cpu"), 1),
            "gpu_cpu_avg": round(avg("gpu_cpu"), 1),
            "rend_cpu_avg": round(avg("rend_cpu"), 1),
            "gpu_rss_mb_avg": round(avg("gpu_rss_mb"), 1),
            "edge_total_rss_mb_avg": round(avg("edge_total_rss_mb"), 1),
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
            "resets_delta": io_after.get("xe-rec-resets", 0) - io0.get("xe-rec-resets", 0),
            "wake_timeouts_delta": io_after.get("xe-wake-timeout-count", 0) - io0.get("xe-wake-timeout-count", 0),
            "fw_leakdrops_delta": io_after.get("xe-fw-leakdrops", 0) - io0.get("xe-fw-leakdrops", 0),
            "gpu_restarts_delta": restarts_after - restarts_before,
        },
    }
    pr = res["page_report"] or {}
    print(
        f"  FPS={pr.get('fps', 0):.2f} P50={pr.get('p50Ms', 0):.2f}ms P95={pr.get('p95Ms', 0):.2f}ms P99={pr.get('p99Ms', 0):.2f}ms "
        f"Max={pr.get('maxMs', 0):.2f}ms >12ms={pr.get('gt12ms', -1)}/{pr.get('frames', 0)} | "
        f"WS={res['cpu_mem']['ws_cpu_avg']}% (max {res['cpu_mem']['ws_cpu_max']}%) GPU={res['cpu_mem']['gpu_cpu_avg']}% Rend={res['cpu_mem']['rend_cpu_avg']}% | "
        f"PKG={res['power']['pkg_w']}W IA={res['power']['ia_w']}W GT={res['power']['gt_w']}W Tpeak={res['power']['temp_peak_c']}C | "
        f"Orphan={res['ioaccel']['orphan_mb_start']}->{res['ioaccel']['orphan_mb_peak']}MB vmmap={vm_info} | "
        f"Resets={res['kernel']['resets_delta']}/{res['kernel']['gpu_restarts_delta']}",
        flush=True,
    )
    return res


def main():
    results = []
    for mode_id, desc, flags in MODES:
        results.append(run_mode(mode_id, desc, flags))
        time.sleep(3.5)
    out_path = os.path.join(ROOT, "edge158_ui120hz_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nSaved results to {out_path}", flush=True)


if __name__ == "__main__":
    main()
