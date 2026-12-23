#!/usr/bin/env python3
"""Safe external USB (/Volumes/OC) deployer & 1-command rollback for Stage 2 kernel v26.

Hard safety invariants:
  - Asserts /Volumes/OC GPT Partition UUID == 44850DE5-5A93-43B2-AAC9-C455AF6047E4
  - Asserts Internal == False and DeviceIdentifier does NOT start with disk0
  - Retains NootedGreenK3502ZAV25Clean.kext and config.v25-baseline.plist untouched
  - Verifies read-back SHA-256, codesign --verify --strict --deep, and ocvalidate 1.0.7 parity
  - NEVER touches internal disk0s10 and NEVER reboots

Usage:
  python3 stage2_usb_deploy.py deploy    # Deploy NootedGreenK3502ZAV26Clean.kext + v26 config.plist to USB
  python3 stage2_usb_deploy.py verify    # Read-only verification of USB EFI state
  python3 stage2_usb_deploy.py rollback  # Restore config.v25-baseline.plist -> config.plist on USB
"""
from pathlib import Path
import hashlib
import os
import plistlib
import re
import shutil
import subprocess as sp
import sys

DEP_DIR = Path(__file__).resolve().parent
V26_DIR = DEP_DIR.parent
WS_DIR = V26_DIR.parent
V25_DIR = WS_DIR / "221-v25去噪日用版与全量收益整合-20261217"

USB_MOUNT = Path("/Volumes/OC")
USB_UUID = "44850DE5-5A93-43B2-AAC9-C455AF6047E4"

KEXT_V26_SRC = V26_DIR / "stage2-kernel/candidate-build/NootedGreenK3502ZAV26Clean.kext"
CFG_V25_SRC = V25_DIR / "部署/v25.plist"
CFG_V26_SRC = DEP_DIR / "config.v26-usb.plist"
OCVALIDATE = WS_DIR / "04-原始工程快照/02-ChatGPT服务器工程/work/asus-sleep-audit-20261030/capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate"

KEXT_V25_NAME = "NootedGreenK3502ZAV25Clean.kext"
KEXT_V26_NAME = "NootedGreenK3502ZAV26Clean.kext"

CFG_V25_SHA = "2e1b7c0d0153757695bcf6b3c2440f93c4fc5e57554b20c8bf7c8bdcf019e3a9"
CFG_V26_SHA = "29a8ee31e75e41893200ae57008ed7f058c17c82da07edd5a09f9d44bfe4be02"

KEXT_V25_MANIFEST = {
    "Contents/Info.plist": "58e1dcc90e34756f183f95e76a34d83574b0b5355fa560c2f23e87b43129e6f2",
    "Contents/MacOS/NootedGreen": "92ff426b0fedadab5620e15d5f7ccc90c1cd248de9cb48ba300796b101d96f09",
    "Contents/_CodeSignature/CodeResources": "6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b",
}
KEXT_V26_MANIFEST = {
    "Contents/Info.plist": "58e1dcc90e34756f183f95e76a34d83574b0b5355fa560c2f23e87b43129e6f2",
    "Contents/MacOS/NootedGreen": "81bf75a32f2f69e886355bf868c3784207341b68f0ec084e25185d4c9732131f",
    "Contents/_CodeSignature/CodeResources": "6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b",
}


def need(cond, msg):
    if not cond:
        raise RuntimeError(msg)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def tree(path):
    need(path.is_dir() and not path.is_symlink(), f"Not a directory: {path}")
    out = {}
    for f in sorted(path.rglob("*")):
        need(not f.is_symlink(), f"Unexpected symlink: {f}")
        if f.is_file() and not f.name.startswith("._"):
            out[str(f.relative_to(path))] = sha(f.read_bytes())
    return out


def verify_codesign(path):
    sp.run(["/usr/bin/codesign", "--verify", "--strict", "--deep", str(path)], check=True)


def verify_usb_identity():
    need(USB_MOUNT.is_dir(), f"USB volume not mounted at {USB_MOUNT}")
    d = plistlib.loads(sp.check_output(["/usr/sbin/diskutil", "info", "-plist", str(USB_MOUNT)]))
    dev = d.get("DeviceIdentifier", "")
    uuid = d.get("DiskUUID", "").upper()
    internal = d.get("Internal", True)
    mp = d.get("MountPoint", "")
    need(uuid == USB_UUID, f"USB UUID mismatch: got {uuid}, expected {USB_UUID}")
    need(internal is False, f"Refusing to write to internal disk: {dev}")
    need(not dev.startswith("disk0"), f"Refusing to touch disk0: {dev}")
    need(mp == str(USB_MOUNT), f"Unexpected mount point: {mp}")
    print(f"USB identity verified: {dev} External UUID={uuid} MountPoint={mp}", flush=True)
    return USB_MOUNT / "EFI/OC"


def verify_ocvalidate_parity(cfg_path):
    def norm(s):
        return re.sub(r"validating .*? in \d+ ms\.", "validating CFG in X ms.", s).strip()
    ref = norm((V25_DIR / "证据/v25.oclog").read_text())
    p = sp.run([str(OCVALIDATE), str(cfg_path)], capture_output=True, text=True)
    got = norm(p.stdout + p.stderr)
    need(got == ref, f"ocvalidate mismatch:\nGOT:\n{got}\nREF:\n{ref}")


