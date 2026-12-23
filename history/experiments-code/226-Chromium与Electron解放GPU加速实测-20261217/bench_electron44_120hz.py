#!/usr/bin/env python3
import base64
import hashlib
import http.server
import json
import os
import re
import shutil
import socket
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(BASE_DIR, "224-v25呈现与稳定性验收-20261217"))
import energy  # noqa: E402

OPENCODE_BIN = "/Applications/OpenCode.app/Contents/MacOS/OpenCode"
HTML_PATH = os.path.join(ROOT, "ui_120hz.html")
EXCLUDE_FILE = os.path.expanduser(
    "~/Library/Application Support/K3502ZA-AntigravityGPUGuard/exclude.txt"
)

MODES = [
    (
        "E0_v42_ganesh_restricted",
        "v4.2现行(Ganesh+关GPU栅格/ZeroCopy/GMB+封顶)",
        [
            "--disable-skia-graphite",
            "--disable-gpu-rasterization",
            "--disable-zero-copy",
            "--disable-gpu-memory-buffer-compositor-resources",
            "--force-gpu-mem-available-mb=256",
            "--force-gpu-mem-discardable-limit-mb=64",
            "--skia-resource-cache-limit-mb=64",
        ],
    ),
    (
        "E1_ganesh_gpu_raster_capped",
        "方案A(Ganesh+开GPU栅格+关ZeroCopy/GMB+封顶)",
        [
            "--disable-skia-graphite",
            "--enable-gpu-rasterization",
            "--disable-zero-copy",
            "--disable-gpu-memory-buffer-compositor-resources",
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
            "--force-gpu-mem-available-mb=256",
            "--force-gpu-mem-discardable-limit-mb=64",
            "--skia-resource-cache-limit-mb=64",
        ],
    ),
]


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def kill_all_opencode():
    subprocess.run(["pkill", "-TERM", "-f", "/Applications/OpenCode.app/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(25):
        r = subprocess.run(["pgrep", "-f", "/Applications/OpenCode.app/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if r.returncode != 0:
            return
        time.sleep(0.2)
    subprocess.run(["pkill", "-KILL", "-f", "/Applications/OpenCode.app/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.5)


class SimpleWS:
    def __init__(self, ws_url: str, timeout: float = 5.0):
        u = urllib.parse.urlparse(ws_url)
        self.sock = socket.create_connection((u.hostname, u.port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        path = u.path + (f"?{u.query}" if u.query else "")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {u.hostname}:{u.port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("WS handshake closed")
            buf += chunk
        self._buf = buf.split(b"\r\n\r\n", 1)[1]
        self._id = 0

    def _read_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("WS EOF")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def send_text(self, s: str):
        data = s.encode("utf-8")
        mask = os.urandom(4)
        hdr = bytearray([0x81])
        n = len(data)
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr.extend(struct.pack("!H", n))
        else:
            hdr.append(0x80 | 127)
            hdr.extend(struct.pack("!Q", n))
        hdr.extend(mask)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
        self.sock.sendall(bytes(hdr) + masked)

    def recv_text(self) -> str:
        while True:
            b0, b1 = self._read_exact(2)
            op = b0 & 0x0F
            masked = (b1 & 0x80) != 0
            ln = b1 & 0x7F
            if ln == 126:
                ln = struct.unpack("!H", self._read_exact(2))[0]
            elif ln == 127:
                ln = struct.unpack("!Q", self._read_exact(8))[0]
            mask = self._read_exact(4) if masked else None
            payload = self._read_exact(ln)
            if mask:
                payload = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
            if op == 1:
                return payload.decode("utf-8", errors="replace")
            if op == 8:
                raise RuntimeError("WS close")

    def call(self, method: str, params=None):
        self._id += 1
        cid = self._id
        self.send_text(json.dumps({"id": cid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.recv_text())
            if msg.get("id") == cid:
                return msg

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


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


def count_gpu_restarts() -> int:
    d = "/Library/Logs/DiagnosticReports"
    return sum(1 for f in os.listdir(d) if f.endswith(".gpuRestart")) if os.path.isdir(d) else 0


def run_mode(mode_id: str, desc: str, flags, duration_ms: int = 16000, warmup_ms: int = 2500):
    print(f"\n=== Running {mode_id}: {desc} ===", flush=True)
    kill_all_opencode()
    store = ReportStore()
    httpd, http_port = start_server(store)
    cdp_port = 19500 + (abs(hash(mode_id)) % 300)

    cmd = [
        OPENCODE_BIN,
        f"--remote-debugging-port={cdp_port}",
    ] + flags

    restarts_before = count_gpu_restarts()
    io0 = read_ioaccel_stats()
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    feature_status = {}
    samples = []
    vm_info = {}
    gpu_args_seen = ""
    peak_temp = 0
    peak_orphan_mb = 0.0
    e0 = e1 = None
    io_m0 = io_m1 = io0
    defers_m0 = defers_m1 = 0

    try:
        # Wait for CDP page target
        page_ws = None
        browser_ws = None
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json/version", timeout=1.0) as r:
                    ver = json.loads(r.read().decode())
                    browser_ws = ver.get("webSocketDebuggerUrl")
                with urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json/list", timeout=1.0) as r:
                    targets = json.loads(r.read().decode())
                    for t in targets:
                        if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                            page_ws = t["webSocketDebuggerUrl"]
                            break
                if page_ws and browser_ws:
                    break
            except Exception:
                pass
            time.sleep(0.25)

        # Query exact GPU featureStatus via browser CDP
        if browser_ws:
            try:
                bws = SimpleWS(browser_ws)
                sys_info = bws.call("SystemInfo.getInfo")
                bws.close()
                fs = sys_info.get("result", {}).get("gpu", {}).get("featureStatus", {})
                for k in ("skia_graphite", "gpu_compositing", "gpu_rasterization", "zero_copy", "metal", "canvas_oop_rasterization", "webgl", "webgl2"):
                    if k in fs:
                        feature_status[k] = fs[k]
            except Exception as ex:
                feature_status["cdp_err"] = str(ex)

        # Bring OpenCode frontmost
        try:
            subprocess.run(
                ["osascript", "-e", f'tell application "System Events" to set frontmost of (first process whose unix id is {proc.pid}) to true'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
            )
        except Exception:
            pass

        # Navigate OpenCode's Electron 44.9.1 window to our 120Hz UI scroll benchmark
        url = f"http://127.0.0.1:{http_port}/ui?mode={mode_id}&duration={duration_ms}&warmup={warmup_ms}"
        if page_ws:
            pws = SimpleWS(page_ws)
            pws.call("Page.navigate", {"url": url})
            pws.close()

        time.sleep(warmup_ms / 1000.0 + 0.5)

        e0 = energy.getenergy()
        peak_temp = e0[2]
        io_m0 = read_ioaccel_stats()
        defers_m0 = read_sysctl_int("debug.xepm.async_defers")

        last_gpu_pid = 0
        t_start = time.monotonic()
        while not store.event.is_set() and (time.monotonic() - t_start) < (duration_ms / 1000.0 + 18.0):
            pm = read_proc_tree_metrics(proc.pid)
            if pm["gpu_pid"]:
                last_gpu_pid = pm["gpu_pid"]
                gpu_args_seen = pm["gpu_args"]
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
        kill_all_opencode()
        httpd.shutdown()

    io_after = read_ioaccel_stats()
    restarts_after = count_gpu_restarts()

    dt = max(0.001, (e1[0] - e0[0]) / 1e9) if (e0 and e1) else (duration_ms / 1000.0)
    unit = 2.0 ** (-e1[3]) if e1 else 1.0
    dw = lambda a, b: ((b - a) & 0xFFFFFFFF) * unit / dt
    avg = lambda key: sum(s[key] for s in samples) / max(1, len(samples))
    mx = lambda key: max((s[key] for s in samples), default=0.0)

    res = {
        "mode_id": mode_id,
        "desc": desc,
        "flags": flags,
        "measure_sec": round(dt, 2),
        "feature_status": feature_status,
        "page_report": store.payload,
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
        f"  features={feature_status}\n"
        f"  FPS={pr.get('fps', 0):.2f} P50={pr.get('p50Ms', 0):.2f}ms P95={pr.get('p95Ms', 0):.2f}ms P99={pr.get('p99Ms', 0):.2f}ms "
        f"Max={pr.get('maxMs', 0):.2f}ms >12ms={pr.get('gt12ms', -1)}/{pr.get('frames', 0)} | "
        f"WS={res['cpu_mem']['ws_cpu_avg']}% (max {res['cpu_mem']['ws_cpu_max']}%) GPU={res['cpu_mem']['gpu_cpu_avg']}% Rend={res['cpu_mem']['rend_cpu_avg']}% | "
        f"PKG={res['power']['pkg_w']}W IA={res['power']['ia_w']}W GT={res['power']['gt_w']}W Tpeak={res['power']['temp_peak_c']}C | "
        f"RCS={res['kernel']['rcs_submits_delta']} BCS={res['kernel']['bcs_submits_delta']} Defers/s={res['kernel']['async_defers_per_sec']} | "
        f"vmmap={vm_info} | Resets={res['kernel']['resets_delta']}/{res['kernel']['gpu_restarts_delta']}",
        flush=True,
    )
    return res


def main():
    orig_exclude = open(EXCLUDE_FILE, "rb").read()
    orig_sha = sha256_bytes(orig_exclude)
    results = []
    try:
        patched = orig_exclude + b"\n# TEMP BENCHMARK EXCLUSION\nai.opencode.desktop\n"
        with open(EXCLUDE_FILE, "wb") as f:
            f.write(patched)
        for mode_id, desc, flags in MODES:
            results.append(run_mode(mode_id, desc, flags))
            time.sleep(3.0)
    finally:
        kill_all_opencode()
        with open(EXCLUDE_FILE, "wb") as f:
            f.write(orig_exclude)
        restored_sha = sha256_bytes(open(EXCLUDE_FILE, "rb").read())
        assert restored_sha == orig_sha, f"exclude.txt mismatch: {restored_sha} != {orig_sha}"
        print(f"\nRestored exclude.txt cleanly (sha256={restored_sha})", flush=True)

    out_path = os.path.join(ROOT, "electron44_120hz_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"Saved results to {out_path}", flush=True)


if __name__ == "__main__":
    main()
