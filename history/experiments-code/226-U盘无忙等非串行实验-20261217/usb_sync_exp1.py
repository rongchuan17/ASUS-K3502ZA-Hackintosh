#!/usr/bin/env python3
"""Stage, install, verify, or revert v25 Experiment 1 (-ngreennoelsqidle) on external USB /Volumes/OC.

Strictly scoped to external USB partition UUID 44850DE5-5A93-43B2-AAC9-C455AF6047E4 (/Volumes/OC/EFI).
Never touches internal disk0 or any other file/folder on /Volumes/OC.
"""
from __future__ import annotations

import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

WS = Path(__file__).resolve().parent.parent
D226 = Path(__file__).resolve().parent
BASELINE_EFI = WS / "01-当前已验证基线" / "EFI"
STAGING_EFI = D226 / "staging" / "EFI"
BACKUP_DIR = D226 / "回退" / "usb-efi-before-20261217"
EXP1_PLIST = D226 / "exp1-noelsqidle.plist"
V25_PLIST = D226 / "v25-baseline.plist"

EXPECTED_USB_UUID = "44850DE5-5A93-43B2-AAC9-C455AF6047E4"
EXPECTED_V25_PLIST_SHA = "2e1b7c0d0153757695bcf6b3c2440f93c4fc5e57554b20c8bf7c8bdcf019e3a9"
EXPECTED_EXP1_PLIST_SHA = "0c932c53af7b64c191e40e320be18a78aec76d88d7073aab6db18bebd8a3e5d8"
EXPECTED_KEXT_BIN_SHA = "92ff426b0fedadab5620e15d5f7ccc90c1cd248de9cb48ba300796b101d96f09"
USB_MOUNT = Path("/Volumes/OC")
USB_EFI = USB_MOUNT / "EFI"

EXTRA_KEXTS_TO_KEEP = [
    "NootedGreenK3502ZAV9amShutdownFixV2.kext",  # v24 rollback kext
]
EXTRA_PLISTS_TO_KEEP = [
    "config.rollback-v24-before-v25-20261217.plist",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def iter_clean_files(root: Path):
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if p.name == ".DS_Store" or p.name.startswith("._"):
            continue
        yield p


def copy_tree_clean(src: Path, dst: Path) -> int:
    count = 0
    for f in iter_clean_files(src):
        rel = f.relative_to(src)
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, target)
        count += 1
    return count


def manifest_for_tree(root: Path) -> dict[str, dict]:
    out = {}
    for f in iter_clean_files(root):
        rel = f.relative_to(root).as_posix()
        out[rel] = {
            "size": f.stat().st_size,
            "sha256": sha256_file(f),
        }
    return out


def write_sha256sums(manifest: dict[str, dict], out_path: Path):
    lines = [f"{meta['sha256']}  {rel}\n" for rel, meta in sorted(manifest.items())]
    out_path.write_text("".join(lines), encoding="utf-8")