def atomic_write(dst, data):
    tmp = dst.parent / (dst.name + ".v26tmp")
    with tmp.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    need(tmp.read_bytes() == data, f"Readback mismatch on tmp {tmp}")
    os.replace(tmp, dst)
    os.sync()
    need(dst.read_bytes() == data, f"Readback mismatch on {dst}")


def verify_usb(expect_mode=None):
    oc = verify_usb_identity()
    v25_kext = oc / "Kexts" / KEXT_V25_NAME
    need(tree(v25_kext) == KEXT_V25_MANIFEST, "v25 rollback kext missing or drifted on USB")
    verify_codesign(v25_kext)
    bak_cfg = oc / "config.v25-baseline.plist"
    need(sha(bak_cfg.read_bytes()) == CFG_V25_SHA, "config.v25-baseline.plist missing or drifted on USB")

    cur_sha = sha((oc / "config.plist").read_bytes())
    verify_ocvalidate_parity(oc / "config.plist")
    if expect_mode == "v26":
        v26_kext = oc / "Kexts" / KEXT_V26_NAME
        need(tree(v26_kext) == KEXT_V26_MANIFEST, "v26 kext manifest mismatch on USB")
        verify_codesign(v26_kext)
        need(cur_sha == CFG_V26_SHA, f"USB config.plist expected v26 ({CFG_V26_SHA}), got {cur_sha}")
        print(f"USB VERIFIED: v26 active ({cur_sha}), v25 kext & baseline plist intact.", flush=True)
    elif expect_mode == "v25":
        need(cur_sha == CFG_V25_SHA, f"USB config.plist expected v25 ({CFG_V25_SHA}), got {cur_sha}")
        print(f"USB VERIFIED: v25 active ({cur_sha}).", flush=True)
    else:
        state = "v26" if cur_sha == CFG_V26_SHA else ("v25" if cur_sha == CFG_V25_SHA else "unknown")
        has_v26 = (oc / "Kexts" / KEXT_V26_NAME).is_dir()
        if has_v26:
            need(tree(oc / "Kexts" / KEXT_V26_NAME) == KEXT_V26_MANIFEST, "v26 kext drifted on USB")
            verify_codesign(oc / "Kexts" / KEXT_V26_NAME)
        print(f"USB VERIFIED: active={state} ({cur_sha}), v26_kext_present={has_v26}, v25_rollback_intact=True", flush=True)


def deploy():
    # Verify local Stage 2 artifacts first
    need(tree(KEXT_V26_SRC) == KEXT_V26_MANIFEST, "Local v26 kext manifest mismatch")
    verify_codesign(KEXT_V26_SRC)
    v26_cfg_bytes = CFG_V26_SRC.read_bytes()
    need(sha(v26_cfg_bytes) == CFG_V26_SHA, "Local config.v26-usb.plist SHA mismatch")
    v25_cfg_bytes = CFG_V25_SRC.read_bytes()
    need(sha(v25_cfg_bytes) == CFG_V25_SHA, "Local v25.plist SHA mismatch")

    oc = verify_usb_identity()
    free_mb = shutil.disk_usage(oc).free / (1024 * 1024)
    print(f"USB free space: {free_mb:.2f} MiB", flush=True)
    need(free_mb > 5.0, f"Insufficient free space on USB: {free_mb:.2f} MiB")

    # Preserve v25 rollback kext & baseline plist
    need(tree(oc / "Kexts" / KEXT_V25_NAME) == KEXT_V25_MANIFEST, "v25 rollback kext missing on USB")
    bak_cfg = oc / "config.v25-baseline.plist"
    if not bak_cfg.is_file():
        atomic_write(bak_cfg, v25_cfg_bytes)
    else:
        need(sha(bak_cfg.read_bytes()) == CFG_V25_SHA, "Existing config.v25-baseline.plist SHA mismatch")

    # Stage & replace v26 kext on USB (avoid AppleDouble ._ files via copyfile)
    dst_kext = oc / "Kexts" / KEXT_V26_NAME
    tmp_kext = oc / "Kexts" / "v26.staging"
    if tmp_kext.exists():
        shutil.rmtree(tmp_kext)
    shutil.copytree(KEXT_V26_SRC, tmp_kext, copy_function=shutil.copyfile)
    # Remove any AppleDouble dot-underscore files FAT16/macOS might create
    for dot in tmp_kext.rglob("._*"):
        dot.unlink(missing_ok=True)
    need(tree(tmp_kext) == KEXT_V26_MANIFEST, "Staged USB v26 kext manifest mismatch")
    verify_codesign(tmp_kext)
    if dst_kext.exists():
        shutil.rmtree(dst_kext)
    tmp_kext.rename(dst_kext)
    os.sync()

    # Atomically activate v26 config.plist on USB
    atomic_write(oc / "config.plist", v26_cfg_bytes)
    verify_usb("v26")


def rollback():
    oc = verify_usb_identity()
    bak_cfg = oc / "config.v25-baseline.plist"
    v25_bytes = bak_cfg.read_bytes()
    need(sha(v25_bytes) == CFG_V25_SHA, "config.v25-baseline.plist SHA mismatch")
    atomic_write(oc / "config.plist", v25_bytes)
    verify_usb("v25")


if __name__ == "__main__":
    cmd = sys.argv[1:]
    if cmd == ["deploy"]:
        deploy()
    elif cmd == ["verify"]:
        verify_usb()
    elif cmd == ["rollback"]:
        rollback()
    else:
        print("Usage: stage2_usb_deploy.py [deploy|verify|rollback]", file=sys.stderr)
        sys.exit(2)
