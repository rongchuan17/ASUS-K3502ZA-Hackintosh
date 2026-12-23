#!/usr/bin/env python3
import ctypes, re, struct, subprocess, time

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
        "xe-perf-submits-last-1s",
        "xe-fw-hold-render-ms",
        "xe-fw-hold-blitter-ms",
        "xe-fw-bcs-render-isolated",
        "recoveryCount",
        "orphanedReusableSysMemoryBytes",
        "orphanedReusableSysMemoryCount",
        "gartUsedBytes",
    ]:
        m = re.search(rf'"{k}"\s*=\s*(\d+)', out)
        if m:
            res[k] = int(m.group(1))
    return res

e0 = read_energy()
io0 = read_ioreg()
samples_busy = []
samples_floor = []
samples_t = []
for _ in range(8):
    time.sleep(0.5)
    ex = read_energy()
    samples_busy.append(ex["gt_busy"])
    samples_floor.append(ex["gt_floor"])
    samples_t.append(ex["pkg_t"])
e1 = read_energy()
io1 = read_ioreg()
dt = max(e1["t"] - e0["t"], 1e-6)

print(f"=== LIVE 4.0s WINDOW (dt={dt:.2f}s) ===")
print(f"Power: PKG={(e1['pkg_j']-e0['pkg_j'])/dt:.2f} W | IA={(e1['ia_j']-e0['ia_j'])/dt:.2f} W | GT={(e1['gt_j']-e0['gt_j'])/dt:.2f} W")
print(f"Temp/GT: PkgT={min(samples_t)}..{max(samples_t)} C (last {e1['pkg_t']} C) | gt_busy={samples_busy}% | gt_floor={samples_floor} MHz")
print(
    f"Submits/s: RCS={(io1['xe-perf-rb-submits-rcs']-io0['xe-perf-rb-submits-rcs'])/dt:.1f}/s | "
    f"BCS={(io1['xe-perf-rb-submits-bcs']-io0['xe-perf-rb-submits-bcs'])/dt:.1f}/s | "
    f"CCS={(io1['xe-perf-rb-submits-ccs']-io0['xe-perf-rb-submits-ccs'])/dt:.1f}/s | "
    f"last1s={io1.get('xe-perf-submits-last-1s')}"
)
print(
    f"ForceWake/s: render={(io1['xe-fw-hold-render-ms']-io0['xe-fw-hold-render-ms'])/dt:.1f} ms/s | "
    f"blitter={(io1['xe-fw-hold-blitter-ms']-io0['xe-fw-hold-blitter-ms'])/dt:.1f} ms/s | "
    f"bcs_iso={(io1['xe-fw-bcs-render-isolated']-io0['xe-fw-bcs-render-isolated'])/dt:.1f}/s"
)
print(
    f"Kernel/s: single_el={(e1['single_el']-e0['single_el'])/dt:.1f}/s | "
    f"rcs_single_el={(e1['rcs_single_el']-e0['rcs_single_el'])/dt:.1f}/s | "
    f"async_defers={(e1['async_defers']-e0['async_defers'])/dt:.1f}/s"
)
print(
    f"Health: recoveryCount={io1.get('recoveryCount')} | "
    f"gartUsed={io1.get('gartUsedBytes',0)/(1024**2):.1f} MB | "
    f"orphan={io1.get('orphanedReusableSysMemoryBytes',0)/(1024**3):.2f} GB ({io1.get('orphanedReusableSysMemoryCount')} objs)"
)

print("\n=== ACTIVE CODEX / WINDOWSERVER PROCESSES ===")
ps_out = subprocess.check_output(["ps", "-Ao", "pid,lstart,pcpu,rss,time,comm"], text=True, errors="ignore")
for line in ps_out.splitlines():
    if any(k in line for k in ["WindowServer", "Codex", "PID"]):
        if "crashpad" not in line:
            print(line)
