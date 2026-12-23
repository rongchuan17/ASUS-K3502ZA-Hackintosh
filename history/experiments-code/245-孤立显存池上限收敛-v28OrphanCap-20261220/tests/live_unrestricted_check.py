#!/usr/bin/env python3
import ctypes
import re
import struct
import subprocess as sp
import time

lib = ctypes.CDLL(None)


def xepm(name):
    v = ctypes.create_string_buffer(256)
    sz = ctypes.c_size_t(256)
    if lib.sysctlbyname(("debug.xepm." + name).encode(), v, ctypes.byref(sz), None, 0) != 0:
        return None
    return v.raw[:sz.value]


def energy():
    t = time.monotonic()
    _, _, _, h, u, pkg, ia, gt = struct.unpack("<4I64xI4x3Q", xepm("sensors"))
    s = 1.0 / (1 << u)
    return {
        "t": t,
        "pkg": pkg * s,
        "ia": ia * s,
        "gt": gt * s,
        "temp": h,
        "floor": int.from_bytes(xepm("gt_cur_floor_mhz"), "little"),
        "busy": int.from_bytes(xepm("gt_busy_pct"), "little"),
    }


def ioreg_stats():
    out = sp.check_output(["/usr/sbin/ioreg", "-r", "-c", "IntelAccelerator", "-d", "1"], text=True, errors="ignore")
    res = {}
    for k in [
        "xe-perf-rb-submits-rcs",
        "xe-perf-rb-submits-bcs",
        "xe-perf-rb-submits-ccs",
        "xe-fw-hold-render-ms",
        "xe-fw-hold-blitter-ms",
        "xe-fw-bcs-render-isolated",
        "recoveryCount",
        "orphanedReusableSysMemoryBytes",
        "orphanedReusableSysMemoryCount",
        "inUseSysMemoryBytes",
        "gartUsedBytes",
    ]:
        m = re.search(rf'"{k}"\s*=\s*(\d+)', out)
        if m:
            res[k] = int(m.group(1))
    return res


e0 = energy()
io0 = ioreg_stats()
busys, floors, temps = [], [], []
for _ in range(8):
    time.sleep(0.5)
    ex = energy()
    busys.append(ex["busy"])
    floors.append(ex["floor"])
    temps.append(ex["temp"])
e1 = energy()
io1 = ioreg_stats()
dt = max(e1["t"] - e0["t"], 1e-6)

print(f"=== LIVE 4.0s (dt={dt:.2f}s) ===")
print(f"Power: PKG={(e1['pkg']-e0['pkg'])/dt:.2f} W | IA={(e1['ia']-e0['ia'])/dt:.2f} W | GT={(e1['gt']-e0['gt'])/dt:.2f} W")
print(f"Temp/GT: PkgT={min(temps)}..{max(temps)} C (last {e1['temp']} C) | gt_busy={busys}% | gt_floor={floors} MHz")
print(
    f"Submits/s: RCS={(io1['xe-perf-rb-submits-rcs']-io0['xe-perf-rb-submits-rcs'])/dt:.1f}/s | "
    f"BCS={(io1['xe-perf-rb-submits-bcs']-io0['xe-perf-rb-submits-bcs'])/dt:.1f}/s | "
    f"CCS={(io1['xe-perf-rb-submits-ccs']-io0['xe-perf-rb-submits-ccs'])/dt:.1f}/s | "
    f"bcs_iso={(io1['xe-fw-bcs-render-isolated']-io0['xe-fw-bcs-render-isolated'])/dt:.1f}/s"
)
inuse = io1.get("inUseSysMemoryBytes", 0)
uf = inuse > (1 << 50)
print(
    f"Health: recoveryCount={io1.get('recoveryCount')} | "
    f"gartUsed={io1.get('gartUsedBytes', 0)/1048576:.1f} MiB | "
    f"inUse={(-1.0 if uf else inuse/1048576):.1f} MiB (underflow={int(uf)}) | "
    f"orphan={io1.get('orphanedReusableSysMemoryBytes', 0)/1048576:.1f} MiB "
    f"({io1.get('orphanedReusableSysMemoryCount')} objs)"
)

ps = sp.check_output(["/bin/ps", "-Ao", "pid,pcpu,rss,args"], text=True, errors="ignore")
guard_hits = [
    l for l in ps.splitlines()
    if any(f in l for f in ["--disable-skia-graphite", "--disable-gpu-rasterization", "--disable-zero-copy", "antigravity-gpu-guard"])
    and "live_unrestricted_check" not in l
]
print(f"Guard/legacy-flag processes: {len(guard_hits)}")
for l in guard_hits:
    print(" ", l[:150])

print("=== KEY GPU/UI PROCESSES ===")
for l in ps.splitlines():
    if any(k in l for k in ["WindowServer", "Antigravity Helper (GPU)", "Codex (Aperitif)"]) and "crashpad" not in l:
        parts = l.strip().split(None, 3)
        if len(parts) >= 4:
            print(f"  PID={parts[0]} CPU={parts[1]}% RSS={int(parts[2])/1024:.1f}MB  {parts[3][:120]}")
