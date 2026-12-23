#!/usr/bin/env python3
"""Atomic, rollback-safe deployment script for K3502ZA Clean Daily-Driver v25:
  - Kernel : NootedGreenK3502ZAV25Clean.kext (v9bf3 + BCS5 + CTX2, Q1-Q9/W1-W2/SLOT1-3/GT1 stripped)
  - Metal  : libv9mtlinitfix.dylib v4.42-v25 (v4.41 + v4.35 + v4.31 + opt-in v4.30.1)
  - Xe     : AppleIntelTGLGraphicsMTLDriver.bundle with libxedrv.dylib v27m-v25 (v25 + v26 + v27)
  - HDR    : libv9hdr10sync.dylib v4.6 (untouched, hash-verified)

Modes:
  python3 deploy_v25.py simulate   # Offline dry-run inside sandbox (swap + rollback + EFI copy)
  python3 deploy_v25.py preflight  # Read-only preflight verification of local + live system targets
  sudo python3 deploy_v25.py install # Atomic install + read-only disk0s10 remount verification (NO REBOOT)
"""
from pathlib import Path
import ctypes
import hashlib
import json
import os
import plistlib
import shutil
import subprocess as sp
import sys
import tempfile
import time

DEP_DIR = Path(__file__).resolve().parent
V25_DIR = DEP_DIR.parent
WS_DIR = V25_DIR.parent

DISK = "disk0s10"
EFI_UUID = "9C84351A-3C37-40DE-897C-8AA97861A58B"

LIVE_GPU_DIR = Path("/Library/GPUBundles")
LIVE_BUNDLE = LIVE_GPU_DIR / "AppleIntelTGLGraphicsMTLDriver.bundle"
LIVE_METAL = LIVE_GPU_DIR / "V9AV1/libv9mtlinitfix.dylib"
LIVE_HDR = LIVE_GPU_DIR / "V9AV1/libv9hdr10sync.dylib"

SYS_BACKUP_DIR = Path("/Library/Application Support/K3502ZA-V25-20261217")
SYS_BACKUP_BUNDLE = SYS_BACKUP_DIR / LIVE_BUNDLE.name
SYS_BACKUP_METAL = SYS_BACKUP_DIR / LIVE_METAL.name

KEXT_SRC = V25_DIR / "候选/kernel-v25/candidate-build/NootedGreenK3502ZAV25Clean.kext"
METAL_SRC = V25_DIR / "候选/metal-v442/libv9mtlinitfix.dylib"
BUNDLE_SRC = DEP_DIR / "stage/AppleIntelTGLGraphicsMTLDriver.bundle"
Q9_PLIST_PATH = V25_DIR / "回退/q9.plist"
V25_PLIST_PATH = DEP_DIR / "v25.plist"

OLD_KEXT_NAME = "NootedGreenK3502ZAV9bf2Bcs5Ctx2Q5Slot3GT1Q6Q7W1Q8W2Q9.kext"
NEW_KEXT_NAME = "NootedGreenK3502ZAV25Clean.kext"
BACKUP_PLIST_NAME = "config.before-v25-20261217.plist"

OLD_BUNDLE_DIGEST = "21df62624a68659de8cbf8b2c2f052c63d7c5aabbb443cb1d16053c932c05e0e"
NEW_BUNDLE_DIGEST = "c5ee8f25b274fe178a3e8ace07f6b0a5a0e4f656650a93cf3485df62351841ab"
OLD_METAL_SHA = "302ef075308cc63baf90ccba32956bf587fef29905b35f7a39decdd99e97560c"
NEW_METAL_SHA = "ce40edeb7149fd0f8ed68caf7195087727100f5a280b7b53699b8d2071d4692c"
HDR_SHA = "3697ec4761196fa1e4b7942763bf1878b4c34036e52352bea353490c11b92c83"
OLD_CFG_SHA = "1aa17edf297f33d59275c6ee7c3b8a55e135f48e21f3c3242f543d4f17ef5a59"
NEW_CFG_SHA = "2e1b7c0d0153757695bcf6b3c2440f93c4fc5e57554b20c8bf7c8bdcf019e3a9"

