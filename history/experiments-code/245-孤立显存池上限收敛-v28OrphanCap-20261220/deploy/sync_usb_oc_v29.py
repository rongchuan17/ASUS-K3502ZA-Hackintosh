#!/usr/bin/env python3
"""Inspect, atomically sync, and verify external emergency USB /Volumes/OC to v29 (V28OrphanCap).

Safety guarantees:
  - Locks target partition by GPT Partition UUID 44850DE5-5A93-43B2-AAC9-C455AF6047E4,
    Volume UUID 1F4B8452-815C-33FC-9453-30D6840CA66E, Internal == False, MountPoint == /Volumes/OC.
  - Never touches internal NVMe EFI or 01-当前已验证基线.
  - Preserves existing v28 (NootedGreenK3502ZAV27Perf1.kext + config.v28-baseline.plist) and earlier backups.
  - Preserves USB boot-menu policy: Misc.Boot.ShowPicker = True, Timeout = 0, HideAuxiliary = False
    (exact 1-boolean diff vs internal v29 config.plist).
  - Validates staged config.plist with plutil -lint and ocvalidate 1.0.7 parity vs v25.oclog.
  - Copies NootedGreenK3502ZAV28OrphanCap.kext atomically, verifies codesign --verify --strict --deep,
    cleans any AppleDouble ._ files created on FAT32, and performs independent readback verification.
"""
import hashlib
import os
from pathlib import Path
import plistlib
import shutil
import subprocess as sp
import sys
import uuid

WS = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122")
BASE_EFI = WS / "01-当前已验证基线/EFI"
OCV = WS / "04-原始工程快照/02-ChatGPT服务器工程/work/asus-sleep-audit-20261030/capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate"
REF_OCLOG = WS / "221-v25去噪日用版与全量收益整合-20261217/证据/v25.oclog"
DEPLOY_DIR = Path(__file__).resolve().parent

PINNED_DISK_UUID = "44850DE5-5A93-43B2-AAC9-C455AF6047E4"
PINNED_VOL_UUID = "1F4B8452-815C-33FC-9453-30D6840CA66E"
FORBIDDEN_INTERNAL_UUID = "9C84351A-3C37-40DE-897C-8AA97861A58B"
USB_MOUNT = Path("/Volumes/OC")

PREV_KEXT = "NootedGreenK3502ZAV27Perf1.kext"
NEW_KEXT = "NootedGreenK3502ZAV28OrphanCap.kext"
BACKUP_V28_PLIST = "config.v28-baseline.plist"

EXPECTED_BASE_CFG_SHA = "04a41b0b15e30d2791dc507d6e8dfb792313714bb3a92f86e3bf6ce6eb871ea3"
EXPECTED_USB_V28_CFG_SHA = "831374943a5fd11017520c8d5fb4b0fd219a7b90621ac7cae97bbb907addc7be"
EXPECTED_BUNDLE = {
    "Contents/Info.plist": "58e1dcc90e34756f183f95e76a34d83574b0b5355fa560c2f23e87b43129e6f2",
    "Contents/MacOS/NootedGreen": "d0c8ffbdcd66b7d13208a2c05212043cb357c36745f185a563d44fa06453741b",
    "Contents/_CodeSignature/CodeResources": "6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b",
}
EXPECTED_V28_BIN_SHA = "26b4aa96ca6115c23f4cbaf3db2a45f5aea6663e82a102cb94682bf0d6f378fe"


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def verify_usb_partition():
    info = plistlib.loads(sp.check_output(["/usr/sbin/diskutil", "info", "-plist", str(USB_MOUNT)]))
    duid = (info.get("DiskUUID") or "").upper()
    vuid = (info.get("VolumeUUID") or "").upper()
    require(info.get("Internal") is False, f"Refusing internal disk: {info.get('DeviceIdentifier')}")
    require(duid == PINNED_DISK_UUID and duid != FORBIDDEN_INTERNAL_UUID, f"DiskUUID mismatch: {duid}")
    require(vuid == PINNED_VOL_UUID, f"VolumeUUID mismatch: {vuid}")
    require(info.get("MountPoint") == str(USB_MOUNT), f"MountPoint mismatch: {info.get('MountPoint')}")
    return info["DeviceIdentifier"]


