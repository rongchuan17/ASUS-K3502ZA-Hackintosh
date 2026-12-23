#!/usr/bin/env python3
"""Atomic, rollback-safe Pure Userland installer & rollback script for K3502ZA Xe v29:
  - Target: /Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle
            (upgrades libxedrv.dylib v28-v26 -> v29-v26-computefix)
  - Zero changes to libv9mtlinitfix.dylib, libv9hdr10sync.dylib, kernel/kext, or EFI.
  - Uses APFS atomic renamex_np (RENAME_SWAP) so live bundle is never partially written
    and rollback restores v26 byte-for-byte in one command.

Usage:
  python3 apply_or_rollback_xe_v29.py simulate       # Offline dry-run forward + rollback atomic swap
  python3 apply_or_rollback_xe_v29.py preflight      # Read-only check of local v29 + live v26 bundle
  sudo python3 apply_or_rollback_xe_v29.py apply     # Atomic swap v26 -> v29 (retains v26 backup)
  sudo python3 apply_or_rollback_xe_v29.py rollback  # Atomic swap v29 -> v26 byte-for-byte
"""
from pathlib import Path
import ctypes
import hashlib
import json
import os
import shutil
import subprocess as sp
import sys
import tempfile

DEP_DIR = Path(__file__).resolve().parent
D238_DIR = DEP_DIR.parent
WS_DIR = D238_DIR.parent
V26_DIR = WS_DIR / "229-v26全栈减负降耗两阶段构建与验收-20261217"

LIVE_BUNDLE = Path("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle")
SYS_BACKUP_DIR = Path("/Library/Application Support/K3502ZA-XE-V29-20261218")
SYS_BACKUP_BUNDLE = SYS_BACKUP_DIR / LIVE_BUNDLE.name

V26_BUNDLE_REF = V26_DIR / "deploy/stage/AppleIntelTGLGraphicsMTLDriver.bundle"
V29_BUNDLE_SRC = DEP_DIR / "stage/AppleIntelTGLGraphicsMTLDriver.bundle"

V26_BUNDLE_DIGEST = "12b7fa8e890be535cf63a73f41487b90d644e6db772986510a69831233e27120"
V26_XE_SHA = "f46821b0be842a215d63b5699fd49f1775b8b048ab6a700143bda08eb287b950"

V29_BUNDLE_DIGEST = "9173a6dae0220d803152eba7f9e81e048069f25415219bfadf358038c5ac85e3"
V29_XE_SHA = "62d0d28fbdb870504ab310998f3dfda65e852b542f1f6cf6f4e4e47de096bd3b"


def need(cond, msg):
    if not cond:
        raise RuntimeError(msg)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def tree(path: Path) -> dict:
    need(path.is_dir() and not path.is_symlink(), f"Not a real directory: {path}")
    r = {}
    for f in sorted(path.rglob("*")):
        need(not f.is_symlink(), f"Unexpected symlink: {f}")
        if f.is_file():
            r[str(f.relative_to(path))] = sha(f.read_bytes())
    return r


def digest(path: Path) -> str:
    return sha(json.dumps(tree(path), sort_keys=True).encode())


def verify_codesign(path: Path):
    sp.run(["/usr/bin/codesign", "--verify", "--strict", "--deep", str(path)], check=True)


def verify_bundle(path: Path, expected_digest: str, expected_xe_sha: str):
    got_d = digest(path)
    need(got_d == expected_digest, f"Bundle digest mismatch at {path}: got {got_d}, expected {expected_digest}")
    got_x = sha((path / "Contents/MacOS/libxedrv.dylib").read_bytes())
    need(got_x == expected_xe_sha, f"libxedrv SHA mismatch at {path}: got {got_x}, expected {expected_xe_sha}")
    verify_codesign(path)


def swap_atomic(a: Path, b: Path):
    fn = ctypes.CDLL(None, use_errno=True).renamex_np
    if fn(os.fsencode(a), os.fsencode(b), 2):  # RENAME_SWAP = 2
        raise OSError(ctypes.get_errno(), f"renamex_np RENAME_SWAP failed: {a} <-> {b}")
    print("exchanged", a, "<->", b, flush=True)


def verify_local_v29():
    verify_bundle(V29_BUNDLE_SRC, V29_BUNDLE_DIGEST, V29_XE_SHA)
    print("local v29 staged bundle verified OK (digest + libxedrv SHA + strict deep codesign)", flush=True)


def preflight():
    verify_local_v29()
    for p in (LIVE_BUNDLE, SYS_BACKUP_DIR.parent):
        need(p.exists() and p.resolve() == p and p.stat().st_uid == 0, f"Unsafe path/ownership: {p}")
    cur_d = digest(LIVE_BUNDLE)
    if cur_d == V26_BUNDLE_DIGEST:
        verify_bundle(LIVE_BUNDLE, V26_BUNDLE_DIGEST, V26_XE_SHA)
        print("preflight OK: live system is clean v26 (ready for Xe v29 apply)", flush=True)
        return "v26"
    if cur_d == V29_BUNDLE_DIGEST:
        verify_bundle(LIVE_BUNDLE, V29_BUNDLE_DIGEST, V29_XE_SHA)
        print("preflight OK: live system already has Xe v29 installed (ready for rollback if needed)", flush=True)
        return "v29"
    raise RuntimeError(f"Unexpected live bundle digest: {cur_d}")