NEW_KEXT_MANIFEST = {
    "Contents/Info.plist": "58e1dcc90e34756f183f95e76a34d83574b0b5355fa560c2f23e87b43129e6f2",
    "Contents/MacOS/NootedGreen": "92ff426b0fedadab5620e15d5f7ccc90c1cd248de9cb48ba300796b101d96f09",
    "Contents/_CodeSignature/CodeResources": "6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b",
}
Q9_KEXT_MANIFEST = {
    "Contents/Info.plist": "58e1dcc90e34756f183f95e76a34d83574b0b5355fa560c2f23e87b43129e6f2",
    "Contents/MacOS/NootedGreen": "f244565900869d400af937ab34ab19c994328c68c9f9af5720a7076972b851ef",
    "Contents/_CodeSignature/CodeResources": "6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b",
}

def need(cond, msg):
    if not cond:
        raise RuntimeError(msg)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def read_checked(path, expected_sha):
    b = path.read_bytes()
    need(sha(b) == expected_sha, f"SHA mismatch for {path}: got {sha(b)}, expected {expected_sha}")
    return b

def tree(path):
    need(path.is_dir() and not path.is_symlink(), f"Not a real directory: {path}")
    r = {}
    for f in sorted(path.rglob("*")):
        need(not f.is_symlink(), f"Unexpected symlink: {f}")
        if f.is_file():
            r[str(f.relative_to(path))] = sha(f.read_bytes())
    return r

def digest(path):
    return sha(json.dumps(tree(path), sort_keys=True).encode())

def verify_codesign(path):
    sp.run(["/usr/bin/codesign", "--verify", "--strict", "--deep", str(path)], check=True)

def log(*args):
    print(*args, flush=True)

def write_new_file(path, data):
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    need(path.read_bytes() == data, f"Readback mismatch after write: {path}")

def swap_atomic(a, b):
    fn = ctypes.CDLL(None, use_errno=True).renamex_np
    if fn(os.fsencode(a), os.fsencode(b), 2):
        raise OSError(ctypes.get_errno(), f"renamex_np failed: {a} <-> {b}")
    log("exchanged", a, "<->", b)

def verify_artifacts_local():
    old_cfg = read_checked(Q9_PLIST_PATH, OLD_CFG_SHA)
    new_cfg = read_checked(V25_PLIST_PATH, NEW_CFG_SHA)
    need(old_cfg.count(OLD_KEXT_NAME.encode()) == 1, "OLD_KEXT_NAME count")
    need(old_cfg.replace(OLD_KEXT_NAME.encode(), NEW_KEXT_NAME.encode()) == new_cfg, "plist replace mismatch")
    d_old = plistlib.loads(old_cfg)
    d_new = plistlib.loads(new_cfg)
    need(d_new["Kernel"]["Add"][30]["BundlePath"] == NEW_KEXT_NAME, "Kernel/Add[30] BundlePath")
    need(d_new["Kernel"]["Add"][30]["Enabled"] is True, "Kernel/Add[30] Enabled")
    d_old["Kernel"]["Add"][30]["BundlePath"] = NEW_KEXT_NAME
    need(d_old == d_new, "Unexpected config.plist change outside Kernel/Add[30]")

    need(tree(KEXT_SRC) == NEW_KEXT_MANIFEST, "Local v25 kext manifest mismatch")
    verify_codesign(KEXT_SRC)
    need(digest(BUNDLE_SRC) == NEW_BUNDLE_DIGEST, "Local staged bundle digest mismatch")
    verify_codesign(BUNDLE_SRC)
    read_checked(METAL_SRC, NEW_METAL_SHA)
    verify_codesign(METAL_SRC)
    log("local v25 artifacts verified OK")
    return old_cfg, new_cfg

