#!/usr/bin/env python3
"""Atomic, rollback-safe internal EFI (disk0s10) deployer for Stage 2 kernel v26.

Hard safety invariants:
  - Asserts disk0s10 DiskUUID == 9C84351A-3C37-40DE-897C-8AA97861A58B, Content == EFI, Internal == True
  - Verifies live disk0s10 config.plist matches exact v25 SHA-256 before writing
  - Preserves NootedGreenK3502ZAV25Clean.kext and all historical rollback plists untouched
  - Saves config.before-v26-20261217.plist (exact v25 config) with fsync + read-back check
  - Atomically replaces config.plist with v26 config (ocvalidate 1.0.7 parity verified)
  - Unmounts and performs mandatory read-only remount read-back verification (SHA-256 + codesign + ocvalidate)
  - NEVER touches /Library/GPUBundles and NEVER auto-reboots

Usage:
  python3 deploy_v26_disk0s10.py simulate       # Offline forward + rollback simulation
  sudo python3 deploy_v26_disk0s10.py install   # Deploy v26 kext + config.plist to disk0s10
  sudo python3 deploy_v26_disk0s10.py rollback  # Restore config.before-v26-20261217.plist -> config.plist
"""
from pathlib import Path
import hashlib
import os
import plistlib
import re
import shutil
import subprocess as sp
import sys
import tempfile
import time

DEP_DIR = Path(__file__).resolve().parent
V26_DIR = DEP_DIR.parent
WS_DIR = V26_DIR.parent
V25_DIR = WS_DIR / "221-v25去噪日用版与全量收益整合-20261217"

DISK = "disk0s10"
EFI_UUID = "9C84351A-3C37-40DE-897C-8AA97861A58B"

KEXT_V26_SRC = V26_DIR / "stage2-kernel/candidate-build/NootedGreenK3502ZAV26Clean.kext"
CFG_V25_SRC = V25_DIR / "部署/v25.plist"
CFG_V26_SRC = DEP_DIR / "config.v26-usb.plist"
OCVALIDATE = WS_DIR / "04-原始工程快照/02-ChatGPT服务器工程/work/asus-sleep-audit-20261030/capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate"

KEXT_V25_NAME = "NootedGreenK3502ZAV25Clean.kext"
KEXT_V26_NAME = "NootedGreenK3502ZAV26Clean.kext"
BACKUP_PLIST_NAME = "config.before-v26-20261217.plist"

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


def verify_ocvalidate_parity(cfg_path):
    def norm(s):
        return re.sub(r"validating .*? in \d+ ms\.", "validating CFG in X ms.", s).strip()
    ref = norm((V25_DIR / "证据/v25.oclog").read_text())
    p = sp.run([str(OCVALIDATE), str(cfg_path)], capture_output=True, text=True)
    got = norm(p.stdout + p.stderr)
    need(got == ref, f"ocvalidate mismatch:\nGOT:\n{got}\nREF:\n{ref}")


def log(*args):
    print(*args, flush=True)


def write_new_file(path, data):
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    need(path.read_bytes() == data, f"Readback mismatch: {path}")


def replace_cfg(oc, expected_before, new_bytes):
    tmp = oc / "config.v26.stage"
    if tmp.exists():
        tmp.unlink()
    write_new_file(tmp, new_bytes)
    need((oc / "config.plist").read_bytes() == expected_before, "config.plist drifted before replace")
    os.replace(tmp, oc / "config.plist")
    os.sync()
    need((oc / "config.plist").read_bytes() == new_bytes, "config.plist readback mismatch after replace")


