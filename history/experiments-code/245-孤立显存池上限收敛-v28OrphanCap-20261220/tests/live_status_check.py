#!/usr/bin/env python3
"""Comprehensive live health, orphan-pool, GPU, power, and soak-status check."""
import ctypes
import re
import struct
import subprocess as sp
import time
from pathlib import Path


def run(cmd):
    p = sp.run(cmd, capture_output=True, text=True, errors="ignore")
    return p.returncode, p.stdout, p.stderr


def read_accel():
    _, out, _ = run(["ioreg", "-r", "-c", "IntelAccelerator", "-d", "1"])
    perf_blocks = re.findall(r'"PerformanceStatistics"\s*=\s*\{([^}]+)\}', out)
    blob = perf_blocks[-1] if perf_blocks else out
    d = {}
    for k in [
        "orphanedReusableSysMemoryBytes",
        "orphanedReusableSysMemoryCount",
        "orphanedNonReusableSysMemoryBytes",
        "orphanedNonReusableSysMemoryCount",
        "orphanedReusableVidMemoryBytes",
        "orphanedReusableVidMemoryCount",
        "orphanedReusableSysMemoryHitRate",
        "gartUsedBytes",
        "gartSizeBytes",
        "gartFreeBytes",
        "inUseSysMemoryBytes",
        "textureCount",
        "surfaceCount",
        "recoveryCount",
        "Device Utilization %",
        "Device Unit 0 Utilization %",
        "Device Unit 1 Utilization %",
        "Device Unit 2 Utilization %",
        "Device Unit 3 Utilization %",
    ]:
        m = re.search(rf'"{re.escape(k)}"\s*=\s*(\d+)', blob)
        if m:
            d[k] = int(m.group(1))
    for k in [
        "xe-perf-rb-submits-rcs",
        "xe-perf-rb-submits-bcs",
        "xe-perf-rb-submits-ccs",
        "xe-perf-submits-last-1s",
        "xe-fw-hold-render-ms",
        "xe-fw-hold-blitter-ms",
        "xe-fw-bcs-render-isolated",
    ]:
        m = re.search(rf'"{re.escape(k)}"\s*=\s*(\d+)', out)
        if m:
            d[k] = int(m.group(1))
    return d


lib = ctypes.CDLL(None)


def read_xepm_raw(name):
    v = ctypes.create_string_buffer(256)
    sz = ctypes.c_size_t(256)
    if lib.sysctlbyname(("debug.xepm." + name).encode(), v, ctypes.byref(sz), None, 0) != 0:
        return None
    return v.raw[: sz.value]


def read_xepm():
    t = time.monotonic()
    raw = read_xepm_raw("sensors")
    res = {"t": t}
    if raw and len(raw) >= 112:
        version, n, tj, h, u, pkg, ia, gt = struct.unpack("<4I64xI4x3Q", raw[:112])
        scale = 1.0 / (1 << u)
        res.update(pkg_j=pkg * scale, ia_j=ia * scale, gt_j=gt * scale, pkg_t=h)
    for k in (
        "gt_cur_floor_mhz",
        "gt_busy_pct",
        "single_el_blocks",
        "rcs_single_el_blocks",
        "async_defers",
        "async_ccs_defers",
        "rec_801_seen",
        "hwp",
        "hwp_auto",
        "hwp_syncs",
        "epp",
        "csb_sem_fix_n",
        "csb_sem_fix_bcs",
        "fw_grace_hits",
        "fw_grace_misses",
    ):
        b = read_xepm_raw(k)
        if b is not None:
            res[k] = int.from_bytes(b, "little", signed=False)
    return res


