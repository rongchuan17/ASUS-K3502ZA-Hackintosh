#!/usr/bin/env python3
"""Capture and decode live post-Geekbench CCS5 telemetry, IORegistry blobs, and kernel GPU logs."""
from pathlib import Path
import datetime as dt
import json, plistlib, re, struct, subprocess as sp, sys

CCS5_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CCS5_DIR / "tools"))
from decode import decode as decode_gpr1


def parse_ioreg_blobs(raw_xml_bytes):
    root = plistlib.loads(raw_xml_bytes)
    found = {}
    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in (
                    "asus-gpu-reset-diag-v1",
                    "asus-ui-timeout-diag-v1",
                    "asus-timeout-stranded-diag-v1",
                    "asus-ccs-orphan-state-v2",
                    "asus-rcs-801-diag-v4",
                ) and isinstance(v, (bytes, bytearray)):
                    found[k] = bytes(v)
                elif isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(node, list):
            for item in node:
                walk(item)
    walk(root)
    return found


def decode_ui_timeout(b):
    if len(b) < 32:
        return {"error": f"short len {len(b)}"}
    magic, ver, cap, nxt, rbytes, busy = struct.unpack_from("<6I", b, 0)
    return {"magic": hex(magic), "version": ver, "capacity": cap, "next": nxt, "recordBytes": rbytes, "busy": busy}


def decode_stranded(b):
    if len(b) < 32:
        return {"error": f"short len {len(b)}"}
    magic, ver, cap, nxt, null_to, wait_c, work_c, sat_w, unc_w = struct.unpack_from("<9I", b, 0)
    return {
        "magic": hex(magic), "version": ver, "capacity": cap, "next": nxt,
        "nullTimeoutCount": null_to, "waitQueueStrandedCount": wait_c,
        "workQueueStrandedCount": work_c, "satisfiedWaitWakeCount": sat_w,
        "unconsumedWorkWakeCount": unc_w,
    }


