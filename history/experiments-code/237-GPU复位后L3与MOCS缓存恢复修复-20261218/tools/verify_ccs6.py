#!/usr/bin/env python3
"""K3502ZA CCS6 post-boot verification (run AFTER user approves install & reboots)."""
from pathlib import Path
import datetime as dt
import hashlib, json, plistlib, re, subprocess as sp, sys

CCS6_DIR = Path(__file__).resolve().parents[1]

EXPECTED = {
    "ccs6_kext_uuid": "02866AD2-4B7E-3800-9D42-BC4662331453",
    "v26_wake_source_build": "v26-v9bf3-bcs5-ctx2-lean",
    "ui_timeout_build": "ui-timeout-v9bf3-ccs6",
    "v26_metal_sha": "27c78f22b2395f115a70b484d1cc1245524752756b4dc9b4b7b9cd2079b7b913",
    "v26_xedrv_sha": "f46821b0be842a215d63b5699fd49f1775b8b048ab6a700143bda08eb287b950",
    "v26_hdr_sha": "7a406bb27d0feb26a6dfdb742007fcf54ba451879270ad01fd412bfd18af4278",
    "v26_bundle_digest": "12b7fa8e890be535cf63a73f41487b90d644e6db772986510a69831233e27120",
}

HEALTH_ZERO_KEYS = [
    "csb-invalid-bank-guards",
    "wake-timeout-count",
    "wake-bcs-timeout-count",
    "wake-nonbcs-timeout-count",
    "stranded-null-timeouts",
    "fw-underflow",
    "fw-leakdrops",
    "ccs-timeout-seen-mask",
    "ccs-timeout-repeated-mask",
    "stranded-work-count",
    "rcs-idle-wait-timeouts",
]

CCS6_KEYS = [
    "ccs-sib-tail-fixes",
    "ccs-sib-tail-stage",
    "ccs-sib-tail-value",
    "rcs-sib-tail-fixes",
    "rcs-sib-tail-stage",
    "rcs-sib-tail-value",
    "ccs-resume-notifies",
    "rcs-sib-resume-notifies",
    "ccs-duplicate-null",
    "ccs2-order",
    "ccs2-rcs-pending",
    "ccs2-rcs-complete",
    "ccs2-rcs-us",
    "rec-resets",
    "rec-sibrestores",
    "rec-sibreplays",
    "rec-pend-resubmits",
    "rec-ccs-hws-result",
    "rec-last-actions",
    "rec-l3mocs-snap-ok",
    "rec-l3mocs-restores",
    "rec-l3mocs-lncf-changed",
    "rec-l3mocs-lncf-verified",
    "rec-l3mocs-other-changed",
    "rec-l3mocs-other-verified",
    "rec-l3mocs-mismatch",
    "rec-l3mocs-b060-pre",
    "rec-l3mocs-b060-wiped",
    "rec-l3mocs-b060-post",
    "rec-l3mocs-b134-pre",
    "rec-l3mocs-b134-wiped",
    "rec-l3mocs-b134-post",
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
    lines = []

    def emit(s=""):
        print(s)
        lines.append(s)

    boot_uuid = sp.check_output(["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"], text=True).strip()
    boot_args = sp.check_output(["/usr/sbin/sysctl", "-n", "kern.bootargs"], text=True).strip()
    boot_sec = int(re.search(r"sec = (\d+)", sp.check_output(["/usr/sbin/sysctl", "-n", "kern.boottime"], text=True))[1])
    emit(f"Boot Session UUID : {boot_uuid}")
    emit(f"Boot Time         : {dt.datetime.fromtimestamp(boot_sec).isoformat()}")
    emit(f"boot-args         : {len(boot_args)} bytes, {len(boot_args.split())} tokens")

    ks = sp.check_output(["/usr/bin/kmutil", "showloaded", "--list-only", "--bundle-identifier", "com.StezzaPilot.NootedGreen"], text=True).strip()
    emit("kmutil showloaded:\n" + ks)
    ccs6_loaded = EXPECTED["ccs6_kext_uuid"] in ks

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

    nv = plistlib.loads((CCS6_DIR / "deploy/config.ccs6.plist").read_bytes())["NVRAM"]["Add"]
    expected_args = nv["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["boot-args"]

    checks = [
        ("boot-args unchanged", boot_args.split() == expected_args.split(), True),
        ("ccs6_kext_uuid_loaded", ccs6_loaded, True),
        ("timeout installed", '"asus-ui-timeout-installed" = Yes' in raw_io, True),
        ("native completion", get_str("asus-ccs-completion-policy"), ["native-stamp-only"]),
        ("synthetic retire off", '"asus-ccs-orphan-retire-enabled" = No' in raw_io, True),
        ("asus-ui-timeout-build", ui_build, [EXPECTED["ui_timeout_build"]]),
        ("asus-bcs-wake-source-build", wake_build, [EXPECTED["v26_wake_source_build"]]),
        ("v24_shutdown_csc_armed", len(shutdown_hits) >= 1, True),
        ("xe-gt-adaptive_1", xe_nums.get("gt-adaptive"), 1),
        ("xe-gt-cur-floor-mhz_valid_v26", xe_nums.get("gt-cur-floor-mhz") in (450, 1050, 1500), True),
        ("xe-fw-grace-ms_10", xe_nums.get("fw-grace-ms"), 10),
        ("v26_metal_sha", live_metal, EXPECTED["v26_metal_sha"]),
        ("v26_xedrv_sha", live_xedrv, EXPECTED["v26_xedrv_sha"]),
        ("v26_hdr_sha", live_hdr, EXPECTED["v26_hdr_sha"]),
        ("v26_bundle_digest", live_bundle, EXPECTED["v26_bundle_digest"]),
        ("ccs6_telemetry_keys_present", all(k in xe_nums for k in CCS6_KEYS), True),
        ("current_boot_gpuRestart_reports", gpu_restarts, []),
    ]
    for hk in HEALTH_ZERO_KEYS:
        checks.append((f"xe-{hk}_zero", xe_nums.get(hk), 0))

    ok = True
    emit("\n=== Core CCS6 Post-Boot Checks ===")
    for name, got, want in checks:
        passed = (got == want)
        if not passed:
            ok = False
        emit(f"  [{'PASS' if passed else 'FAIL'}] {name}: got={got!r} expected={want!r}")

    emit("\n=== CCS6 Runtime Telemetry ===")
    telemetry = {}
    for k in CCS6_KEYS:
        if k in xe_nums:
            telemetry[f"xe-{k}"] = xe_nums[k]
            if k.startswith("rec-l3mocs-b"):
                emit(f"  xe-{k} = 0x{xe_nums[k]:08x} ({xe_nums[k]})")
            else:
                emit(f"  xe-{k} = {xe_nums[k]}")

    out = CCS6_DIR / "postboot" / dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out.mkdir(parents=True)
    (out / "post-boot-ccs6.json").write_text(json.dumps({
        "boot_session_uuid": boot_uuid,
        "ccs6_kext_loaded": ccs6_loaded,
        "ui_timeout_build": ui_build,
        "telemetry": telemetry,
        "gpu_restarts_since_boot": gpu_restarts,
        "all_passed": ok,
    }, indent=2, sort_keys=True) + "\n")
    (out / "post-boot-ccs6.log").write_text("\n".join(lines) + "\n")
    emit("\nOVERALL: " + ("ALL CCS6 CHECKS PASSED" if ok else "SOME CHECKS FAILED"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
