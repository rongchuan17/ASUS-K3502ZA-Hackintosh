#!/usr/bin/env python3
"""K3502ZA CCS2 post-boot verification based on 229, v26 userland."""
from pathlib import Path
import datetime as dt
import hashlib, json, re, subprocess as sp, sys

V26_DIR = Path(__file__).resolve().parents[1]
WS_DIR = V26_DIR.parent

EXPECTED = {
    "ccs2_kext_uuid": "98402AA7-A855-3459-AABC-0095BC4060A5",
    "v26_wake_source_build": "v26-v9bf3-bcs5-ctx2-lean",
    "ui_timeout_build": "ui-timeout-v9bf3-ccs2",
    "v26_metal_sha": "27c78f22b2395f115a70b484d1cc1245524752756b4dc9b4b7b9cd2079b7b913",
    "v26_xedrv_sha": "f46821b0be842a215d63b5699fd49f1775b8b048ab6a700143bda08eb287b950",
    "v26_hdr_sha": "7a406bb27d0feb26a6dfdb742007fcf54ba451879270ad01fd412bfd18af4278",
    "v26_bundle_digest": "12b7fa8e890be535cf63a73f41487b90d644e6db772986510a69831233e27120",
    "v25_metal_sha": "ce40edeb7149fd0f8ed68caf7195087727100f5a280b7b53699b8d2071d4692c",
    "v25_xedrv_sha": "b581c3d5c05b0dfe4d336092360993d1ed6ab44eb7418b151f3a3919bda7b9f1",
    "v25_hdr_sha": "3697ec4761196fa1e4b7942763bf1878b4c34036e52352bea353490c11b92c83",
    "v25_bundle_digest": "c5ee8f25b274fe178a3e8ace07f6b0a5a0e4f656650a93cf3485df62351841ab",
    "pre_reboot_boot_uuid": "64593860-7FF8-4DA9-B7DA-5D73A2D771A3",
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
    "ccs2-order", "ccs2-rcs-pending", "ccs2-rcs-complete", "ccs2-rcs-us",
    "fw-leakdrops", "ccs-timeout-seen-mask", "ccs-timeout-repeated-mask", "stranded-work-count", "rcs-idle-wait-timeouts",
]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def digest(p):
    t = {str(f.relative_to(p)): sha(f) for f in sorted(p.rglob("*")) if f.is_file()}
    return hashlib.sha256(json.dumps(t, sort_keys=True).encode()).hexdigest()


def reporttime(name):
    m = re.search(r"_(\d{4}-\d\d-\d\d-\d{6})_", name)
    return dt.datetime.strptime(m[1], "%Y-%m-%d-%H%M%S").timestamp() if m else 0