def verify_libs(bundle_p, metal_p, bundle_h, metal_h):
    need(digest(bundle_p) == bundle_h, f"Bundle digest mismatch at {bundle_p}")
    read_checked(metal_p, metal_h)
    verify_codesign(bundle_p)
    verify_codesign(metal_p)

def disk_info():
    d = plistlib.loads(sp.check_output(["/usr/sbin/diskutil", "info", "-plist", DISK]))
    need(
        d["DiskUUID"].upper() == EFI_UUID
        and d["Content"] == "EFI"
        and d["Internal"]
        and d["DeviceIdentifier"] == DISK,
        f"Unexpected disk identity: {d.get('DiskUUID')} / {d.get('Content')}",
    )
    return d

def mount_efi(ro):
    need(not disk_info().get("MountPoint"), f"{DISK} is already mounted")
    mp = Path(tempfile.mkdtemp(prefix="v25.", dir="/private/tmp"))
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
    need((oc / "config.plist").read_bytes() == want_cfg, "EFI config.plist drift")
    q9_live = oc / "Kexts" / OLD_KEXT_NAME
    need(tree(q9_live) == Q9_KEXT_MANIFEST, "Rollback Q9 kext missing or drifted")
    verify_codesign(q9_live)
    for must_keep in ["config.before-rcs1-20261216.plist", "config.before-bcs5-20261216.plist", "config.before-q9-20261217.plist"]:
        need((oc / must_keep).is_file(), f"Missing historical rollback plist: {must_keep}")
    if staged:
        need((oc / BACKUP_PLIST_NAME).read_bytes() == old_cfg, "EFI v25 backup plist mismatch")
        v25_live = oc / "Kexts" / NEW_KEXT_NAME
        need(tree(v25_live) == NEW_KEXT_MANIFEST, "EFI v25 kext manifest mismatch")
        verify_codesign(v25_live)
    log("EFI verified:", sha(want_cfg), "staged=", staged)

def replace_cfg(oc, expected_before, new_bytes):
    tmp = oc / "config.v25.stage"
    if tmp.exists():
        tmp.unlink()
    write_new_file(tmp, new_bytes)
    need((oc / "config.plist").read_bytes() == expected_before, "config.plist changed before replace")
    os.replace(tmp, oc / "config.plist")

def preflight():
    old_cfg, new_cfg = verify_artifacts_local()
    verify_libs(LIVE_BUNDLE, LIVE_METAL, OLD_BUNDLE_DIGEST, OLD_METAL_SHA)
    read_checked(LIVE_HDR, HDR_SHA)
    need(not SYS_BACKUP_DIR.exists() and not SYS_BACKUP_DIR.is_symlink(), f"Backup dir already exists: {SYS_BACKUP_DIR}")
    for p in (LIVE_BUNDLE, LIVE_METAL, LIVE_HDR, SYS_BACKUP_DIR.parent):
        need(p.resolve() == p and p.stat().st_uid == 0, f"Unsafe path ownership/symlink: {p}")
    log("preflight OK (live v4.34 + Xe v25 + HDR v4.6 verified, ready for v25 install)")
    return old_cfg, new_cfg

def stage_userland():
    SYS_BACKUP_DIR.mkdir(mode=0o700)
    sp.run(["/usr/bin/ditto", str(LIVE_BUNDLE), str(SYS_BACKUP_BUNDLE)], check=True)
    for rel in [
        "Contents/MacOS/libxedrv.dylib",
        "Contents/MacOS/AppleIntelTGLGraphicsMTLDriver",
        "Contents/_CodeSignature/CodeResources",
    ]:
        (SYS_BACKUP_BUNDLE / rel).write_bytes((BUNDLE_SRC / rel).read_bytes())
    write_new_file(SYS_BACKUP_METAL, read_checked(METAL_SRC, NEW_METAL_SHA))
    SYS_BACKUP_METAL.chmod(0o755)
    os.chown(SYS_BACKUP_METAL, 0, 0)
    verify_libs(SYS_BACKUP_BUNDLE, SYS_BACKUP_METAL, NEW_BUNDLE_DIGEST, NEW_METAL_SHA)
    need(
        SYS_BACKUP_BUNDLE.stat().st_dev == LIVE_BUNDLE.stat().st_dev
        and SYS_BACKUP_METAL.stat().st_dev == LIVE_METAL.stat().st_dev,
        "Staging dir is not on same APFS filesystem as /Library/GPUBundles",
    )
    log("system userland stage validated at", SYS_BACKUP_DIR)