def main():
    print("=== UPTIME & LOAD ===")
    print(run(["uptime"])[1].strip())

    print("=== PMSET STATS & BATT ===")
    print(run(["pmset", "-g", "stats"])[1].strip())
    print(run(["pmset", "-g", "batt"])[1].strip())

    print("=== KEXT ===")
    _, out, err = run(["kextstat", "-b", "com.StezzaPilot.NootedGreen"])
    print(out.strip() or err.strip())

    print("=== ROOT IOREG KEY PROPS ===")
    _, root_out, _ = run(["ioreg", "-l", "-w0", "-d1"])
    for k in (
        "asus-orphan-cap-state",
        "asus-bcs-wake-source-build",
        "asus-ui-timeout-build",
        "asus-wfs-fast-state",
        "asus-d13tc2-state",
    ):
        for line in root_out.splitlines():
            if f'"{k}"' in line:
                print(" ", line.strip())

    e0 = read_xepm()
    a0 = read_accel()
    busy_s, floor_s, temp_s = [], [], []
    for _ in range(8):
        time.sleep(0.5)
        ex = read_xepm()
        busy_s.append(ex.get("gt_busy_pct"))
        floor_s.append(ex.get("gt_cur_floor_mhz"))
        temp_s.append(ex.get("pkg_t"))
    e1 = read_xepm()
    a1 = read_accel()
    dt = max(e1["t"] - e0["t"], 1e-6)

    print("=== GPU MEMORY & HEALTH ===")
    inuse = a1.get("inUseSysMemoryBytes", -1)
    underflow = inuse > (1 << 60)
    inuse_str = f"UNDERFLOW({inuse})" if underflow else f"{inuse / (1024**2):.1f} MB"
    rec = a1.get("recoveryCount")
    rec801 = e1.get("rec_801_seen")
    csb_n = e1.get("csb_sem_fix_n")
    csb_b = e1.get("csb_sem_fix_bcs")
    print(f"recoveryCount={rec} | rec_801_seen={rec801} | csb_sem_fix={csb_n}/{csb_b}")

    osys_mb = a1.get("orphanedReusableSysMemoryBytes", 0) / (1024**2)
    osys_cnt = a1.get("orphanedReusableSysMemoryCount")
    osys_hr = a1.get("orphanedReusableSysMemoryHitRate")
    nonr_mb = a1.get("orphanedNonReusableSysMemoryBytes", 0) / (1024**2)
    ovid_mb = a1.get("orphanedReusableVidMemoryBytes", 0) / (1024**2)
    print(f"orphanSys={osys_mb:.1f} MB ({osys_cnt} objs, hitRate={osys_hr}) | nonReuse={nonr_mb:.1f} MB | orphanVid={ovid_mb:.1f} MB")

    gart_u = a1.get("gartUsedBytes", 0) / (1024**2)
    gart_s = a1.get("gartSizeBytes", 0) / (1024**3)
    tex_c = a1.get("textureCount")
    surf_c = a1.get("surfaceCount")
    print(f"gartUsed={gart_u:.1f} MB / {gart_s:.1f} GB | inUseSys={inuse_str} | textures={tex_c} | surfaces={surf_c}")

    print(f"=== LIVE {dt:.2f}s POWER / FREQ / SUBMITS ===")
    if "pkg_j" in e0 and "pkg_j" in e1:
        pkg_w = (e1["pkg_j"] - e0["pkg_j"]) / dt
        ia_w = (e1["ia_j"] - e0["ia_j"]) / dt
        gt_w = (e1["gt_j"] - e0["gt_j"]) / dt
        print(f"Power: PKG={pkg_w:.2f} W | IA={ia_w:.2f} W | GT={gt_w:.2f} W")
        print(f"Temp: PkgT={min(temp_s)}..{max(temp_s)} C (last {e1.get('pkg_t')} C)")
    print(
        f"GT: busy={busy_s}% | floor={floor_s} MHz | "
        f"HWP={e1.get('hwp')} auto={e1.get('hwp_auto')} syncs={e1.get('hwp_syncs')} epp={e1.get('epp')}"
    )
    if "xe-perf-rb-submits-rcs" in a0 and "xe-perf-rb-submits-rcs" in a1:
        rcs_s = (a1["xe-perf-rb-submits-rcs"] - a0["xe-perf-rb-submits-rcs"]) / dt
        bcs_s = (a1["xe-perf-rb-submits-bcs"] - a0["xe-perf-rb-submits-bcs"]) / dt
        ccs_s = (a1["xe-perf-rb-submits-ccs"] - a0["xe-perf-rb-submits-ccs"]) / dt
        last1s = a1.get("xe-perf-submits-last-1s")
        print(f"Submits/s: RCS={rcs_s:.1f}/s | BCS={bcs_s:.1f}/s | CCS={ccs_s:.1f}/s | last1s={last1s}")
        fw_r = (a1["xe-fw-hold-render-ms"] - a0["xe-fw-hold-render-ms"]) / dt
        fw_b = (a1["xe-fw-hold-blitter-ms"] - a0["xe-fw-hold-blitter-ms"]) / dt
        biso = (a1["xe-fw-bcs-render-isolated"] - a0["xe-fw-bcs-render-isolated"]) / dt
        print(f"ForceWake/s: render={fw_r:.1f} ms/s | blitter={fw_b:.1f} ms/s | bcs_iso={biso:.1f}/s")
        print(
            f"Totals: RCS={a1['xe-perf-rb-submits-rcs']} BCS={a1['xe-perf-rb-submits-bcs']} "
            f"CCS={a1['xe-perf-rb-submits-ccs']} bcs_iso={a1['xe-fw-bcs-render-isolated']}"
        )
    sel_s = (e1.get("single_el_blocks", 0) - e0.get("single_el_blocks", 0)) / dt
    rsel_s = (e1.get("rcs_single_el_blocks", 0) - e0.get("rcs_single_el_blocks", 0)) / dt
    adef_s = (e1.get("async_defers", 0) - e0.get("async_defers", 0)) / dt
    print(f"Kernel/s: single_el={sel_s:.1f}/s | rcs_single_el={rsel_s:.1f}/s | async_defers={adef_s:.1f}/s")

    print("=== TOP CPU PROCESSES ===")
    _, ps_out, _ = run(["ps", "-Arco", "pid,pcpu,pmem,rss,time,comm"])
    for line in ps_out.splitlines()[:15]:
        print(line)

    print("=== CODEX / ANTIGRAVITY / WINDOWSERVER ===")
    _, ps_all, _ = run(["ps", "-Ao", "pid,pcpu,rss,time,comm"])
    for line in ps_all.splitlines():
        if any(k in line for k in ("WindowServer", "Codex", "Antigravity", "PID")) and "crashpad" not in line:
            print(line)

    print("=== MEMORY PRESSURE (VM_STAT) ===")
    _, vm_out, _ = run(["memory_pressure", "-Q"])
    print(vm_out.strip())

    print("=== RECENT DIAGNOSTIC REPORTS (LAST 24H) ===")
    now = time.time()
    for d in [Path("/Library/Logs/DiagnosticReports"), Path.home() / "Library/Logs/DiagnosticReports"]:
        if d.exists():
            for p in sorted(d.glob("*"), key=lambda x: x.stat().st_mtime, reverse=True):
                if p.is_file() and now - p.stat().st_mtime < 86400:
                    ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(p.stat().st_mtime))
                    print(f"  {ts}  {p}")


if __name__ == "__main__":
    main()