def verify_kext_bundle(path: Path, expected_map=EXPECTED_BUNDLE):
    path = path.resolve()
    require(path.is_dir() and not path.is_symlink(), f"Missing kext dir: {path}")
    got = {}
    for f in path.rglob("*"):
        require(not f.is_symlink(), f"Unexpected symlink in bundle: {f}")
        if f.is_file():
            rel = f.relative_to(path).as_posix()
            require(not f.name.startswith("._"), f"AppleDouble file in bundle: {rel}")
            got[rel] = sha_file(f)
    require(got == expected_map, f"Bundle hash mismatch at {path}: {got}")
    sp.run(["/usr/bin/codesign", "--verify", "--strict", "--deep", str(path)], check=True)


def build_usb_v29_config() -> bytes:
    base_bytes = (BASE_EFI / "OC/config.plist").read_bytes()
    require(sha_bytes(base_bytes) == EXPECTED_BASE_CFG_SHA, "Baseline v29 config.plist SHA mismatch")
    needle = b"<key>ShowPicker</key>\n\t\t\t<false/>"
    repl = b"<key>ShowPicker</key>\n\t\t\t<true/>"
    require(base_bytes.count(needle) == 1, "Expected exactly 1 ShowPicker=false in v29 config.plist")
    usb_bytes = base_bytes.replace(needle, repl)

    d_base = plistlib.loads(base_bytes)
    d_usb = plistlib.loads(usb_bytes)
    require(d_usb["Misc"]["Boot"]["ShowPicker"] is True, "ShowPicker not True")
    require(d_usb["Misc"]["Boot"]["Timeout"] == 0, "Timeout not 0")
    require(d_usb["Misc"]["Boot"]["HideAuxiliary"] is False, "HideAuxiliary not False")
    require(d_usb["Kernel"]["Add"][30]["BundlePath"] == NEW_KEXT, "Kernel.Add[30] mismatch")
    require(d_usb["Kernel"]["Add"][30]["Enabled"] is True, "Kernel.Add[30] not enabled")
    d_base["Misc"]["Boot"]["ShowPicker"] = True
    require(d_base == d_usb, "USB v29 config differs from baseline v29 in more than ShowPicker!")

    staged = DEPLOY_DIR / "config.usb-v29-picker.plist"
    staged.write_bytes(usb_bytes)
    sp.run(["/usr/bin/plutil", "-lint", str(staged)], check=True)

    r = sp.run([str(OCV), str(staged)], capture_output=True, text=True)
    oclog = r.stdout + r.stderr
    (DEPLOY_DIR / "config.usb-v29-picker.oclog").write_text(oclog)

    def norm(text):
        return [l for l in text.splitlines() if not l.startswith("Completed validating ")]

    require(norm(oclog) == norm(REF_OCLOG.read_text()), f"ocvalidate mismatch:\n{oclog}")
    return usb_bytes


def compare_non_ng_efi(usb_efi: Path):
    diffs = []
    checked = 0
    for rel in ["BOOT/BOOTx64.efi", "OC/OpenCore.efi"]:
        checked += 1
        uf = usb_efi / rel
        if not uf.is_file() or sha_file(uf) != sha_file(BASE_EFI / rel):
            diffs.append(rel)
    for sub in ["OC/ACPI", "OC/Drivers", "OC/Tools", "OC/Resources"]:
        for bf in sorted((BASE_EFI / sub).rglob("*")):
            if bf.is_file():
                checked += 1
                rel = bf.relative_to(BASE_EFI)
                uf = usb_efi / rel
                if not uf.is_file() or sha_file(uf) != sha_file(bf):
                    diffs.append(rel.as_posix())
    d_base = plistlib.loads((BASE_EFI / "OC/config.plist").read_bytes())
    for k in d_base["Kernel"]["Add"]:
        if not k.get("Enabled") or "NootedGreen" in k.get("BundlePath", ""):
            continue
        kp = Path("OC/Kexts") / k["BundlePath"]
        for bf in sorted((BASE_EFI / kp).rglob("*")):
            if bf.is_file():
                checked += 1
                rel = bf.relative_to(BASE_EFI)
                uf = usb_efi / rel
                if not uf.is_file() or sha_file(uf) != sha_file(bf):
                    diffs.append(rel.as_posix())
    return checked, diffs