def verify_efi_config_assets(efi_root: Path, expected_plist_sha: str, mode_label: str):
    oc = efi_root / "OC"
    cfg_path = oc / "config.plist"
    actual_sha = sha256_file(cfg_path)
    assert actual_sha == expected_plist_sha, (
        f"[{mode_label}] config.plist SHA mismatch: {actual_sha} != {expected_plist_sha}"
    )

    cfg = plistlib.loads(cfg_path.read_bytes())

    # Verify BOOTx64.efi & OpenCore.efi
    assert (efi_root / "BOOT" / "BOOTx64.efi").is_file(), "Missing BOOT/BOOTx64.efi"
    assert (oc / "OpenCore.efi").is_file(), "Missing OC/OpenCore.efi"

    # Verify every enabled ACPI table
    for entry in cfg["ACPI"]["Add"]:
        if entry.get("Enabled"):
            p = oc / "ACPI" / entry["Path"]
            assert p.is_file(), f"Missing enabled ACPI: {p}"

    # Verify every enabled UEFI Driver
    for entry in cfg["UEFI"]["Drivers"]:
        if entry.get("Enabled"):
            p = oc / "Drivers" / entry["Path"]
            assert p.is_file(), f"Missing enabled Driver: {p}"

    # Verify every enabled Kext (bundle, plist, executable)
    enabled_kexts = 0
    for entry in cfg["Kernel"]["Add"]:
        if entry.get("Enabled"):
            enabled_kexts += 1
            bp = oc / "Kexts" / entry["BundlePath"]
            assert bp.is_dir(), f"Missing enabled Kext bundle: {bp}"
            if entry.get("PlistPath"):
                pp = bp / entry["PlistPath"]
                assert pp.is_file(), f"Missing enabled Kext Info.plist: {pp}"
            if entry.get("ExecutablePath"):
                ep = bp / entry["ExecutablePath"]
                assert ep.is_file(), f"Missing enabled Kext binary: {ep}"

    # Verify every enabled Tool
    for entry in cfg["Misc"]["Tools"]:
        if entry.get("Enabled"):
            p = oc / "Tools" / entry["Path"]
            assert p.is_file(), f"Missing enabled Tool: {p}"

    # Verify NootedGreen v25 Clean binary hash
    ng_bin = oc / "Kexts" / "NootedGreenK3502ZAV25Clean.kext" / "Contents" / "MacOS" / "NootedGreen"
    ng_sha = sha256_file(ng_bin)
    assert ng_sha == EXPECTED_KEXT_BIN_SHA, f"NootedGreen binary SHA mismatch: {ng_sha}"

    # Verify v25 baseline plist backup is alongside
    v25_bak = oc / "config.v25-baseline.plist"
    assert sha256_file(v25_bak) == EXPECTED_V25_PLIST_SHA, "config.v25-baseline.plist SHA mismatch"

    guid = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
    boot_args = cfg["NVRAM"]["Add"][guid]["boot-args"]
    print(f"[{mode_label}] Asset check OK: {enabled_kexts} enabled kexts, NootedGreen SHA={ng_sha[:12]}...")
    print(f"[{mode_label}] config.plist SHA={actual_sha[:12]}...")
    print(f"[{mode_label}] boot-args={boot_args}")


