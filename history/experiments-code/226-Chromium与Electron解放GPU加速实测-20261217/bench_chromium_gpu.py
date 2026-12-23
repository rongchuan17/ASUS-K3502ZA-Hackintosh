#!/usr/bin/env python3
import http.server
import json
import os
import re
import shutil
import signal
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(BASE_DIR, "224-v25呈现与稳定性验收-20261217"))
import energy  # noqa: E402

EDGE_BIN = "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
HTML_PATH = os.path.join(ROOT, "stress.html")

MODES = [
    (
        "M0_guard_restricted",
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
        "M1_gpu_raster_only_capped",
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
        "M2_full_gpu_capped",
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
        "M3_full_gpu_uncapped",
        "完全原生裸跑(全放开+无显存封顶)",
        [
            "--enable-gpu-rasterization",
            "--enable-zero-copy",
            "--enable-gpu-memory-buffer-compositor-resources",
        ],
    ),
]


def read_sysctl_int(name):
    out = subprocess.check_output(["sysctl", "-n", name], text=True).strip()
    return int(out)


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
                "inUseSysMemoryBytes",
                "gartUsedBytes",
                "textureCount",
                "surfaceCount",
                "agpTextureCreationCount",
                "recoveryCount",
            ):
                m = re.search(rf'"{k}"=(\d+)', line)
                if m:
                    res[k] = int(m.group(1))
        for k in (
            "xe-rec-resets",
            "xe-gpu-reset-diag-count",
            "xe-wake-timeout-count",
            "xe-rcs-single-el-blocks",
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
    out = subprocess.check_output(
        ["ps", "-Ao", "pid,ppid,pcpu,rss,comm,args"], text=True, errors="ignore"
    )
    ws_cpu = 0.0
    gpu_cpu = 0.0
    gpu_rss_mb = 0.0
    gpu_args = ""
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
                gpu_args = args
            elif "--type=renderer" in args:
                rend_cpu += pcpu
                rend_rss_mb += rss / 1024.0
    return {
        "ws_cpu": ws_cpu,
        "edge_total_cpu": total_edge_cpu,
        "edge_total_rss_mb": total_edge_rss_mb,
        "gpu_cpu": gpu_cpu,
        "gpu_rss_mb": gpu_rss_mb,
        "rend_cpu": rend_cpu,
        "rend_rss_mb": rend_rss_mb,
        "gpu_args": gpu_args,
    }


def query_cdp_gpu_info(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2) as r:
            ver = json.loads(r.read().decode())
        return ver
    except Exception:
        return {}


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
            if self.path.startswith("/stress"):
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
                body = self.rfile.read(n)
                store.payload = json.loads(body.decode("utf-8"))
                store.event.set()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")
            else:
                self.send_response(404)
                self.end_headers()

    httpd = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def count_gpu_restarts():
    d = "/Library/Logs/DiagnosticReports"
    if not os.path.isdir(d):
        return 0
    return sum(1 for f in os.listdir(d) if f.endswith(".gpuRestart"))


def run_mode(mode_id, desc, flags, duration_ms=16000, warmup_ms=2500):
    print(f"\n=== Running {mode_id}: {desc} ===", flush=True)
    store = ReportStore()
    httpd, port = start_server(store)
    profile_dir = tempfile.mkdtemp(prefix=f"edge-gpu-test-{mode_id}-")
    cdp_port = 19222 + (abs(hash(mode_id)) % 500)

    url = f"http://127.0.0.1:{port}/stress?mode={mode_id}&duration={duration_ms}&warmup={warmup_ms}"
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
        f"--remote-debugging-port={cdp_port}",
        f"--app={url}",
    ] + flags

    restarts_before = count_gpu_restarts()
    io0 = read_ioaccel_stats()
    defers0 = read_sysctl_int("debug.xepm.async_defers")

    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(warmup_ms / 1000.0 + 0.5)

        # Bring Edge window frontmost so macOS 120Hz VSync renders it at full rate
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
        peak_inuse_mb = 0.0
        peak_temp = e0[2]
        gpu_args_seen = ""
        t_start = time.monotonic()

        while not store.event.is_set() and (time.monotonic() - t_start) < (duration_ms / 1000.0 + 18.0):
            pm = read_proc_tree_metrics(proc.pid)
            if pm["gpu_args"]:
                gpu_args_seen = pm["gpu_args"]
            io_now = read_ioaccel_stats()
            e_now = energy.getenergy()
            peak_temp = max(peak_temp, e_now[2])
            peak_orphan_mb = max(peak_orphan_mb, io_now.get("orphanedReusableSysMemoryBytes", 0) / (1024 * 1024))
            peak_inuse_mb = max(peak_inuse_mb, io_now.get("inUseSysMemoryBytes", 0) / (1024 * 1024))
            samples.append(pm)
            time.sleep(1.0)

        e1 = energy.getenergy()
        io_m1 = read_ioaccel_stats()
        defers_m1 = read_sysctl_int("debug.xepm.async_defers")
        cdp_ver = query_cdp_gpu_info(cdp_port)
    finally:
        # Terminate cleanly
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

    res = {
        "mode_id": mode_id,
        "desc": desc,
        "flags": flags,
        "measure_sec": round(dt, 2),
        "browser": cdp_ver.get("Browser", ""),
        "gpu_process_has_disable_gpu_raster": "--disable-gpu-rasterization" in gpu_args_seen,
        "gpu_process_has_disable_graphite": "--disable-skia-graphite" in gpu_args_seen,
        "gpu_process_has_memcap": "--skia-resource-cache-limit-mb=64" in gpu_args_seen,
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
            "edge_total_cpu_avg": round(avg("edge_total_cpu"), 1),
            "gpu_cpu_avg": round(avg("gpu_cpu"), 1),
            "rend_cpu_avg": round(avg("rend_cpu"), 1),
            "gpu_rss_mb_avg": round(avg("gpu_rss_mb"), 1),
            "edge_total_rss_mb_avg": round(avg("edge_total_rss_mb"), 1),
        },
        "ioaccel": {
            "iosurface_creations_per_sec": round(
                (io_m1.get("iosurfaceTextureCreationCount", 0) - io_m0.get("iosurfaceTextureCreationCount", 0)) / dt, 1
            ),
            "agp_tex_creations_per_sec": round(
                (io_m1.get("agpTextureCreationCount", 0) - io_m0.get("agpTextureCreationCount", 0)) / dt, 1
            ),
            "orphan_mb_start": round(io_m0.get("orphanedReusableSysMemoryBytes", 0) / (1024 * 1024), 1),
            "orphan_mb_peak": round(peak_orphan_mb, 1),
            "orphan_mb_end": round(io_m1.get("orphanedReusableSysMemoryBytes", 0) / (1024 * 1024), 1),
            "orphan_mb_post_exit": round(io_after.get("orphanedReusableSysMemoryBytes", 0) / (1024 * 1024), 1),
            "inuse_mb_peak": round(peak_inuse_mb, 1),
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
    }
    pr = res["page_report"] or {}
    print(
        f"  FPS={pr.get('fps', 0):.2f} P95={pr.get('p95Ms', 0):.2f}ms P99={pr.get('p99Ms', 0):.2f}ms "
        f"Max={pr.get('maxMs', 0):.2f}ms >12ms={pr.get('gt12ms', -1)}/{pr.get('frames', 0)} | "
        f"WS={res['cpu_mem']['ws_cpu_avg']}% GPU={res['cpu_mem']['gpu_cpu_avg']}% Rend={res['cpu_mem']['rend_cpu_avg']}% | "
        f"PKG={res['power']['pkg_w']}W IA={res['power']['ia_w']}W GT={res['power']['gt_w']}W Tpeak={res['power']['temp_peak_c']}C | "
        f"IOSurf/s={res['ioaccel']['iosurface_creations_per_sec']} OrphanPeak={res['ioaccel']['orphan_mb_peak']}MB | "
        f"Resets={res['kernel']['resets_delta']}/{res['kernel']['gpu_restarts_delta']}",
        flush=True,
    )
    return res


def main():
    results = []
    for mode_id, desc, flags in MODES:
        r = run_mode(mode_id, desc, flags)
        results.append(r)
        # Cool down 4 seconds between modes
        time.sleep(4.0)
    out_path = os.path.join(ROOT, "edge158_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nSaved results to {out_path}", flush=True)


if __name__ == "__main__":
    main()