def put_atomic(path: Path, data: bytes):
    tmp = path.parent / (".tmp-" + uuid.uuid4().hex)
    with tmp.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    os.sync()
    require(path.read_bytes() == data, f"Readback mismatch: {path}")


def cmd_check():
    dev = verify_usb_partition()
    usb_efi = USB_MOUNT / "EFI"
    oc = usb_efi / "OC"
    print(f"Verified external USB: {dev} -> {USB_MOUNT} (DiskUUID={PINNED_DISK_UUID})")
    print(f"Free space: {shutil.disk_usage(USB_MOUNT).free} bytes")
    cfg_bytes = (oc / "config.plist").read_bytes()
    print(f"Current USB config.plist SHA-256: {sha_bytes(cfg_bytes)}")
    d = plistlib.loads(cfg_bytes)
    mb = d["Misc"]["Boot"]
    print(f"Current USB Misc.Boot: ShowPicker={mb['ShowPicker']} Timeout={mb['Timeout']} HideAuxiliary={mb['HideAuxiliary']} LauncherOption={mb['LauncherOption']}")
    for i, k in enumerate(d["Kernel"]["Add"]):
        bp = k.get("BundlePath", "")
        if "NootedGreen" in bp:
            print(f"  Kernel.Add[{i}]: {bp} Enabled={k['Enabled']}")
    print("Existing config*.plist:", sorted(p.name for p in oc.glob("config*.plist")))
    print("Existing NootedGreen*.kext:", sorted(p.name for p in (oc / "Kexts").glob("NootedGreen*.kext")))
    checked, diffs = compare_non_ng_efi(usb_efi)
    print(f"Non-NootedGreen EFI parity: {checked} files checked, diffs={diffs}")
    ad = [str(p.relative_to(oc)) for p in oc.rglob("._*")]
    print(f"AppleDouble files under OC: {ad}")


