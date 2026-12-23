#!/usr/bin/env python3
"""Read-only live CCS6 acceptance capture (IORegistry, reset/timeout blobs, kernel logs, GPU stats)."""
from pathlib import Path
import datetime as dt
import json, plistlib, re, struct, subprocess as sp

CCS6_DIR = Path(__file__).resolve().parents[1]


def decode_reset_blob(raw: bytes):
    # ASUSGpuResetDiag::Buffer: uint32_t next, pad, Record records[8] (check size dynamically)
    if len(raw) < 8:
        return {"raw_len": len(raw)}
    nxt = struct.unpack_from("<I", raw, 0)[0]
    return {"next": nxt, "raw_len": len(raw)}


def reporttime(name):
    m = re.search(r"_(\d{4}-\d\d-\d\d-\d{6})_", name)
    return dt.datetime.strptime(m[1], "%Y-%m-%d-%H%M%S").timestamp() if m else 0


def main():
    boot_uuid = sp.check_output(["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"], text=True).strip()
    boot_sec = int(re.search(r"sec = (\d+)", sp.check_output(["/usr/sbin/sysctl", "-n", "kern.boottime"], text=True))[1])
    boot_iso = dt.datetime.fromtimestamp(boot_sec).strftime("%Y-%m-%d %H:%M:%S")

    ks = sp.check_output(["/usr/bin/kmutil", "showloaded", "--list-only", "--bundle-identifier", "com.StezzaPilot.NootedGreen"], text=True).strip()
    raw_io = sp.check_output(["/usr/sbin/ioreg", "-lw0"], text=True, errors="replace", timeout=30)
    xe_nums = {k: int(v) for k, v in re.findall(r'"xe-([^"]+)" = (\d+)', raw_io)}

    # PerformanceStatistics from IntelAccelerator
    perf_m = re.search(r'"PerformanceStatistics" = \{([^}]+)\}', raw_io)
    perf = {}
    if perf_m:
        for k, v in re.findall(r'"([^"]+)"=(-?\d+)', perf_m.group(1)):
            perf[k] = int(v)

    # DiagnosticReports since boot
    diag_dir = Path("/Library/Logs/DiagnosticReports")
    gpu_restarts = []
    if diag_dir.is_dir():
        for p in sorted(diag_dir.iterdir()):
            if p.name.endswith(".gpuRestart") and reporttime(p.name) >= boot_sec:
                gpu_restarts.append(p.name)

    # Kernel logs since boot (GPUREC, timeout, Hang, restart, IOAccelerator, XeNG)
    pred = (
        '(eventMessage CONTAINS "GPUREC" OR eventMessage CONTAINS "XeNG" '
        'OR eventMessage CONTAINS "gpuRestart" OR eventMessage CONTAINS "Signature" '
        'OR eventMessage CONTAINS "no channel" OR eventMessage CONTAINS "timeout" '
        'OR eventMessage CONTAINS "Hang" OR eventMessage CONTAINS "resetGraphicsEngine" '
        'OR eventMessage CONTAINS "stamp") AND (process == "kernel")'
    )
    klog = sp.check_output(
        ["/usr/bin/log", "show", "--style", "compact", "--start", boot_iso, "--predicate", pred],
        text=True, errors="replace", timeout=30,
    )

    # Thermal / power
    therm = sp.check_output(["/usr/bin/pmset", "-g", "therm"], text=True, errors="replace").strip()
    batt = sp.check_output(["/usr/bin/pmset", "-g", "batt"], text=True, errors="replace").strip()

    # Decode root properties asus-gpu-reset-v1 and asus-ui-timeout-v1 via ioreg -d 1 -a
    root_xml = sp.check_output(["/usr/sbin/ioreg", "-d", "1", "-a"], timeout=15)
    root_plist = plistlib.loads(root_xml) if root_xml.strip() else {}
    root_props = root_plist if isinstance(root_plist, dict) else (root_plist[0] if root_plist else {})
    reset_blob = root_props.get("asus-gpu-reset-v1", b"")
    ui_blob = root_props.get("asus-ui-timeout-v1", b"")
    stranded_blob = root_props.get("asus-timeout-stranded-diag-v1", b"")

    out_dir = CCS6_DIR / "acceptance" / dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out_dir.mkdir(parents=True)
    if reset_blob:
        (out_dir / "asus-gpu-reset-v1.bin").write_bytes(reset_blob)
    if ui_blob:
        (out_dir / "asus-ui-timeout-v1.bin").write_bytes(ui_blob)
    if stranded_blob:
        (out_dir / "asus-timeout-stranded-diag-v1.bin").write_bytes(stranded_blob)
    (out_dir / "kernel.log").write_text(klog)

    keys_focus = [
        # Resets & recovery
        "rec-resets", "rec-sibrestores", "rec-sibreplays", "rec-ownfix", "rec-exfix", "rec-rcu", "rec-last",
        "rec-ccs-hws-result", "rec-last-actions", "rec-pend-resubmits",
        "rec-801-seen", "rec-rcs-reset-ok", "rec-rcs-reset-fail", "rec-rcs-post-cb-ok",
        "rec-wa-reapplies", "rec-wa-last-mask",
        # CCS5 sibling tail & resume
        "ccs-sib-tail-fixes", "ccs-sib-tail-stage", "ccs-sib-tail-value",
        "rcs-sib-tail-fixes", "rcs-sib-tail-stage", "rcs-sib-tail-value",
        "ccs-resume-notifies", "rcs-sib-resume-notifies", "ccs-duplicate-null",
        "ccs2-order", "ccs2-rcs-pending", "ccs2-rcs-complete", "ccs2-rcs-us",
        # CCS6 L3 / MOCS restore
        "rec-l3mocs-snap-ok", "rec-l3mocs-restores",
        "rec-l3mocs-lncf-changed", "rec-l3mocs-lncf-verified",
        "rec-l3mocs-other-changed", "rec-l3mocs-other-verified",
        "rec-l3mocs-mismatch",
        "rec-l3mocs-b060-pre", "rec-l3mocs-b060-wiped", "rec-l3mocs-b060-post",
        "rec-l3mocs-b134-pre", "rec-l3mocs-b134-wiped", "rec-l3mocs-b134-post",
        # Health & perf
        "gt-adaptive", "gt-cur-floor-mhz", "gt-busy-pct",
        "ccs-timeout-seen-mask", "ccs-timeout-repeated-mask", "ccs-timeout-empty-mask", "ccs-timeout-invalid-mask",
        "stranded-null-timeouts", "stranded-wait-count", "stranded-work-count", "stranded-wakes",
        "csb-invalid-bank-guards", "wake-timeout-count", "fw-underflow", "fw-leakdrops",
        "rcs-idle-wait-timeouts", "rcs-switch-wait-timeouts", "ccs-switch-wait-timeouts", "bcs-idle-wait-timeouts",
    ]
    focus = {k: xe_nums.get(k) for k in keys_focus if k in xe_nums}

    summary = {
        "capture_dir": str(out_dir),
        "boot_session_uuid": boot_uuid,
        "boot_time": boot_iso,
        "kmutil": ks,
        "gpu_restarts_since_boot": gpu_restarts,
        "focus_telemetry": focus,
        "performance_statistics": perf,
        "reset_blob_len": len(reset_blob),
        "ui_blob_len": len(ui_blob),
        "kernel_log_lines": len(klog.splitlines()),
        "therm": therm,
        "batt": batt,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")

    print(f"Capture dir: {out_dir}")
    print(f"Boot: {boot_iso} ({boot_uuid})")
    print(f"kmutil: {ks}")
    print(f"gpuRestart reports since boot: {gpu_restarts}")
    print("\n=== Focus Telemetry ===")
    for k in keys_focus:
        if k in focus:
            v = focus[k]
            if k.startswith("rec-l3mocs-b") or k in ("rec-rcu", "rec-last", "rec-wa-last-mask", "ccs-sib-tail-value", "rcs-sib-tail-value"):
                print(f"  xe-{k} = 0x{v:08x} ({v})")
            else:
                print(f"  xe-{k} = {v}")
    print("\n=== PerformanceStatistics ===")
    for k, v in sorted(perf.items()):
        print(f"  {k} = {v}")
    print(f"\n=== Kernel Log ({len(klog.splitlines())} lines) ===")
    for l in klog.splitlines()[-60:]:
        print(" ", l)
    print("\n=== Power / Therm ===")
    print(batt)
    print(therm)


if __name__ == "__main__":
    main()
