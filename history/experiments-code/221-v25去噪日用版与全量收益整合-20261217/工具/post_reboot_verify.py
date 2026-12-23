#!/usr/bin/env python3
"""Comprehensive post-reboot verification for K3502ZA Clean Daily-Driver v25."""
from pathlib import Path
import datetime as dt
import hashlib, json, re, subprocess as sp, sys

V25_DIR = Path(__file__).resolve().parents[1]
EXPECTED = {
    "kext_uuid": "4DA38511-F43B-3AA6-80CD-AAC38385F06C",
    "wake_source_build": "v25-v9bf3-bcs5-ctx2",
    "ui_timeout_build": "ui-timeout-v9bf3",
    "shutdown_csc": "armed-v2-csc-hold",
    "metal_sha": "ce40edeb7149fd0f8ed68caf7195087727100f5a280b7b53699b8d2071d4692c",
    "xedrv_sha": "b581c3d5c05b0dfe4d336092360993d1ed6ab44eb7418b151f3a3919bda7b9f1",
    "hdr_sha": "3697ec4761196fa1e4b7942763bf1878b4c34036e52352bea353490c11b92c83",
    "bundle_digest": "c5ee8f25b274fe178a3e8ace07f6b0a5a0e4f656650a93cf3485df62351841ab",
    "old_boot_uuid": "4DCB4A71-BC21-40B2-9BAD-EB5671014E29",
}

HEALTH_ZERO_KEYS = [
    "csb-invalid-bank-guards",
    "gpu-reset-diag-count",
    "rec-resets",
    "wake-timeout-count",
    "wake-bcs-timeout-count",
    "wake-nonbcs-timeout-count",
    "wake-last-timeout-seq",
    "stranded-null-timeouts",
    "fw-underflow",
    "fw-leakdrops",
]

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(p):
    t = {str(f.relative_to(p)): sha(f) for f in sorted(p.rglob("*")) if f.is_file()}
    return hashlib.sha256(json.dumps(t, sort_keys=True).encode()).hexdigest()

def reporttime(name):
    m = re.search(r"_(\d{4}-\d\d-\d\d-\d{6})_", name)
    if not m:
        return 0
    return dt.datetime.strptime(m[1], "%Y-%m-%d-%H%M%S").timestamp()