def cmd_sync():
    dev = verify_usb_partition()
    usb_efi = USB_MOUNT / "EFI"
    oc = usb_efi / "OC"
    require(shutil.disk_usage(USB_MOUNT).free > 10_000_000, "Insufficient free space on /Volumes/OC")

    # 1. Verify source kext and generate validated USB v29 config.plist
    src_kext = BASE_EFI / "OC/Kexts" / NEW_KEXT
    verify_kext_bundle(src_kext)
    new_cfg_bytes = build_usb_v29_config()
    new_cfg_sha = sha_bytes(new_cfg_bytes)

    # 2. Verify non-NootedGreen EFI files are already 100% identical to v29 baseline
    checked, diffs = compare_non_ng_efi(usb_efi)
    require(len(diffs) == 0, f"Unexpected non-NootedGreen EFI diffs: {diffs}")

    # 3. Verify existing v28 config and v28 kext on USB
    cur_cfg_bytes = (oc / "config.plist").read_bytes()
    cur_cfg_sha = sha_bytes(cur_cfg_bytes)
    require(
        cur_cfg_sha in (EXPECTED_USB_V28_CFG_SHA, new_cfg_sha),
        f"Unexpected current USB config.plist SHA: {cur_cfg_sha}",
    )
    require(
        sha_file(oc / "Kexts" / PREV_KEXT / "Contents/MacOS/NootedGreen") == EXPECTED_V28_BIN_SHA,
        "Previous v28 kext missing or corrupted on USB",
    )

    # 4. Stage and atomically install NootedGreenK3502ZAV28OrphanCap.kext
    dest_kext = oc / "Kexts" / NEW_KEXT
    if not dest_kext.exists():
        tmp_kext = oc / "Kexts" / ("tmp-v29-" + uuid.uuid4().hex + ".kext")
        tmp_kext.mkdir()
        try:
            for rel, expected_h in EXPECTED_BUNDLE.items():
                data = (src_kext / rel).read_bytes()
                require(sha_bytes(data) == expected_h, f"Source hash mismatch: {rel}")
                out_p = tmp_kext / rel
                out_p.parent.mkdir(parents=True, exist_ok=True)
                with out_p.open("xb") as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
            for ad in tmp_kext.rglob("._*"):
                ad.unlink()
            verify_kext_bundle(tmp_kext)
            tmp_kext.rename(dest_kext)
            os.sync()
        except BaseException:
            if tmp_kext.exists():
                shutil.rmtree(tmp_kext)
            raise
    verify_kext_bundle(dest_kext)

    # 5. Back up v28 USB config.plist if not already backed up
    bkp_path = oc / BACKUP_V28_PLIST
    if not bkp_path.exists():
        require(cur_cfg_sha == EXPECTED_USB_V28_CFG_SHA, "Refusing backup of non-v28 config")
        put_atomic(bkp_path, cur_cfg_bytes)
    else:
        require(sha_file(bkp_path) == EXPECTED_USB_V28_CFG_SHA, "Existing v28 backup SHA mismatch")

    # 6. Atomically swap USB config.plist to v29 (ShowPicker=True, Timeout=0)
    if cur_cfg_sha != new_cfg_sha:
        put_atomic(oc / "config.plist", new_cfg_bytes)

    # 7. Clean any stray AppleDouble files in the newly written paths
    for p in list(dest_kext.rglob("._*")) + [oc / "._config.plist", oc / f"._{BACKUP_V28_PLIST}"]:
        if p.exists():
            p.unlink()
    os.sync()

    # 8. Independent readback verification
    verify_kext_bundle(dest_kext)
    require(sha_file(oc / "Kexts" / PREV_KEXT / "Contents/MacOS/NootedGreen") == EXPECTED_V28_BIN_SHA, "v28 kext check failed")
    require(sha_file(bkp_path) == EXPECTED_USB_V28_CFG_SHA, "v28 backup readback failed")
    live_cfg = (oc / "config.plist").read_bytes()
    require(sha_bytes(live_cfg) == new_cfg_sha, "v29 config readback failed")
    d_live = plistlib.loads(live_cfg)
    d_base = plistlib.loads((BASE_EFI / "OC/config.plist").read_bytes())
    require(d_live["Misc"]["Boot"]["ShowPicker"] is True and d_live["Misc"]["Boot"]["Timeout"] == 0, "USB picker policy failed")
    d_base["Misc"]["Boot"]["ShowPicker"] = True
    require(d_live == d_base, "Readback diff vs baseline v29 exceeds ShowPicker")
    ad_rem = [str(p.relative_to(oc)) for p in oc.rglob("._*")]
    require(len(ad_rem) == 0, f"Stray AppleDouble files remain: {ad_rem}")

    print(f"USB SYNC PASS ({dev} -> {USB_MOUNT}, DiskUUID={PINNED_DISK_UUID})")
    print(f"  Installed kext : {NEW_KEXT} (bin SHA-256={EXPECTED_BUNDLE['Contents/MacOS/NootedGreen']}, codesign=PASS)")
    print(f"  Preserved kext : {PREV_KEXT} (bin SHA-256={EXPECTED_V28_BIN_SHA})")
    print(f"  USB config     : SHA-256={new_cfg_sha} (ShowPicker=True, Timeout=0, ocvalidate=PASS)")
    print(f"  v28 backup     : {BACKUP_V28_PLIST} (SHA-256={EXPECTED_USB_V28_CFG_SHA})")
    print(f"  Other EFI files: {checked}/{checked} byte-identical to v29 baseline")
    print(f"  AppleDouble    : 0 stray ._* files")


if __name__ == "__main__":
    require(len(sys.argv) == 2 and sys.argv[1] in ("check", "sync"), "Usage: sync_usb_oc_v29.py [check|sync]")
    if sys.argv[1] == "check":
        cmd_check()
    else:
        cmd_sync()