def apply():
    need(os.getuid() == 0, "Must run apply as root (sudo)")
    state = preflight()
    need(state == "v26", "Live system is not on v26; aborting apply")
    need(not SYS_BACKUP_DIR.exists() and not SYS_BACKUP_DIR.is_symlink(), f"Backup dir exists: {SYS_BACKUP_DIR}")

    SYS_BACKUP_DIR.mkdir(mode=0o700)
    try:
        sp.run(["/usr/bin/ditto", str(LIVE_BUNDLE), str(SYS_BACKUP_BUNDLE)], check=True)
        for rel in [
            "Contents/MacOS/libxedrv.dylib",
            "Contents/MacOS/AppleIntelTGLGraphicsMTLDriver",
            "Contents/_CodeSignature/CodeResources",
        ]:
            (SYS_BACKUP_BUNDLE / rel).write_bytes((V29_BUNDLE_SRC / rel).read_bytes())
        verify_bundle(SYS_BACKUP_BUNDLE, V29_BUNDLE_DIGEST, V29_XE_SHA)
        need(SYS_BACKUP_BUNDLE.stat().st_dev == LIVE_BUNDLE.stat().st_dev,
             "Staging dir must reside on same APFS volume as /Library/GPUBundles")

        swap_atomic(LIVE_BUNDLE, SYS_BACKUP_BUNDLE)
        try:
            os.sync()
            verify_bundle(LIVE_BUNDLE, V29_BUNDLE_DIGEST, V29_XE_SHA)
            verify_bundle(SYS_BACKUP_BUNDLE, V26_BUNDLE_DIGEST, V26_XE_SHA)
        except BaseException:
            swap_atomic(LIVE_BUNDLE, SYS_BACKUP_BUNDLE)
            os.sync()
            raise
    except BaseException:
        if SYS_BACKUP_DIR.exists() and digest(LIVE_BUNDLE) == V26_BUNDLE_DIGEST:
            shutil.rmtree(SYS_BACKUP_DIR, ignore_errors=True)
        raise

    print("APPLIED Xe v29 (Gen12 ADDC + Compute PIPE_CONTROL/HDC fixes).", flush=True)
    print("v26 backup retained at:", SYS_BACKUP_DIR, flush=True)
    print("No reboot needed for newly launched apps (e.g. Geekbench 7); WindowServer keeps running safely.", flush=True)


def rollback():
    need(os.getuid() == 0, "Must run rollback as root (sudo)")
    state = preflight()
    need(state == "v29", "Live system is not on Xe v29; nothing to roll back")
    need(SYS_BACKUP_DIR.is_dir() and not SYS_BACKUP_DIR.is_symlink(), f"Missing backup dir: {SYS_BACKUP_DIR}")
    verify_bundle(SYS_BACKUP_BUNDLE, V26_BUNDLE_DIGEST, V26_XE_SHA)

    swap_atomic(LIVE_BUNDLE, SYS_BACKUP_BUNDLE)
    try:
        os.sync()
        verify_bundle(LIVE_BUNDLE, V26_BUNDLE_DIGEST, V26_XE_SHA)
    except BaseException:
        swap_atomic(LIVE_BUNDLE, SYS_BACKUP_BUNDLE)
        os.sync()
        raise
    shutil.rmtree(SYS_BACKUP_DIR)
    print("ROLLED BACK to v26 bundle byte-for-byte. Backup dir cleaned.", flush=True)


def simulate():
    verify_local_v29()
    verify_bundle(V26_BUNDLE_REF, V26_BUNDLE_DIGEST, V26_XE_SHA)
    with tempfile.TemporaryDirectory(prefix="sim_xe_v29_") as td_str:
        td = Path(td_str)
        sim_live = td / "GPUBundles" / LIVE_BUNDLE.name
        sim_stage = td / "Backup" / LIVE_BUNDLE.name
        sim_live.parent.mkdir(parents=True)
        sim_stage.parent.mkdir(parents=True, mode=0o700)

        shutil.copytree(V26_BUNDLE_REF, sim_live, copy_function=shutil.copyfile)
        shutil.copytree(V29_BUNDLE_SRC, sim_stage, copy_function=shutil.copyfile)
        verify_bundle(sim_live, V26_BUNDLE_DIGEST, V26_XE_SHA)
        verify_bundle(sim_stage, V29_BUNDLE_DIGEST, V29_XE_SHA)

        # Forward atomic swap
        swap_atomic(sim_live, sim_stage)
        verify_bundle(sim_live, V29_BUNDLE_DIGEST, V29_XE_SHA)
        verify_bundle(sim_stage, V26_BUNDLE_DIGEST, V26_XE_SHA)

        # Rollback atomic swap
        swap_atomic(sim_live, sim_stage)
        verify_bundle(sim_live, V26_BUNDLE_DIGEST, V26_XE_SHA)
        print("XE V29 SIMULATION PASSED (forward atomic swap + full rollback verified byte-for-byte)", flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1:]
    if cmd == ["simulate"]:
        simulate()
    elif cmd == ["preflight"]:
        preflight()
    elif cmd == ["apply"]:
        apply()
    elif cmd == ["rollback"]:
        rollback()
    else:
        print("Usage: apply_or_rollback_xe_v29.py [simulate|preflight|apply|rollback]", file=sys.stderr)
        sys.exit(2)
