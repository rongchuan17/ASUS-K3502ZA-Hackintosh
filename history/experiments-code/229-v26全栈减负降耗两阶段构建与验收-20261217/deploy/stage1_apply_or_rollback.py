#!/usr/bin/env python3
"""Atomic, rollback-safe Stage 1 (Pure Userland) installer & rollback script for K3502ZA v26:
  - Xe    : AppleIntelTGLGraphicsMTLDriver.bundle with libxedrv.dylib v28-v26
  - Metal : /Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib v4.43-v26
  - HDR10 : /Library/GPUBundles/V9AV1/libv9hdr10sync.dylib v4.7-v26

Zero kernel/EFI changes. Uses APFS atomic renamex_np (RENAME_SWAP) so live binaries are
never partially written and rollback restores v25 byte-for-byte in one command.

Usage:
  python3 stage1_apply_or_rollback.py simulate       # Offline dry-run + forward/rollback test
  python3 stage1_apply_or_rollback.py preflight      # Read-only check of local artifacts + live v25 files
  sudo python3 stage1_apply_or_rollback.py apply     # Atomic swap v25 -> v26 Stage 1 (backs up v25)
  sudo python3 stage1_apply_or_rollback.py rollback  # Atomic swap v26 Stage 1 -> v25 byte-for-byte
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
V26_DIR = DEP_DIR.parent
WS_DIR = V26_DIR.parent
V25_DIR = WS_DIR / "221-v25去噪日用版与全量收益整合-20261217"

LIVE_GPU_DIR = Path("/Library/GPUBundles")
LIVE_BUNDLE = LIVE_GPU_DIR / "AppleIntelTGLGraphicsMTLDriver.bundle"
LIVE_METAL = LIVE_GPU_DIR / "V9AV1/libv9mtlinitfix.dylib"
LIVE_HDR = LIVE_GPU_DIR / "V9AV1/libv9hdr10sync.dylib"

SYS_BACKUP_DIR = Path("/Library/Application Support/K3502ZA-V26-20261217")
SYS_BACKUP_BUNDLE = SYS_BACKUP_DIR / LIVE_BUNDLE.name
SYS_BACKUP_METAL = SYS_BACKUP_DIR / LIVE_METAL.name
SYS_BACKUP_HDR = SYS_BACKUP_DIR / LIVE_HDR.name

V26_BUNDLE_SRC = DEP_DIR / "stage/AppleIntelTGLGraphicsMTLDriver.bundle"
V26_METAL_SRC = V26_DIR / "stage1-userland/metal-v443/libv9mtlinitfix.dylib"
V26_HDR_SRC = V26_DIR / "stage1-userland/hdr10-v47/libv9hdr10sync.dylib"

# Ground-truth v25 digests (expected live state before apply)
V25_BUNDLE_DIGEST = "c5ee8f25b274fe178a3e8ace07f6b0a5a0e4f656650a93cf3485df62351841ab"
V25_METAL_SHA = "ce40edeb7149fd0f8ed68caf7195087727100f5a280b7b53699b8d2071d4692c"
V25_HDR_SHA = "3697ec4761196fa1e4b7942763bf1878b4c34036e52352bea353490c11b92c83"

# Ground-truth v26 Stage 1 digests
V26_BUNDLE_DIGEST = "12b7fa8e890be535cf63a73f41487b90d644e6db772986510a69831233e27120"
V26_METAL_SHA = "27c78f22b2395f115a70b484d1cc1245524752756b4dc9b4b7b9cd2079b7b913"
V26_HDR_SHA = "7a406bb27d0feb26a6dfdb742007fcf54ba451879270ad01fd412bfd18af4278"


def need(cond, msg):
    if not cond:
        raise RuntimeError(msg)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read_checked(path, expected_sha):
    b = path.read_bytes()
    got = sha(b)
    need(got == expected_sha, f"SHA mismatch for {path}: got {got}, expected {expected_sha}")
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


def write_new_file(path, data, mode=0o755):
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    path.chmod(mode)
    need(path.read_bytes() == data, f"Readback mismatch: {path}")


def swap_atomic(a, b):
    fn = ctypes.CDLL(None, use_errno=True).renamex_np
    if fn(os.fsencode(a), os.fsencode(b), 2):  # RENAME_SWAP = 2
        raise OSError(ctypes.get_errno(), f"renamex_np RENAME_SWAP failed: {a} <-> {b}")
    log("exchanged", a, "<->", b)


def verify_trio(bundle_p, metal_p, hdr_p, bundle_h, metal_h, hdr_h):
    need(digest(bundle_p) == bundle_h, f"Bundle digest mismatch at {bundle_p}")
    read_checked(metal_p, metal_h)
    read_checked(hdr_p, hdr_h)
    verify_codesign(bundle_p)
    verify_codesign(metal_p)
    verify_codesign(hdr_p)


def verify_local_v26():
    verify_trio(
        V26_BUNDLE_SRC, V26_METAL_SRC, V26_HDR_SRC,
        V26_BUNDLE_DIGEST, V26_METAL_SHA, V26_HDR_SHA,
    )
    log("local v26 Stage 1 artifacts verified OK (bundle + metal v4.43 + hdr10 v4.7)")


def preflight():
    verify_local_v26()
    for p in (LIVE_BUNDLE, LIVE_METAL, LIVE_HDR, SYS_BACKUP_DIR.parent):
        need(p.exists() and p.resolve() == p and p.stat().st_uid == 0, f"Unsafe path/ownership: {p}")
    cur_b = digest(LIVE_BUNDLE)
    cur_m = sha(LIVE_METAL.read_bytes())
    cur_h = sha(LIVE_HDR.read_bytes())
    if (cur_b, cur_m, cur_h) == (V25_BUNDLE_DIGEST, V25_METAL_SHA, V25_HDR_SHA):
        verify_codesign(LIVE_BUNDLE)
        verify_codesign(LIVE_METAL)
        verify_codesign(LIVE_HDR)
        log("preflight OK: live system is clean v25 (ready for Stage 1 apply)")
        return "v25"
    if (cur_b, cur_m, cur_h) == (V26_BUNDLE_DIGEST, V26_METAL_SHA, V26_HDR_SHA):
        verify_codesign(LIVE_BUNDLE)
        verify_codesign(LIVE_METAL)
        verify_codesign(LIVE_HDR)
        log("preflight OK: live system already has v26 Stage 1 installed (ready for rollback if needed)")
        return "v26"
    raise RuntimeError(f"Unexpected live state: bundle={cur_b} metal={cur_m} hdr={cur_h}")


def apply():
    need(os.getuid() == 0, "Must run apply as root (sudo)")
    state = preflight()
    need(state == "v25", "Live system is not on v25; aborting apply")
    need(not SYS_BACKUP_DIR.exists() and not SYS_BACKUP_DIR.is_symlink(), f"Backup dir exists: {SYS_BACKUP_DIR}")

    SYS_BACKUP_DIR.mkdir(mode=0o700)
    try:
        sp.run(["/usr/bin/ditto", str(LIVE_BUNDLE), str(SYS_BACKUP_BUNDLE)], check=True)
        for rel in [
            "Contents/MacOS/libxedrv.dylib",
            "Contents/MacOS/AppleIntelTGLGraphicsMTLDriver",
            "Contents/_CodeSignature/CodeResources",
        ]:
            (SYS_BACKUP_BUNDLE / rel).write_bytes((V26_BUNDLE_SRC / rel).read_bytes())
        write_new_file(SYS_BACKUP_METAL, read_checked(V26_METAL_SRC, V26_METAL_SHA), 0o755)
        os.chown(SYS_BACKUP_METAL, 0, 0)
        write_new_file(SYS_BACKUP_HDR, read_checked(V26_HDR_SRC, V26_HDR_SHA), 0o755)
        os.chown(SYS_BACKUP_HDR, 0, 0)

        verify_trio(
            SYS_BACKUP_BUNDLE, SYS_BACKUP_METAL, SYS_BACKUP_HDR,
            V26_BUNDLE_DIGEST, V26_METAL_SHA, V26_HDR_SHA,
        )
        need(
            SYS_BACKUP_BUNDLE.stat().st_dev == LIVE_BUNDLE.stat().st_dev
            and SYS_BACKUP_METAL.stat().st_dev == LIVE_METAL.stat().st_dev
            and SYS_BACKUP_HDR.stat().st_dev == LIVE_HDR.stat().st_dev,
            "Staging dir must reside on same APFS volume as /Library/GPUBundles",
        )

        swaps = []
        try:
            for live_p, stage_p in [
                (LIVE_BUNDLE, SYS_BACKUP_BUNDLE),
                (LIVE_METAL, SYS_BACKUP_METAL),
                (LIVE_HDR, SYS_BACKUP_HDR),
            ]:
                swap_atomic(live_p, stage_p)
                swaps.append((live_p, stage_p))
            os.sync()
            verify_trio(
                LIVE_BUNDLE, LIVE_METAL, LIVE_HDR,
                V26_BUNDLE_DIGEST, V26_METAL_SHA, V26_HDR_SHA,
            )
            verify_trio(
                SYS_BACKUP_BUNDLE, SYS_BACKUP_METAL, SYS_BACKUP_HDR,
                V25_BUNDLE_DIGEST, V25_METAL_SHA, V25_HDR_SHA,
            )
        except BaseException:
            for live_p, stage_p in reversed(swaps):
                swap_atomic(live_p, stage_p)
            os.sync()
            raise
    except BaseException:
        if SYS_BACKUP_DIR.exists() and digest(LIVE_BUNDLE) == V25_BUNDLE_DIGEST:
            shutil.rmtree(SYS_BACKUP_DIR, ignore_errors=True)
        raise

    log("APPLIED Stage 1 v26 (Xe v28 + Metal v4.43 + HDR10 v4.7). v25 backup retained at", SYS_BACKUP_DIR)
    log("Restart apps (or reboot / re-login) to pick up updated userland dylibs.")


def rollback():
    need(os.getuid() == 0, "Must run rollback as root (sudo)")
    state = preflight()
    need(state == "v26", "Live system is not on v26 Stage 1; nothing to roll back")
    need(SYS_BACKUP_DIR.is_dir() and not SYS_BACKUP_DIR.is_symlink(), f"Missing backup dir: {SYS_BACKUP_DIR}")
    verify_trio(
        SYS_BACKUP_BUNDLE, SYS_BACKUP_METAL, SYS_BACKUP_HDR,
        V25_BUNDLE_DIGEST, V25_METAL_SHA, V25_HDR_SHA,
    )
    swaps = []
    try:
        for live_p, bak_p in [
            (LIVE_HDR, SYS_BACKUP_HDR),
            (LIVE_METAL, SYS_BACKUP_METAL),
            (LIVE_BUNDLE, SYS_BACKUP_BUNDLE),
        ]:
            swap_atomic(live_p, bak_p)
            swaps.append((live_p, bak_p))
        os.sync()
        verify_trio(
            LIVE_BUNDLE, LIVE_METAL, LIVE_HDR,
            V25_BUNDLE_DIGEST, V25_METAL_SHA, V25_HDR_SHA,
        )
    except BaseException:
        for live_p, bak_p in reversed(swaps):
            swap_atomic(live_p, bak_p)
        os.sync()
        raise
    shutil.rmtree(SYS_BACKUP_DIR)
    log("ROLLED BACK to v25 userland byte-for-byte. Backup staging dir cleaned.")


def simulate():
    verify_local_v26()
    v25_bundle_ref = V25_DIR / "部署/stage/AppleIntelTGLGraphicsMTLDriver.bundle"
    v25_metal_ref = V25_DIR / "候选/metal-v442/libv9mtlinitfix.dylib"
    v25_hdr_ref = WS_DIR / "01-当前已验证基线/系统安装文件/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib"

    with tempfile.TemporaryDirectory(prefix="sim_v26_stage1_") as td_str:
        td = Path(td_str)
        sim_gpu = td / "GPUBundles"
        sim_bak = td / "Backup"
        (sim_gpu / "V9AV1").mkdir(parents=True)
        sim_bak.mkdir(mode=0o700)

        sim_b = sim_gpu / LIVE_BUNDLE.name
        sim_m = sim_gpu / "V9AV1/libv9mtlinitfix.dylib"
        sim_h = sim_gpu / "V9AV1/libv9hdr10sync.dylib"
        shutil.copytree(v25_bundle_ref, sim_b, copy_function=shutil.copyfile)
        shutil.copyfile(v25_metal_ref, sim_m)
        shutil.copyfile(v25_hdr_ref, sim_h)
        verify_trio(sim_b, sim_m, sim_h, V25_BUNDLE_DIGEST, V25_METAL_SHA, V25_HDR_SHA)

        st_b = sim_bak / LIVE_BUNDLE.name
        st_m = sim_bak / LIVE_METAL.name
        st_h = sim_bak / LIVE_HDR.name
        shutil.copytree(V26_BUNDLE_SRC, st_b, copy_function=shutil.copyfile)
        shutil.copyfile(V26_METAL_SRC, st_m)
        shutil.copyfile(V26_HDR_SRC, st_h)
        verify_trio(st_b, st_m, st_h, V26_BUNDLE_DIGEST, V26_METAL_SHA, V26_HDR_SHA)

        # Forward atomic swap
        for lp, sp_ in [(sim_b, st_b), (sim_m, st_m), (sim_h, st_h)]:
            swap_atomic(lp, sp_)
        verify_trio(sim_b, sim_m, sim_h, V26_BUNDLE_DIGEST, V26_METAL_SHA, V26_HDR_SHA)
        verify_trio(st_b, st_m, st_h, V25_BUNDLE_DIGEST, V25_METAL_SHA, V25_HDR_SHA)

        # Full atomic rollback
        for lp, sp_ in [(sim_h, st_h), (sim_m, st_m), (sim_b, st_b)]:
            swap_atomic(lp, sp_)
        verify_trio(sim_b, sim_m, sim_h, V25_BUNDLE_DIGEST, V25_METAL_SHA, V25_HDR_SHA)
        log("STAGE 1 SIMULATION PASSED (forward atomic swap + full rollback verified byte-for-byte)")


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
        print("Usage: stage1_apply_or_rollback.py [simulate|preflight|apply|rollback]", file=sys.stderr)
        sys.exit(2)