def main():
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out = CCS5_DIR / "acceptance" / ts
    out.mkdir(parents=True)

    boot_uuid = sp.check_output(["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"], text=True).strip()
    boot_sec = int(re.search(r"sec = (\d+)", sp.check_output(["/usr/sbin/sysctl", "-n", "kern.boottime"], text=True))[1])
    boot_iso = dt.datetime.fromtimestamp(boot_sec).strftime("%Y-%m-%d %H:%M:%S")
    ks = sp.check_output(["/usr/bin/kmutil", "showloaded", "--list-only", "--bundle-identifier", "com.StezzaPilot.NootedGreen"], text=True).strip()

    raw_io = sp.check_output(["/usr/sbin/ioreg", "-lw0"], text=True, errors="replace", timeout=30)
    xe_nums = {k: int(v) for k, v in re.findall(r'"xe-([^"]+)" = (\d+)', raw_io)}
    asus_strs = {k: v for k, v in re.findall(r'"(asus-[^"]+)" = "([^"]+)"', raw_io)}

    # Capture binary diagnostic properties from root registry via ioreg -a -d 1
    root_xml = sp.check_output(["/usr/sbin/ioreg", "-a", "-d", "1"], timeout=30)
    blobs = parse_ioreg_blobs(root_xml)
    decoded = {}
    for name, data in blobs.items():
        (out / f"{name}.bin").write_bytes(data)
        if name == "asus-gpu-reset-diag-v1":
            rows = list(decode_gpr1(data))
            magic, ver, cap, nxt, rsize = struct.unpack_from("<5I", data, 0)
            decoded[name] = {"next": nxt, "records": rows}
        elif name == "asus-ui-timeout-diag-v1":
            decoded[name] = decode_ui_timeout(data)
        elif name == "asus-timeout-stranded-diag-v1":
            decoded[name] = decode_stranded(data)
        else:
            decoded[name] = {"bytes": len(data)}

    # Check DiagnosticReports since boot
    diag_dir = Path("/Library/Logs/DiagnosticReports")
    diag_since_boot = []
    if diag_dir.is_dir():
        for p in sorted(diag_dir.iterdir()):
            if p.is_file() and p.stat().st_mtime >= boot_sec - 5:
                diag_since_boot.append({"name": p.name, "mtime": dt.datetime.fromtimestamp(p.stat().st_mtime).isoformat(), "size": p.stat().st_size})

    # Query kernel & WindowServer logs since boot
    pred = (
        'eventMessage CONTAINS[c] "GPURestart" OR '
        'eventMessage CONTAINS[c] "GPUREC" OR '
        'eventMessage CONTAINS[c] "no channel associated" OR '
        'eventMessage CONTAINS[c] "waitForStamp" OR '
        'eventMessage CONTAINS[c] "stamp" AND senderImagePath CONTAINS "IOAccelerator" OR '
        'eventMessage CONTAINS[c] "synchronize timed out" OR '
        'eventMessage CONTAINS[c] "hardware error" OR '
        'eventMessage CONTAINS[c] "timeout" AND (senderImagePath CONTAINS "Intel" OR senderImagePath CONTAINS "IOAccelerator" OR process == "WindowServer")'
    )
    log_out = sp.check_output([
        "/usr/bin/log", "show", "--style", "compact", "--start", boot_iso, "--predicate", pred
    ], text=True, errors="replace", timeout=60)
    (out / "gpu-kernel.log").write_text(log_out)
    log_lines = [l for l in log_out.splitlines() if l.strip() and not l.startswith("Filtering") and not l.startswith("Timestamp")]

    # Summarize key metrics
    keys_of_interest = [
        "rec-resets", "rec-sibrestores", "rec-sibreplays", "rec-ownfix", "rec-last", "rec-exfix", "rec-rcu",
        "gpu-reset-diag-count", "rec-pend-resubmits", "rec-unknown-skips", "rec-ccs-hws-result", "rec-last-actions",
        "ccs-sib-tail-fixes", "ccs-sib-tail-stage", "ccs-sib-tail-value",
        "rcs-sib-tail-fixes", "rcs-sib-tail-stage", "rcs-sib-tail-value",
        "ccs-resume-notifies", "rcs-sib-resume-notifies", "ccs-duplicate-null",
        "ccs2-order", "ccs2-rcs-pending", "ccs2-rcs-complete", "ccs2-rcs-us",
        "ccs-timeout-seen-mask", "ccs-timeout-repeated-mask", "ccs-timeout-empty-mask", "ccs-timeout-invalid-mask",
        "stranded-null-timeouts", "stranded-wait-count", "stranded-work-count", "stranded-wakes",
        "wake-timeout-count", "wake-bcs-timeout-count", "wake-nonbcs-timeout-count",
        "csb-invalid-bank-guards", "csb-sem-fix-n", "csb-sem-fix-bcs",
        "rcs-switch-wait-timeouts", "rcs-idle-wait-timeouts", "ccs-switch-wait-timeouts", "bcs-switch-wait-timeouts",
        "fw-underflow", "fw-leakdrops", "fw-grace-ms", "fw-grace-hits", "fw-grace-misses",
        "gt-adaptive", "gt-cur-floor-mhz", "gt-busy-pct",
        "perf-rb-submits-rcs", "perf-rb-submits-ccs", "perf-rb-submits-bcs",
        "perf-rb-submits-vcs0", "perf-rb-submits-vcs2", "perf-rb-submits-vecs0",
        "perf-rb-submits-total", "perf-cs5-submits-total",
        "async-ccs-on", "async-ccs-defers", "ccs-idlw", "rcs-el1-seen",
        "ccs-synthetic-retire-blocked", "bcs-synthetic-retire-blocked",
    ]
    selected = {f"xe-{k}": xe_nums[k] for k in keys_of_interest if k in xe_nums}

    summary = {
        "capture_dir": str(out),
        "captured_at": dt.datetime.now().isoformat(),
        "boot_session_uuid": boot_uuid,
        "boot_time": boot_iso,
        "kmutil": ks,
        "asus_strings": asus_strs,
        "telemetry": selected,
        "decoded_blobs": decoded,
        "diagnostic_reports_since_boot": diag_since_boot,
        "gpu_log_line_count": len(log_lines),
        "gpu_log_sample_head": log_lines[:30],
        "gpu_log_sample_tail": log_lines[-20:] if len(log_lines) > 30 else [],
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