def main():
    lines = []
    def emit(s=""):
        print(s)
        lines.append(s)

    boot_uuid = sp.check_output(["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"], text=True).strip()
    boot_args = sp.check_output(["/usr/sbin/sysctl", "-n", "kern.bootargs"], text=True).strip()
    boot_sec = int(re.search(r"sec = (\d+)", sp.check_output(["/usr/sbin/sysctl", "-n", "kern.boottime"], text=True))[1])
    emit(f"Boot Session UUID : {boot_uuid} (changed from pre-reboot: {boot_uuid != EXPECTED['old_boot_uuid']})")
    emit(f"Boot Time         : {dt.datetime.fromtimestamp(boot_sec).isoformat()}")
    emit(f"boot-args         : {len(boot_args)} bytes, {len(boot_args.split())} tokens")

    ks = sp.check_output(["/usr/bin/kmutil", "showloaded", "--list-only", "--bundle-identifier", "com.StezzaPilot.NootedGreen"], text=True).strip()
    emit("kmutil showloaded:\n" + ks)
    uuid_match = EXPECTED["kext_uuid"] in ks

    raw_io = sp.check_output(["/usr/sbin/ioreg", "-lw0"], text=True, errors="replace", timeout=30)

    # Parse xe-* numeric counters and string tags
    xe_nums = {}
    for k, v in re.findall(r'"xe-([^"]+)" = (\d+)', raw_io):
        xe_nums[k] = int(v)

    def get_str(key):
        m = re.findall(r'"' + re.escape(key) + r'" = "([^"]+)"', raw_io)
        return m

    wake_build = get_str("asus-bcs-wake-source-build")
    ui_build = get_str("asus-ui-timeout-build")
    shutdown_hits = re.findall(r'"([^"]+)" = "armed-v2-csc-hold"', raw_io)

    q_noise_keys = sorted(
        k for k in xe_nums
        if any(k.startswith(p) for p in ("q1-", "q2-", "q3-", "q4-", "q5-", "q6-", "q7-", "q8-", "q9-", "w1-", "w2-", "slot1-", "slot2-", "slot3-", "gt1-"))
    )

    diag_dir = Path("/Library/Logs/DiagnosticReports")
    gpu_restarts = [
        p.name for p in diag_dir.iterdir()
        if p.name.endswith(".gpuRestart") and reporttime(p.name) >= boot_sec
    ] if diag_dir.is_dir() else []

    checks = [
        ("boot_uuid_changed", boot_uuid != EXPECTED["old_boot_uuid"], True),
        ("kext_uuid_loaded", uuid_match, True),
        ("asus-bcs-wake-source-build", wake_build, [EXPECTED["wake_source_build"]]),
        ("asus-ui-timeout-build", ui_build, [EXPECTED["ui_timeout_build"]]),
        ("v24_shutdown_csc_armed", len(shutdown_hits) >= 1, True),
        ("xe-bcs5-count_present", "bcs5-count" in xe_nums, True),
        ("xe-ctx2-target_present", "ctx2-target" in xe_nums, True),
        ("denoised_no_Q_W_SLOT_GT1_props", q_noise_keys, []),
        ("current_boot_gpuRestart_reports", gpu_restarts, []),
        ("metal_sha", sha(Path("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib")), EXPECTED["metal_sha"]),
        ("xedrv_sha", sha(Path("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib")), EXPECTED["xedrv_sha"]),
        ("hdr_sha", sha(Path("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib")), EXPECTED["hdr_sha"]),
        ("bundle_digest", digest(Path("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle")), EXPECTED["bundle_digest"]),
    ]
    for hk in HEALTH_ZERO_KEYS:
        checks.append((f"xe-{hk}_zero", xe_nums.get(hk), 0))

    ok = True
    emit("\n=== Core Verification Checks ===")
    for name, got, want in checks:
        passed = (got == want)
        if not passed:
            ok = False
        emit(f"  [{'PASS' if passed else 'FAIL'}] {name}: got={got!r} expected={want!r}")

    sp.run(["/usr/bin/codesign", "--verify", "--strict", "--deep", "/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle"], check=True)
    sp.run(["/usr/bin/codesign", "--verify", "--strict", "/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib"], check=True)
    emit("  [PASS] codesign --verify --strict --deep (bundle & libv9mtlinitfix)")

    emit("\n=== Key Runtime Telemetry ===")
    summary_keys = [
        "rec-resets", "wake-timeout-count", "stranded-wakes", "csb-sem-fix-bcs",
        "bcs5-count", "bcs5-stable", "bcs5-expired", "bcs5-confirmed",
        "ctx1-init-calls", "ctx1-init-elapsed-ns", "ctx1-init-flush-ns", "ctx1-init-repairs", "ctx1-init-invalid",
        "ctx1-slot-calls", "ctx1-slot-repairs", "ctx1-slot-invalid",
        "ctx2-target", "ctx2-guard", "ctx2-changed", "ctx2-header", "ctx2-unmapped", "ctx2-different",
        "gt-min-mhz", "fw-grace-hits", "fw-grace-misses",
        "perf-rb-submits-rcs", "perf-rb-submits-ccs", "perf-rb-submits-bcs",
    ]
    telemetry = {}
    for k in summary_keys:
        if k in xe_nums:
            telemetry[f"xe-{k}"] = xe_nums[k]
            emit(f"  xe-{k} = {xe_nums[k]}")
    if "ctx1-init-calls" in xe_nums and xe_nums["ctx1-init-calls"] > 0:
        avg_us = xe_nums.get("ctx1-init-elapsed-ns", 0) / xe_nums["ctx1-init-calls"] / 1000.0
        flush_us = xe_nums.get("ctx1-init-flush-ns", 0) / xe_nums["ctx1-init-calls"] / 1000.0
        emit(f"  ctx1-init avg = {avg_us:.1f} us (flush avg = {flush_us:.1f} us)")

    # Run smoke_live WITHOUT any DYLD_INSERT_LIBRARIES to test natural live loading
    smoke_bin = V25_DIR / "证据/smoke-bins/smoke_live"
    if smoke_bin.is_file():
        p = sp.run([str(smoke_bin)], capture_output=True, text=True, timeout=60)
        emit("\n=== Live System Metal+Xe Smoke (zero overrides) ===")
        emit(f"  rc={p.returncode} stdout={p.stdout.strip()} stderr={p.stderr.strip()}")
        if p.returncode != 0:
            ok = False

    # Unified log sightings for v27m-v25 / v4.42
    log_p = sp.run(
        ["/usr/bin/log", "show", "--last", "10m", "--style", "compact",
         "--predicate", 'eventMessage CONTAINS "v27m-v25" OR eventMessage CONTAINS "v4.42"'],
        capture_output=True, text=True, timeout=30
    )
    hits = [ln for ln in log_p.stdout.splitlines() if "v27m-v25" in ln or "v4.42" in ln]
    emit(f"\n=== Unified Log Version Sightings (last 10m): {len(hits)} ===")
    for ln in hits[:10]:
        emit("  " + ln)

    report = {
        "boot_session_uuid": boot_uuid,
        "boot_time": dt.datetime.fromtimestamp(boot_sec).isoformat(),
        "kext_uuid_loaded": uuid_match,
        "wake_source_build": wake_build,
        "ui_timeout_build": ui_build,
        "shutdown_csc_keys": shutdown_hits,
        "q_noise_keys": q_noise_keys,
        "gpu_restarts_since_boot": gpu_restarts,
        "telemetry": telemetry,
        "all_passed": ok,
    }
    (V25_DIR / "证据/post-reboot-ioreg.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    (V25_DIR / "证据/post-reboot-verify.log").write_text("\n".join(lines) + "\n")
    emit("\nOVERALL: " + ("ALL POST-REBOOT CHECKS PASSED" if ok else "SOME CHECKS FAILED"))
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