def cmd_stage():
    assert sha256_file(V25_PLIST) == EXPECTED_V25_PLIST_SHA
    assert sha256_file(EXP1_PLIST) == EXPECTED_EXP1_PLIST_SHA

    if STAGING_EFI.exists():
        shutil.rmtree(STAGING_EFI)
    STAGING_EFI.mkdir(parents=True, exist_ok=True)

    # Copy core directories
    for sub in ["BOOT", "OC/ACPI", "OC/Drivers", "OC/Resources", "OC/Tools"]:
        copy_tree_clean(BASELINE_EFI / sub, STAGING_EFI / sub)

    # Copy core OC root files
    for name in [".contentFlavour", "OpenCore.efi"]:
        shutil.copyfile(BASELINE_EFI / "OC" / name, STAGING_EFI / "OC" / name)

    # Determine top-level enabled kext bundles
    cfg = plistlib.loads(EXP1_PLIST.read_bytes())
    top_kexts = sorted({
        entry["BundlePath"].split("/")[0]
        for entry in cfg["Kernel"]["Add"]
        if entry.get("Enabled")
    } | set(EXTRA_KEXTS_TO_KEEP))

    for kname in top_kexts:
        src_k = BASELINE_EFI / "OC" / "Kexts" / kname
        assert src_k.exists(), f"Missing baseline kext: {src_k}"
        copy_tree_clean(src_k, STAGING_EFI / "OC" / "Kexts" / kname)

    # Copy plists
    shutil.copyfile(EXP1_PLIST, STAGING_EFI / "OC" / "config.plist")
    shutil.copyfile(V25_PLIST, STAGING_EFI / "OC" / "config.v25-baseline.plist")
    for pname in EXTRA_PLISTS_TO_KEEP:
        src_p = BASELINE_EFI / "OC" / pname
        if src_p.is_file():
            shutil.copyfile(src_p, STAGING_EFI / "OC" / pname)

    verify_efi_config_assets(STAGING_EFI, EXPECTED_EXP1_PLIST_SHA, "staging")

    manifest = manifest_for_tree(STAGING_EFI)
    total_bytes = sum(v["size"] for v in manifest.values())
    write_sha256sums(manifest, D226 / "staging" / "SHA256SUMS.txt")
    (D226 / "staging" / "manifest.json").write_text(
        json.dumps({"file_count": len(manifest), "total_bytes": total_bytes, "files": manifest}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[staging] Complete: {len(manifest)} files, {total_bytes / 1048576:.2f} MiB")


def assert_usb_oc() -> dict:
    assert USB_MOUNT.is_dir(), f"{USB_MOUNT} is not mounted!"
    r = subprocess.run(["/usr/sbin/diskutil", "info", "-plist", str(USB_MOUNT)], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"diskutil info failed: {r.stderr.decode(errors='replace')}")
    info = plistlib.loads(r.stdout)

    dev = info.get("DeviceIdentifier", "")
    vol_name = info.get("VolumeName", "")
    mount = info.get("MountPoint", "")
    disk_uuid = info.get("DiskUUID", "")
    internal = info.get("Internal", True)
    removable = info.get("RemovableMedia", False) or info.get("Removable", False)
    bus = info.get("BusProtocol", "")

    assert not dev.startswith("disk0"), f"REFUSING TO TOUCH INTERNAL DISK: {dev}"
    assert internal is False, f"REFUSING TO TOUCH INTERNAL DEVICE: {info}"
    assert vol_name == "OC", f"Unexpected volume name: {vol_name}"
    assert mount == "/Volumes/OC", f"Unexpected mount point: {mount}"
    assert disk_uuid == EXPECTED_USB_UUID, f"UUID mismatch: {disk_uuid} != {EXPECTED_USB_UUID}"
    assert removable is True or bus == "USB", f"Not removable USB media: removable={removable} bus={bus}"

    print(f"[guard] Verified external USB target: /dev/{dev} ({vol_name}), UUID={disk_uuid}, Bus={bus}")
    return info


def cmd_install():
    assert STAGING_EFI.is_dir(), "Run `stage` first!"
    staging_manifest = manifest_for_tree(STAGING_EFI)
    verify_efi_config_assets(STAGING_EFI, EXPECTED_EXP1_PLIST_SHA, "staging-precheck")

    assert_usb_oc()

    # Step 1: Backup existing /Volumes/OC/EFI before any deletion (never overwrite an existing backup)
    backup_efi = BACKUP_DIR / "EFI"
    if not backup_efi.exists():
        assert USB_EFI.is_dir(), f"Expected existing {USB_EFI}"
        print(f"[backup] Copying existing {USB_EFI} -> {backup_efi} ...")
        before_manifest = manifest_for_tree(USB_EFI)
        copy_tree_clean(USB_EFI, backup_efi)
        backed_manifest = manifest_for_tree(backup_efi)
        assert before_manifest == backed_manifest, "Backup manifest mismatch! Aborting before any write to USB."
        write_sha256sums(backed_manifest, BACKUP_DIR / "SHA256SUMS.txt")
        (BACKUP_DIR / "manifest.json").write_text(
            json.dumps({
                "file_count": len(backed_manifest),
                "total_bytes": sum(v["size"] for v in backed_manifest.values()),
                "files": backed_manifest,
            }, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"[backup] Verified backup: {len(backed_manifest)} files, "
              f"{sum(v['size'] for v in backed_manifest.values()) / 1048576:.2f} MiB")
    else:
        print(f"[backup] Existing backup preserved at {backup_efi}")

    # Step 2: Replace ONLY /Volumes/OC/EFI with staging/EFI
    print(f"[install] Replacing {USB_EFI} with staged v25 Experiment 1 EFI ...")
    if USB_EFI.exists():
        shutil.rmtree(USB_EFI)
    USB_EFI.mkdir(parents=True, exist_ok=True)
    copied = copy_tree_clean(STAGING_EFI, USB_EFI)
    os.sync()
    print(f"[install] Copied {copied} files and flushed with sync(). Verifying read-back...")

    # Step 3: Full byte-for-byte SHA-256 read-back verification of every single file
    usb_manifest = manifest_for_tree(USB_EFI)
    if usb_manifest != staging_manifest:
        missing = sorted(set(staging_manifest) - set(usb_manifest))
        extra = sorted(set(usb_manifest) - set(staging_manifest))
        changed = sorted(k for k in set(staging_manifest) & set(usb_manifest) if staging_manifest[k] != usb_manifest[k])
        raise RuntimeError(f"USB read-back mismatch! missing={missing[:5]} extra={extra[:5]} changed={changed[:5]}")

    verify_efi_config_assets(USB_EFI, EXPECTED_EXP1_PLIST_SHA, "usb-readback")

    # Step 4: Verify codesign on USB NootedGreen v25 Clean kext
    ng_kext = USB_EFI / "OC" / "Kexts" / "NootedGreenK3502ZAV25Clean.kext"
    cs = subprocess.run(["/usr/bin/codesign", "--verify", "--strict", "--deep", "--verbose=2", str(ng_kext)],
                        capture_output=True, text=True)
    print(f"[codesign] rc={cs.returncode} {cs.stdout.strip()} {cs.stderr.strip()}")
    assert cs.returncode == 0, f"codesign verification failed on USB kext: {cs.stderr}"

    # Check free space after sync
    st = os.statvfs(USB_MOUNT)
    free_mib = (st.f_bavail * st.f_frsize) / 1048576
    total_mib = (st.f_blocks * st.f_frsize) / 1048576
    print(f"[install] SUCCESS! {len(usb_manifest)}/{len(staging_manifest)} files verified 100% SHA-256 identical. "
          f"USB free space: {free_mib:.2f} / {total_mib:.2f} MiB")

    report = {
        "mode": "exp1-noelsqidle",
        "usb_uuid": EXPECTED_USB_UUID,
        "file_count": len(usb_manifest),
        "total_bytes": sum(v["size"] for v in usb_manifest.values()),
        "config_plist_sha256": sha256_file(USB_EFI / "OC" / "config.plist"),
        "v25_baseline_plist_sha256": sha256_file(USB_EFI / "OC" / "config.v25-baseline.plist"),
        "nootedgreen_v25_sha256": sha256_file(ng_kext / "Contents" / "MacOS" / "NootedGreen"),
        "codesign_rc": cs.returncode,
        "usb_free_mib": round(free_mib, 2),
    }
    (D226 / "usb-deploy-verify.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def cmd_restore_v25():
    assert_usb_oc()
    src = USB_EFI / "OC" / "config.v25-baseline.plist"
    dst = USB_EFI / "OC" / "config.plist"
    assert sha256_file(src) == EXPECTED_V25_PLIST_SHA, "USB config.v25-baseline.plist corrupted!"
    shutil.copyfile(src, dst)
    os.sync()
    verify_efi_config_assets(USB_EFI, EXPECTED_V25_PLIST_SHA, "usb-v25-baseline")
    print("[restore-v25] SUCCESS! /Volumes/OC/EFI/OC/config.plist restored to pure v25 baseline.")


def cmd_verify():
    assert_usb_oc()
    cfg_sha = sha256_file(USB_EFI / "OC" / "config.plist")
    if cfg_sha == EXPECTED_EXP1_PLIST_SHA:
        mode = "exp1-noelsqidle"
    elif cfg_sha == EXPECTED_V25_PLIST_SHA:
        mode = "v25-baseline"
    else:
        raise RuntimeError(f"Unknown config.plist SHA on USB: {cfg_sha}")
    verify_efi_config_assets(USB_EFI, cfg_sha, f"verify:{mode}")
    ng_kext = USB_EFI / "OC" / "Kexts" / "NootedGreenK3502ZAV25Clean.kext"
    cs = subprocess.run(["/usr/bin/codesign", "--verify", "--strict", "--deep", "--verbose=2", str(ng_kext)],
                        capture_output=True, text=True)
    assert cs.returncode == 0, f"codesign failed: {cs.stderr}"
    print(f"[verify] PASS ({mode}), codesign OK.")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "help"
    if action == "stage":
        cmd_stage()
    elif action == "install":
        cmd_install()
    elif action == "restore-v25":
        cmd_restore_v25()
    elif action == "verify":
        cmd_verify()
    else:
        print("Usage: usb_sync_exp1.py {stage|install|verify|restore-v25}")
        sys.exit(2)