def verify_local_artifacts():
    old_cfg = CFG_V25_SRC.read_bytes()
    new_cfg = CFG_V26_SRC.read_bytes()
    need(sha(old_cfg) == CFG_V25_SHA, "Local v25.plist SHA mismatch")
    need(sha(new_cfg) == CFG_V26_SHA, "Local config.v26-usb.plist SHA mismatch")
    need(old_cfg.count(KEXT_V25_NAME.encode()) == 1, "v25 kext count != 1")
    need(old_cfg.replace(KEXT_V25_NAME.encode(), KEXT_V26_NAME.encode()) == new_cfg, "plist replace mismatch")
    d_old = plistlib.loads(old_cfg)
    d_new = plistlib.loads(new_cfg)
    need(d_new["Kernel"]["Add"][30]["BundlePath"] == KEXT_V26_NAME, "Kernel/Add[30] BundlePath")
    need(d_new["Kernel"]["Add"][30]["Enabled"] is True, "Kernel/Add[30] Enabled")
    d_old["Kernel"]["Add"][30]["BundlePath"] = KEXT_V26_NAME
    need(d_old == d_new, "Unexpected diff outside Kernel/Add[30]")
    need(tree(KEXT_V26_SRC) == KEXT_V26_MANIFEST, "Local v26 kext manifest mismatch")
    verify_codesign(KEXT_V26_SRC)
    verify_ocvalidate_parity(CFG_V26_SRC)
    log("local v26 Stage 2 artifacts verified OK")
    return old_cfg, new_cfg


def disk_info():
    d = plistlib.loads(sp.check_output(["/usr/sbin/diskutil", "info", "-plist", DISK]))
    need(
        d["DiskUUID"].upper() == EFI_UUID
        and d["Content"] == "EFI"
        and d["Internal"] is True
        and d["DeviceIdentifier"] == DISK,
        f"Unexpected disk identity: {d.get('DeviceIdentifier')} / {d.get('DiskUUID')} / {d.get('Content')}",
    )
    return d


def mount_efi(ro):
    need(not disk_info().get("MountPoint"), f"{DISK} is already mounted")
    mp = Path(tempfile.mkdtemp(prefix="v26efi.", dir="/private/tmp"))
    cmd = ["/usr/sbin/diskutil", "mount"] + (["readOnly"] if ro else []) + ["-mountPoint", str(mp), DISK]
    sp.run(cmd, check=True)
    need(disk_info()["MountPoint"] == str(mp) and mp.is_mount(), "Mount verification failed")
    return mp / "EFI/OC"


def umount_efi(oc):
    for attempt in range(10):
        try:
            sp.run(["/usr/sbin/diskutil", "unmount", DISK], check=True)
            break
        except sp.CalledProcessError:
            if attempt == 9:
                raise
            time.sleep(2)
    mp = oc.parents[1]
    if mp.is_dir():
        mp.rmdir()


def check_oc(oc, want_cfg, old_cfg, staged):
    need((oc / "config.plist").read_bytes() == want_cfg, "EFI config.plist mismatch")
    verify_ocvalidate_parity(oc / "config.plist")
    v25_live = oc / "Kexts" / KEXT_V25_NAME
    need(tree(v25_live) == KEXT_V25_MANIFEST, "Rollback v25 kext missing or drifted")
    verify_codesign(v25_live)
    for must_keep in [
        "config.before-rcs1-20261216.plist",
        "config.before-bcs5-20261216.plist",
        "config.before-q9-20261217.plist",
        "config.before-v25-20261217.plist",
    ]:
        need((oc / must_keep).is_file(), f"Missing historical rollback plist: {must_keep}")
    if staged:
        need((oc / BACKUP_PLIST_NAME).read_bytes() == old_cfg, "EFI v26 backup plist mismatch")
        v26_live = oc / "Kexts" / KEXT_V26_NAME
        need(tree(v26_live) == KEXT_V26_MANIFEST, "EFI v26 kext manifest mismatch")
        verify_codesign(v26_live)
    log("EFI verified:", sha(want_cfg), "staged=", staged)