def main():
    expect_stage1 = "--expect-stage1" in sys.argv
    expect_stage2 = "--expect-stage2" in sys.argv
    if not expect_stage1 and not expect_stage2:
        expect_stage2 = True

    lines = []
    def emit(s=""):
        print(s)
        lines.append(s)

    boot_uuid = sp.check_output(["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"], text=True).strip()
    boot_args = sp.check_output(["/usr/sbin/sysctl", "-n", "kern.bootargs"], text=True).strip()
    boot_sec = int(re.search(r"sec = (\d+)", sp.check_output(["/usr/sbin/sysctl", "-n", "kern.boottime"], text=True))[1])
    emit(f"Boot Session UUID : {boot_uuid} (changed from pre-v26: {boot_uuid != EXPECTED['pre_reboot_boot_uuid']})")
    emit(f"Boot Time         : {dt.datetime.fromtimestamp(boot_sec).isoformat()}")
    emit(f"boot-args         : {len(boot_args)} bytes, {len(boot_args.split())} tokens")

    ks = sp.check_output(["/usr/bin/kmutil", "showloaded", "--list-only", "--bundle-identifier", "com.StezzaPilot.NootedGreen"], text=True).strip()
    emit("kmutil showloaded:\n" + ks)
    ccs2_kext_loaded = EXPECTED["ccs2_kext_uuid"] in ks

    raw_io = sp.check_output(["/usr/sbin/ioreg", "-lw0"], text=True, errors="replace", timeout=30)
    xe_nums = {k: int(v) for k, v in re.findall(r'"xe-([^"]+)" = (\d+)', raw_io)}

    def get_str(key):
        return re.findall(r'"' + re.escape(key) + r'" = "([^"]+)"', raw_io)

    wake_build = get_str("asus-bcs-wake-source-build")
    ui_build = get_str("asus-ui-timeout-build")
    shutdown_hits = re.findall(r'"([^"]+)" = "armed-v2-csc-hold"', raw_io)

    diag_dir = Path("/Library/Logs/DiagnosticReports")
    gpu_restarts = [
        p.name for p in diag_dir.iterdir()
        if p.name.endswith(".gpuRestart") and reporttime(p.name) >= boot_sec
    ] if diag_dir.is_dir() else []

    live_metal = sha(Path("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib"))
    live_xedrv = sha(Path("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib"))
    live_hdr = sha(Path("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib"))
    live_bundle = digest(Path("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle"))

    stage1_installed = (
        live_metal == EXPECTED["v26_metal_sha"]
        and live_xedrv == EXPECTED["v26_xedrv_sha"]
        and live_hdr == EXPECTED["v26_hdr_sha"]
        and live_bundle == EXPECTED["v26_bundle_digest"]
    )
    emit(f"Userland Stage 1  : {'v26 INSTALLED' if stage1_installed else 'v25 (or other)'}")
    emit(f"Kernel Stage 2    : {'CCS2 LOADED' if ccs2_kext_loaded else 'v25 (or other)'}")

    import plistlib
    nv=plistlib.loads((V26_DIR/'deploy/config.ccs2.plist').read_bytes())['NVRAM']['Add']
    args=nv['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args']
    emit("Sample time "+dt.datetime.now().isoformat())
    checks = [
        ("boot-args same as deployed",boot_args.split()==args.split(),True),
        ("timeout installed", '"asus-ui-timeout-installed" = Yes' in raw_io, True),
        ("native completion",get_str("asus-ccs-completion-policy"),["native-stamp-only"]),
        ("synthetic retire off", '"asus-ccs-orphan-retire-enabled" = No' in raw_io, True),
        ("asus-ui-timeout-build", ui_build, [EXPECTED["ui_timeout_build"]]),
        ("v24_shutdown_csc_armed", len(shutdown_hits) >= 1, True),
        ("current_boot_gpuRestart_reports", gpu_restarts, []),
    ]
    if expect_stage2:
        checks.extend([
            ("booted_after_deployment",boot_sec>int(dt.datetime(2026,12,17,23,1,13).timestamp()),True),
            ("boot_uuid_changed", boot_uuid != EXPECTED["pre_reboot_boot_uuid"], True),
            ("ccs2_kext_uuid_loaded", ccs2_kext_loaded, True),
            ("asus-bcs-wake-source-build", wake_build, [EXPECTED["v26_wake_source_build"]]),
            ("xe-gt-adaptive_1", xe_nums.get("gt-adaptive"), 1),
            ("xe-gt-cur-floor-mhz_valid_v26", xe_nums.get("gt-cur-floor-mhz") in (450, 1050, 1500), True),
            ("xe-fw-grace-ms_10", xe_nums.get("fw-grace-ms"), 10),
        ])
    if expect_stage1:
        checks.extend([
            ("v26_metal_sha", live_metal, EXPECTED["v26_metal_sha"]),
            ("v26_xedrv_sha", live_xedrv, EXPECTED["v26_xedrv_sha"]),
            ("v26_hdr_sha", live_hdr, EXPECTED["v26_hdr_sha"]),
            ("v26_bundle_digest", live_bundle, EXPECTED["v26_bundle_digest"]),
        ])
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
    sp.run(["/usr/bin/codesign", "--verify", "--strict", "/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib"], check=True)
    emit("  [PASS] codesign --verify --strict --deep (bundle + metal + hdr10)")

    emit("\n=== v26 Key Runtime Telemetry ===")
    summary_keys = [
        "rec-resets", "wake-timeout-count", "stranded-wakes", "csb-sem-fix-bcs",
        "bcs5-count", "bcs5-stable", "bcs5-expired", "bcs5-confirmed",
        "ctx1-init-calls", "ctx1-init-elapsed-ns", "ctx1-init-flush-ns", "ctx1-init-repairs", "ctx1-init-invalid",
        "ctx1-slot-calls", "ctx1-slot-elapsed-ns", "ctx1-slot-flush-ns", "ctx1-slot-repairs", "ctx1-slot-invalid",
        "ctx2-target", "ctx2-guard", "ctx2-changed", "ctx2-header", "ctx2-unmapped", "ctx2-different",
        "gt-min-mhz", "gt-cur-floor-mhz", "gt-last-busy-pct",
        "fw-grace-ms", "fw-grace-hits", "fw-grace-misses",
        "perf-rb-submits-rcs", "perf-rb-submits-ccs", "perf-rb-submits-bcs",
    ]
    telemetry = {}
    for k in summary_keys:
        if k in xe_nums:
            telemetry[f"xe-{k}"] = xe_nums[k]
            emit(f"  xe-{k} = {xe_nums[k]}")
    for phase in ("init", "slot"):
        c = xe_nums.get(f"ctx1-{phase}-calls", 0)
        if c > 0:
            avg_us = xe_nums.get(f"ctx1-{phase}-elapsed-ns", 0) / c / 1000.0
            flush_us = xe_nums.get(f"ctx1-{phase}-flush-ns", 0) / c / 1000.0
            emit(f"  ctx1-{phase} avg = {avg_us:.1f} us (flush avg = {flush_us:.1f} us)")

    out=V26_DIR/'postboot'/dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    out.mkdir(parents=True)
    out_json=out/'post-boot-ccs2.json'
    out_log=out/'post-boot-ccs2.log'
    out_json.write_text(json.dumps({
        "boot_session_uuid": boot_uuid,
        "ccs2_kext_loaded": ccs2_kext_loaded,
        "stage1_installed": stage1_installed,
        "wake_source_build": wake_build,
        "telemetry": telemetry,
        "gpu_restarts_since_boot": gpu_restarts,
        "all_passed": ok,
    }, indent=2, sort_keys=True) + "\n")
    out_log.write_text("\n".join(lines) + "\n")
    emit("\nOVERALL: " + ("ALL CCS2 CHECKS PASSED" if ok else "SOME CHECKS FAILED"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