def install():
    old_cfg, new_cfg = preflight()
    need(os.getuid() == 0, "Must run install as root (sudo)")
    oc = mount_efi(False)
    swaps = []
    try:
        check_oc(oc, old_cfg, old_cfg, False)
        free_bytes = shutil.disk_usage(oc).free
        log(f"EFI free space: {free_bytes / (1024*1024):.2f} MiB")
        need(free_bytes > 10_000_000, f"Insufficient EFI free space: {free_bytes} bytes")

        dest_kext = oc / "Kexts" / NEW_KEXT_NAME
        if not dest_kext.exists():
            tmp_kext = oc / "Kexts" / "v25.staging"
            if tmp_kext.exists():
                shutil.rmtree(tmp_kext)
            shutil.copytree(KEXT_SRC, tmp_kext, copy_function=shutil.copyfile)
            need(tree(tmp_kext) == NEW_KEXT_MANIFEST, "EFI kext staging mismatch")
            verify_codesign(tmp_kext)
            tmp_kext.rename(dest_kext)

        bak_plist = oc / BACKUP_PLIST_NAME
        if not bak_plist.exists():
            write_new_file(bak_plist, old_cfg)
        check_oc(oc, old_cfg, old_cfg, True)

        stage_userland()
        verify_libs(LIVE_BUNDLE, LIVE_METAL, OLD_BUNDLE_DIGEST, OLD_METAL_SHA)

        for live_p, stage_p in [(LIVE_BUNDLE, SYS_BACKUP_BUNDLE), (LIVE_METAL, SYS_BACKUP_METAL)]:
            swap_atomic(live_p, stage_p)
            swaps.append((live_p, stage_p))

        verify_libs(LIVE_BUNDLE, LIVE_METAL, NEW_BUNDLE_DIGEST, NEW_METAL_SHA)
        verify_libs(SYS_BACKUP_BUNDLE, SYS_BACKUP_METAL, OLD_BUNDLE_DIGEST, OLD_METAL_SHA)
        read_checked(LIVE_HDR, HDR_SHA)

        replace_cfg(oc, old_cfg, new_cfg)
        os.sync()
        check_oc(oc, new_cfg, old_cfg, True)
    except BaseException:
        try:
            if (oc / "config.plist").read_bytes() == new_cfg:
                replace_cfg(oc, new_cfg, old_cfg)
        finally:
            for live_p, stage_p in reversed(swaps):
                swap_atomic(live_p, stage_p)
            os.sync()
        raise
    finally:
        umount_efi(oc)

    # Mandatory read-only remount read-back check
    oc_ro = mount_efi(True)
    try:
        check_oc(oc_ro, new_cfg, old_cfg, True)
        verify_libs(LIVE_BUNDLE, LIVE_METAL, NEW_BUNDLE_DIGEST, NEW_METAL_SHA)
        verify_libs(SYS_BACKUP_BUNDLE, SYS_BACKUP_METAL, OLD_BUNDLE_DIGEST, OLD_METAL_SHA)
        read_checked(LIVE_HDR, HDR_SHA)
        log("READ-ONLY REMOUNT VERIFICATION PASSED")
    finally:
        umount_efi(oc_ro)
    need(not disk_info().get("MountPoint"), "EFI remained mounted")
    log("VERIFIED: v25 Clean (NootedGreenK3502ZAV25Clean.kext + Metal v4.42-v25 + Xe v27m-v25 + HDR v4.6). Manual reboot pending.")

