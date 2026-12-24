#!/usr/bin/env python3
"""UUID-locked internal NVMe ESP_EFI installer/rollback for NootedGreenK3502ZAV32PreemptWaFix2.kext (1.32.4).

Usage:
  python3 deploy/deploy_262_efi.py --dry-run
  sudo python3 deploy/deploy_262_efi.py --inspect
  sudo python3 deploy/deploy_262_efi.py --apply
  sudo python3 deploy/deploy_262_efi.py --rollback
"""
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
KEXT_NAME = "NootedGreenK3502ZAV32PreemptWaFix2.kext"
PREV_KEXT = "NootedGreenK3502ZAV32PreemptWaFix.kext"
SRC_KEXT = ROOT / "kernel/candidate-build" / KEXT_NAME
INTERNAL_DISK_UUID = "0CAEC23A-5C56-4531-8743-945C0AEE88F2"
INTERNAL_VOL_UUID = "3187D322-C7F1-3A91-8B7C-EBEBBC861DD7"
FORBIDDEN_USB_UUID = "44850DE5-5A93-43B2-AAC9-C455AF6047E4"
BKP_CONFIG_NAME = "config.before-v32preemptwafix2-20261224.plist"
SAFETY_MARGIN_BYTES = 2 * 1024 * 1024


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dir_size_bytes(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for fn in files:
            p = Path(root) / fn
            if not p.is_symlink():
                total += p.stat().st_size
    return total


def find_internal_efi_dev() -> str:
    if FORBIDDEN_USB_UUID in (INTERNAL_DISK_UUID, INTERNAL_VOL_UUID):
        raise RuntimeError("REFUSING forbidden USB EFI UUID configuration!")
    raw = subprocess.check_output(["/usr/sbin/diskutil", "list", "-plist"])
    listing = plistlib.loads(raw)
    matches = []
    discovered = []
    efi_contents = {"EFI", "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"}
    for disk in listing.get("AllDisksAndPartitions", []):
        for part in disk.get("Partitions", []):
            dev = part.get("DeviceIdentifier")
            if not dev or part.get("Content") not in efi_contents:
                continue
            try:
                out = subprocess.check_output(
                    ["/usr/sbin/diskutil", "info", "-plist", dev],
                    stderr=subprocess.DEVNULL,
                )
                info = plistlib.loads(out)
            except Exception as exc:
                discovered.append(f"{dev}: info-error ({exc})")
                continue
            duuid = info.get("DiskUUID", "")
            vuuid = info.get("VolumeUUID", "")
            vname = info.get("VolumeName", "")
            internal = info.get("Internal") is True
            ejectable = info.get("Ejectable") is True
            if FORBIDDEN_USB_UUID in (duuid, vuuid):
                discovered.append(f"{dev}: REFUSED-USB ({duuid}/{vuuid})")
                continue
            discovered.append(
                f"{dev}: name={vname!r} internal={internal} ejectable={ejectable} "
                f"DiskUUID={duuid} VolumeUUID={vuuid}"
            )
            if duuid == INTERNAL_DISK_UUID and vuuid == INTERNAL_VOL_UUID:
                if not internal or ejectable:
                    raise RuntimeError(
                        f"Matched UUIDs on non-fixed device {dev}: "
                        f"internal={internal} ejectable={ejectable}"
                    )
                matches.append(f"/dev/{dev}")
    if len(matches) != 1:
        detail = "; ".join(discovered) if discovered else "none"
        raise RuntimeError(
            f"Expected exactly 1 internal EFI matching DiskUUID={INTERNAL_DISK_UUID} "
            f"VolumeUUID={INTERNAL_VOL_UUID}, found {len(matches)}. Discovered EFI slices: {detail}"
        )
    return matches[0]


def atomic_write_plist(cfg_obj: dict, target: Path, tmp_name: str) -> None:
    tmp_cfg = target.parent / tmp_name
    data = plistlib.dumps(cfg_obj)
    try:
        with open(tmp_cfg, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        subprocess.run(["/usr/bin/plutil", "-lint", str(tmp_cfg)], check=True)
        os.replace(tmp_cfg, target)
        os.sync()
    except Exception:
        if tmp_cfg.exists():
            tmp_cfg.unlink(missing_ok=True)
        raise


def summarize_ng_entries(cfg: dict) -> list:
    return [
        (i, e.get("BundlePath", ""), bool(e.get("Enabled")))
        for i, e in enumerate(cfg.get("Kernel", {}).get("Add", []))
        if "NootedGreen" in e.get("BundlePath", "")
    ]


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--inspect", action="store_true")
    g.add_argument("--apply", action="store_true")
    g.add_argument("--rollback", action="store_true")
    args = ap.parse_args()

    res = json.loads((ROOT / "kernel/candidate-build/result.json").read_text())
    assert res["kpi_gate_passed"], "KPI gate did not pass!"
    assert SRC_KEXT.is_dir(), f"missing {SRC_KEXT}"
    bin_sha = sha256_file(SRC_KEXT / "Contents/MacOS/NootedGreen")
    assert bin_sha == res["sha256"], "kext binary sha mismatch"
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(SRC_KEXT)], check=True)

    if args.dry_run:
        try:
            dev_str = find_internal_efi_dev()
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(
                f"diskutil unavailable (sandbox or DiskArbitration error): {exc}"
            ) from exc
        print(f"DRY_RUN_EFI_OK kext={KEXT_NAME} uuid={res['module_uuid']} sha256={bin_sha[:16]}")
        print(f"  resolved_dev={dev_str} DiskUUID={INTERNAL_DISK_UUID} VolumeUUID={INTERNAL_VOL_UUID}")
        print(f"  prev_kext={PREV_KEXT} backup={BKP_CONFIG_NAME}")
        return

    if os.geteuid() != 0:
        raise RuntimeError("Run with sudo for --inspect / --apply / --rollback")

    dev = find_internal_efi_dev()
    mnt = Path(tempfile.mkdtemp(prefix="efi-v32preemptwafix2-"))
    mounted = False
    try:
        mount_cmd = ["/usr/sbin/diskutil", "mount"]
        if args.inspect:
            mount_cmd.append("readOnly")
        mount_cmd.extend(["-mountPoint", str(mnt), dev])
        subprocess.run(mount_cmd, check=True)
        mounted = True

        oc = mnt / "EFI/OC"
        cfg_path = oc / "config.plist"
        bkp_path = oc / BKP_CONFIG_NAME
        kexts_dir = oc / "Kexts"
        assert cfg_path.is_file(), f"Missing {cfg_path}"
        cfg = plistlib.loads(cfg_path.read_bytes())

        if args.inspect:
            free_mib = shutil.disk_usage(mnt).free / (1024 * 1024)
            print(f"INSPECT_OK dev={dev} free={free_mib:.2f} MiB backup_exists={bkp_path.exists()}")
            print(f"  prev_kext_present={(kexts_dir / PREV_KEXT / 'Contents/MacOS/NootedGreen').is_file()}")
            print(f"  new_kext_present={(kexts_dir / KEXT_NAME / 'Contents/MacOS/NootedGreen').is_file()}")
            print(f"  NootedGreen entries: {summarize_ng_entries(cfg)}")
            return

        if args.apply:
            prev_bin = kexts_dir / PREV_KEXT / "Contents/MacOS/NootedGreen"
            assert prev_bin.is_file(), f"Expected {PREV_KEXT} present on {dev} for safe rollback!"
            adds = cfg.get("Kernel", {}).get("Add", [])
            other_enabled = [
                e.get("BundlePath", "")
                for e in adds
                if e.get("Enabled")
                and "NootedGreen" in e.get("BundlePath", "")
                and e.get("BundlePath", "") not in (PREV_KEXT, KEXT_NAME)
            ]
            if other_enabled:
                raise RuntimeError(
                    f"Unexpected enabled NootedGreen kext(s) on {dev}: {other_enabled}; aborting."
                )
            prev_enabled_count = sum(
                1 for e in adds if e.get("BundlePath") == PREV_KEXT and e.get("Enabled")
            )
            new_enabled_count = sum(
                1 for e in adds if e.get("BundlePath") == KEXT_NAME and e.get("Enabled")
            )
            if prev_enabled_count != 1 and new_enabled_count != 1:
                raise RuntimeError(
                    f"Expected exactly 1 enabled {PREV_KEXT} (or {KEXT_NAME}) on {dev}, "
                    f"found prev={prev_enabled_count} new={new_enabled_count}; entries={summarize_ng_entries(cfg)}"
                )

            dst_kext = kexts_dir / KEXT_NAME
            needed = dir_size_bytes(SRC_KEXT) + SAFETY_MARGIN_BYTES
            free_bytes = shutil.disk_usage(mnt).free
            if dst_kext.exists():
                free_bytes += dir_size_bytes(dst_kext)
            if free_bytes < needed:
                raise RuntimeError(
                    f"Insufficient free space on {dev}: free={free_bytes} < needed={needed}"
                )

            if not bkp_path.exists():
                raw_cfg = cfg_path.read_bytes()
                with open(bkp_path, "wb") as f:
                    f.write(raw_cfg)
                    f.flush()
                    os.fsync(f.fileno())
                subprocess.run(["/usr/bin/plutil", "-lint", str(bkp_path)], check=True)
                if bkp_path.read_bytes() != raw_cfg:
                    raise RuntimeError("Backup verification mismatch!")

            tmp_kext = kexts_dir / f".{KEXT_NAME}.tmp"
            if tmp_kext.exists():
                shutil.rmtree(tmp_kext)
            shutil.copytree(SRC_KEXT, tmp_kext, symlinks=True)
            assert sha256_file(tmp_kext / "Contents/MacOS/NootedGreen") == bin_sha
            if dst_kext.exists():
                shutil.rmtree(dst_kext)
            os.replace(tmp_kext, dst_kext)
            assert sha256_file(dst_kext / "Contents/MacOS/NootedGreen") == bin_sha

            new_entry = {
                "Arch": "Any",
                "BundlePath": KEXT_NAME,
                "Comment": "NootedGreen 1.32.4 VBL-underflow + preemption-policy + WA-diag fix (2026-12-24)",
                "Enabled": True,
                "ExecutablePath": "Contents/MacOS/NootedGreen",
                "MaxKernel": "",
                "MinKernel": "",
                "PlistPath": "Contents/Info.plist",
            }
            new_adds = []
            disabled_prev = 0
            replaced_existing_new = False
            for e in adds:
                bp = e.get("BundlePath", "")
                if bp == KEXT_NAME:
                    new_adds.append(new_entry)
                    replaced_existing_new = True
                elif bp == PREV_KEXT:
                    ec = dict(e)
                    if ec.get("Enabled"):
                        disabled_prev += 1
                    ec["Enabled"] = False
                    new_adds.append(ec)
                else:
                    new_adds.append(e)
            if not replaced_existing_new:
                insert_idx = len(new_adds)
                for i, e in enumerate(new_adds):
                    if e.get("BundlePath") == PREV_KEXT:
                        insert_idx = i + 1
                        break
                new_adds.insert(insert_idx, new_entry)

            cfg["Kernel"]["Add"] = new_adds
            atomic_write_plist(cfg, cfg_path, ".config.v32preemptwafix2.tmp.plist")

            verify = plistlib.loads(cfg_path.read_bytes())
            v_adds = verify.get("Kernel", {}).get("Add", [])
            v_new = [e for e in v_adds if e.get("BundlePath") == KEXT_NAME and e.get("Enabled")]
            v_prev = [e for e in v_adds if e.get("BundlePath") == PREV_KEXT and e.get("Enabled")]
            v_other = [
                e.get("BundlePath", "")
                for e in v_adds
                if e.get("Enabled") and "NootedGreen" in e.get("BundlePath", "") and e.get("BundlePath") != KEXT_NAME
            ]
            assert len(v_new) == 1 and len(v_prev) == 0 and not v_other, (
                f"Post-write config verification failed: {summarize_ng_entries(verify)}"
            )
            assert sha256_file(dst_kext / "Contents/MacOS/NootedGreen") == bin_sha
            print(
                f"EFI_APPLY_OK dev={dev} kext={KEXT_NAME} uuid={res['module_uuid']} "
                f"sha256={bin_sha[:16]} disabled_prev={disabled_prev} backup={BKP_CONFIG_NAME}"
            )
            print("Reboot required to load new kext. Do NOT delete PREV_KEXT until post-reboot verification passes.")

        if args.rollback:
            assert bkp_path.is_file(), f"Missing backup {bkp_path}"
            prev_bin = kexts_dir / PREV_KEXT / "Contents/MacOS/NootedGreen"
            assert prev_bin.is_file(), f"Missing {PREV_KEXT} on {dev}!"
            bkp_bytes = bkp_path.read_bytes()
            bkp_cfg = plistlib.loads(bkp_bytes)
            atomic_write_plist(bkp_cfg, cfg_path, ".config.v32preemptwafix2.rb.tmp.plist")
            verify = plistlib.loads(cfg_path.read_bytes())
            v_prev = [
                e for e in verify.get("Kernel", {}).get("Add", [])
                if e.get("BundlePath") == PREV_KEXT and e.get("Enabled")
            ]
            assert len(v_prev) == 1, f"Rollback verification failed: {summarize_ng_entries(verify)}"
            print(f"EFI_ROLLBACK_OK dev={dev} restored={BKP_CONFIG_NAME} enabled={PREV_KEXT}")
            print("Reboot required to restore previous kext.")
    finally:
        if mounted:
            subprocess.run(["/usr/sbin/diskutil", "unmount", dev], check=False)
        shutil.rmtree(mnt, ignore_errors=True)


if __name__ == "__main__":
    main()