def install():
    old_cfg, new_cfg = verify_local_artifacts()
    need(os.getuid() == 0, "Must run install as root (sudo)")
    oc = mount_efi(False)
    try:
        check_oc(oc, old_cfg, old_cfg, False)
        free_bytes = shutil.disk_usage(oc).free
        log(f"disk0s10 EFI free space: {free_bytes / (1024*1024):.2f} MiB")
        need(free_bytes > 10_000_000, f"Insufficient EFI free space: {free_bytes} bytes")

        dest_kext = oc / "Kexts" / KEXT_V26_NAME
        if not dest_kext.exists():
            tmp_kext = oc / "Kexts" / "v26.staging"
            if tmp_kext.exists():
                shutil.rmtree(tmp_kext)
            shutil.copytree(KEXT_V26_SRC, tmp_kext, copy_function=shutil.copyfile)
            for dot in tmp_kext.rglob("._*"):
                dot.unlink(missing_ok=True)
            need(tree(tmp_kext) == KEXT_V26_MANIFEST, "EFI kext staging mismatch")
            verify_codesign(tmp_kext)
            tmp_kext.rename(dest_kext)

        bak_plist = oc / BACKUP_PLIST_NAME
        if not bak_plist.exists():
            write_new_file(bak_plist, old_cfg)
        check_oc(oc, old_cfg, old_cfg, True)

        replace_cfg(oc, old_cfg, new_cfg)
        check_oc(oc, new_cfg, old_cfg, True)
    except BaseException:
        try:
            if (oc / "config.plist").read_bytes() == new_cfg:
                replace_cfg(oc, new_cfg, old_cfg)
        finally:
            os.sync()
        raise
    finally:
        umount_efi(oc)

    # Mandatory read-only remount read-back verification
    oc_ro = mount_efi(True)
    try:
        check_oc(oc_ro, new_cfg, old_cfg, True)
        log("READ-ONLY REMOUNT VERIFICATION PASSED")
    finally:
        umount_efi(oc_ro)
    need(not disk_info().get("MountPoint"), "disk0s10 remained mounted")
    log("VERIFIED: disk0s10 internal EFI updated to NootedGreenK3502ZAV26Clean.kext (v25 rollback preserved). Manual reboot pending.")


def rollback():
    old_cfg, new_cfg = verify_local_artifacts()
    need(os.getuid() == 0, "Must run rollback as root (sudo)")
    oc = mount_efi(False)
    try:
        check_oc(oc, new_cfg, old_cfg, True)
        replace_cfg(oc, new_cfg, old_cfg)
        check_oc(oc, old_cfg, old_cfg, True)
    finally:
        umount_efi(oc)

    oc_ro = mount_efi(True)
    try:
        check_oc(oc_ro, old_cfg, old_cfg, True)
        log("READ-ONLY REMOUNT ROLLBACK VERIFICATION PASSED")
    finally:
        umount_efi(oc_ro)
    need(not disk_info().get("MountPoint"), "disk0s10 remained mounted")
    log("ROLLED BACK disk0s10 internal EFI to v25 cleanly.")


def simulate():
    old_cfg, new_cfg = verify_local_artifacts()
    with tempfile.TemporaryDirectory(prefix="sim_v26_disk0s10_") as td_str:
        oc = Path(td_str) / "EFI/OC"
        (oc / "Kexts").mkdir(parents=True)
        (oc / "config.plist").write_bytes(old_cfg)
        for mk in [
            "config.before-rcs1-20261216.plist",
            "config.before-bcs5-20261216.plist",
            "config.before-q9-20261217.plist",
            "config.before-v25-20261217.plist",
        ]:
            (oc / mk).write_bytes(old_cfg)
        shutil.copytree(
            V25_DIR / "候选/kernel-v25/candidate-build" / KEXT_V25_NAME,
            oc / "Kexts" / KEXT_V25_NAME,
            copy_function=shutil.copyfile,
        )

        check_oc(oc, old_cfg, old_cfg, False)
        shutil.copytree(KEXT_V26_SRC, oc / "Kexts" / KEXT_V26_NAME, copy_function=shutil.copyfile)
        write_new_file(oc / BACKUP_PLIST_NAME, old_cfg)
        check_oc(oc, old_cfg, old_cfg, True)
        replace_cfg(oc, old_cfg, new_cfg)
        check_oc(oc, new_cfg, old_cfg, True)
        # Rollback simulation
        replace_cfg(oc, new_cfg, old_cfg)
        check_oc(oc, old_cfg, old_cfg, True)
        log("DISK0S10 SIMULATION PASSED (forward install + backup + full rollback verified)")


if __name__ == "__main__":
    cmd = sys.argv[1:]
    if cmd == ["simulate"]:
        simulate()
    elif cmd == ["install"]:
        install()
    elif cmd == ["rollback"]:
        rollback()
    else:
        print("Usage: deploy_v26_disk0s10.py [simulate|install|rollback]", file=sys.stderr)
        sys.exit(2)