def simulate():
    old_cfg, new_cfg = verify_artifacts_local()
    with tempfile.TemporaryDirectory(prefix="sim_v25_") as td_str:
        td = Path(td_str)
        sim_gpu = td / "GPUBundles"
        sim_bak = td / "Backup"
        sim_oc = td / "EFI/OC"
        (sim_gpu / "V9AV1").mkdir(parents=True)
        (sim_oc / "Kexts").mkdir(parents=True)
        sim_bak.mkdir(mode=0o700)

        # Populate simulated live environment
        sim_l = sim_gpu / LIVE_BUNDLE.name
        sim_m = sim_gpu / "V9AV1/libv9mtlinitfix.dylib"
        shutil.copytree(V25_DIR / "回退/AppleIntelTGLGraphicsMTLDriver.bundle", sim_l, copy_function=shutil.copyfile)
        shutil.copyfile(V25_DIR / "回退/libv9mtlinitfix.dylib", sim_m)
        (sim_oc / "config.plist").write_bytes(old_cfg)
        for mk in ["config.before-rcs1-20261216.plist", "config.before-bcs5-20261216.plist", "config.before-q9-20261217.plist"]:
            (sim_oc / mk).write_bytes(old_cfg)
        q9_src = WS_DIR / "217-Q9完整队列追踪-20261217/候选/q9/checked" / OLD_KEXT_NAME
        if not q9_src.exists():
            q9_src = next(WS_DIR.glob("217-*/候选/q9/checked/*.kext"))
        shutil.copytree(q9_src, sim_oc / "Kexts" / OLD_KEXT_NAME, copy_function=shutil.copyfile)

        # Stage new files
        sim_x = sim_bak / LIVE_BUNDLE.name
        sim_y = sim_bak / LIVE_METAL.name
        shutil.copytree(BUNDLE_SRC, sim_x, copy_function=shutil.copyfile)
        shutil.copyfile(METAL_SRC, sim_y)
        need(digest(sim_l) == OLD_BUNDLE_DIGEST, "sim old bundle")
        need(digest(sim_x) == NEW_BUNDLE_DIGEST, "sim new bundle")

        # Simulate EFI stage + swap
        check_oc(sim_oc, old_cfg, old_cfg, False)
        shutil.copytree(KEXT_SRC, sim_oc / "Kexts" / NEW_KEXT_NAME, copy_function=shutil.copyfile)
        write_new_file(sim_oc / BACKUP_PLIST_NAME, old_cfg)
        swap_atomic(sim_l, sim_x)
        swap_atomic(sim_m, sim_y)
        replace_cfg(sim_oc, old_cfg, new_cfg)
        check_oc(sim_oc, new_cfg, old_cfg, True)
        need(digest(sim_l) == NEW_BUNDLE_DIGEST and sha(sim_m.read_bytes()) == NEW_METAL_SHA, "sim swapped live")
        need(digest(sim_x) == OLD_BUNDLE_DIGEST and sha(sim_y.read_bytes()) == OLD_METAL_SHA, "sim swapped backup")

        # Simulate instant rollback reversal
        replace_cfg(sim_oc, new_cfg, old_cfg)
        swap_atomic(sim_m, sim_y)
        swap_atomic(sim_l, sim_x)
        need(digest(sim_l) == OLD_BUNDLE_DIGEST and sha(sim_m.read_bytes()) == OLD_METAL_SHA, "sim rollback live")
        need((sim_oc / "config.plist").read_bytes() == old_cfg, "sim rollback cfg")
        log("SIMULATION PASSED (forward install + atomic swap + full rollback verified)")

if __name__ == "__main__":
    cmd = sys.argv[1:]
    if cmd == ["simulate"]:
        simulate()
    elif cmd == ["preflight"]:
        preflight()
    elif cmd == ["install"]:
        install()
    else:
        print("Usage: deploy_v25.py [simulate|preflight|install]", file=sys.stderr)
        sys.exit(2)
