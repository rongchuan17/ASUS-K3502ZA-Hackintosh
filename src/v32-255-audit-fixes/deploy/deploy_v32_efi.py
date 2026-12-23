#!/usr/bin/env python3
"""UUID-locked internal NVMe EFI installer/rollback for NootedGreenK3502ZAV32AuditFix.kext."""
import argparse
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEXT_NAME = "NootedGreenK3502ZAV32AuditFix.kext"
PREV_KEXT = "NootedGreenK3502ZAV31KpiFix.kext"
PANIC_KEXT = "NootedGreenK3502ZAV31AuditFix.kext"  # R2-P0-3: clean up known-panic kext
SRC_KEXT = ROOT / "kernel/candidate-build" / KEXT_NAME
INTERNAL_DISK_UUID = "9C84351A-3C37-40DE-897C-8AA97861A58B"
INTERNAL_VOL_UUID = "2B12A68D-CDC7-3F44-905E-9C9791693824"
FORBIDDEN_USB_UUID = "44850DE5-5A93-43B2-AAC9-C455AF6047E4"
BKP_CONFIG_NAME = "config.before-v32auditfix-20261222.plist"


def find_internal_efi_dev() -> str:
    out = subprocess.check_output(["/usr/sbin/diskutil", "info", "-plist", "disk0s9"])
    info = plistlib.loads(out)
    duuid = info.get("DiskUUID", "")
    vuuid = info.get("VolumeUUID", "")
    if FORBIDDEN_USB_UUID in (duuid, vuuid):
        raise RuntimeError("REFUSING external USB EFI!")
    if duuid != INTERNAL_DISK_UUID or vuuid != INTERNAL_VOL_UUID:
        raise RuntimeError(f"EFI UUID mismatch: DiskUUID={duuid} VolumeUUID={vuuid}")
    return "/dev/disk0s9"


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--apply", action="store_true")
    g.add_argument("--rollback", action="store_true")
    args = ap.parse_args()

    res = json.loads((ROOT / "kernel/candidate-build/result.json").read_text())
    assert res["kpi_gate_passed"], "KPI gate did not pass!"
    assert SRC_KEXT.is_dir(), f"missing {SRC_KEXT}"
    bin_sha = hashlib.sha256((SRC_KEXT / "Contents/MacOS/NootedGreen").read_bytes()).hexdigest()
    assert bin_sha == res["sha256"], "kext binary sha mismatch"
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(SRC_KEXT)], check=True)

    if args.dry_run:
        print(f"DRY_RUN_EFI_OK kext={KEXT_NAME} uuid={res['module_uuid']} sha256={bin_sha[:16]}")
        print(f"  locked DiskUUID={INTERNAL_DISK_UUID} VolumeUUID={INTERNAL_VOL_UUID}")
        return

    if os.geteuid() != 0:
        raise RuntimeError("Run with sudo for --apply / --rollback")

    dev = find_internal_efi_dev()
    mnt = Path(tempfile.mkdtemp(prefix="efi-v32-"))
    mounted = False
    try:
        subprocess.run(["/usr/sbin/diskutil", "mount", "-mountPoint", str(mnt), dev], check=True)
        mounted = True
        oc = mnt / "EFI/OC"
        cfg_path = oc / "config.plist"
        bkp_path = oc / BKP_CONFIG_NAME
        dst_kext = oc / "Kexts" / KEXT_NAME
        panic_kext = oc / "Kexts" / PANIC_KEXT

        if args.rollback:
            assert bkp_path.is_file(), f"missing rollback config: {bkp_path}"
            shutil.copy2(bkp_path, cfg_path)
            subprocess.run(["/usr/bin/plutil", "-lint", str(cfg_path)], check=True)
            print("EFI_ROLLBACK_OK restored", bkp_path.name)
            return

        cfg = plistlib.loads(cfg_path.read_bytes())
        adds = cfg["Kernel"]["Add"]
        ng_idx = None
        for i, entry in enumerate(adds):
            bp = entry.get("BundlePath", "")
            if entry.get("Enabled") and bp.startswith("NootedGreen") and bp.endswith(".kext"):
                ng_idx = i
                break
        if ng_idx is None:
            raise RuntimeError("Could not locate active NootedGreen entry in config.plist")
        print(f"Found active Kernel/Add[{ng_idx}]: {adds[ng_idx]['BundlePath']}")

        if not bkp_path.exists():
            shutil.copy2(cfg_path, bkp_path)

        if dst_kext.exists():
            shutil.rmtree(dst_kext)
        shutil.copytree(SRC_KEXT, dst_kext, symlinks=True)

        # Remove stale known-panic V31AuditFix.kext (R2-P0-3)
        if panic_kext.exists():
            shutil.rmtree(panic_kext)
            print(f"Removed known-panic kext: {PANIC_KEXT}")

        adds[ng_idx]["BundlePath"] = KEXT_NAME
        tmp_cfg = oc / ".config.v32.tmp.plist"
        tmp_cfg.write_bytes(plistlib.dumps(cfg))
        subprocess.run(["/usr/bin/plutil", "-lint", str(tmp_cfg)], check=True)
        os.replace(tmp_cfg, cfg_path)
        os.sync()

        # Verify read-back
        got_sha = hashlib.sha256((dst_kext / "Contents/MacOS/NootedGreen").read_bytes()).hexdigest()
        assert got_sha == bin_sha, "EFI read-back sha mismatch!"
        print(f"EFI_INSTALL_OK Kernel/Add[{ng_idx}] -> {KEXT_NAME} (sha={got_sha[:16]}, rollback={BKP_CONFIG_NAME})")
    finally:
        if mounted:
            subprocess.run(["/usr/sbin/diskutil", "unmount", str(mnt)], check=False)
        if mnt.exists():
            shutil.rmtree(mnt, ignore_errors=True)


if __name__ == "__main__":
    main()
