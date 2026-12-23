#!/usr/bin/env python3
"""Atomic, rollback-safe installer & rollback script for libv9mtlinitfix.dylib v4.44:
  - Target: /Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib
  - Backup: /Library/Application Support/K3502ZA-MTL-v444-20261220/libv9mtlinitfix.dylib (exact v4.43)

Zero kernel/EFI changes. Zero app signature changes. Uses APFS atomic renamex_np (RENAME_SWAP)
so live dylib is never partially written and rollback restores v4.43 byte-for-byte in one command.

Hot opt-in legacy mode (no rollback needed to test A/B):
  - Per-app env: V9MTL_EAGER_SIGNAL_RCS_DRAIN=1  (restores v4.43 eager producer-side RCS signal drain)

Usage:
  python3 deploy_mtl_v444.py simulate       # Offline dry-run atomic swap + rollback test
  python3 deploy_mtl_v444.py preflight      # Read-only check of local v4.44 + live v4.43
  sudo python3 deploy_mtl_v444.py apply     # Atomic swap v4.43 -> v4.44 (backs up v4.43)
  sudo python3 deploy_mtl_v444.py rollback  # Atomic swap v4.44 -> v4.43 byte-for-byte
"""
from pathlib import Path
import ctypes
import hashlib
import os
import shutil
import subprocess as sp
import sys
import tempfile

DEP_DIR = Path(__file__).resolve().parent
WORK_DIR = DEP_DIR.parent
WS_DIR = WORK_DIR.parent

LIVE_MTL = Path("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib")
SYS_BACKUP_DIR = Path("/Library/Application Support/K3502ZA-MTL-v444-20261220")
SYS_BACKUP_MTL = SYS_BACKUP_DIR / LIVE_MTL.name

V444_MTL_SRC = WORK_DIR / "libv9mtlinitfix.dylib"
V443_MTL_REF = WS_DIR / "01-当前已验证基线/系统安装文件/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib"

V443_MTL_SHA = "27c78f22b2395f115a70b484d1cc1245524752756b4dc9b4b7b9cd2079b7b913"
V444_MTL_SHA = "0ab347994900a16cb0101c495feac73b5465c48e1183f3b88060fdc51423931f"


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


def verify_codesign(path):
    sp.run(["/usr/bin/codesign", "--verify", "--strict", str(path)], check=True)


def verify_dylib(path, expected_sha):
    read_checked(path, expected_sha)
    verify_codesign(path)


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


def verify_local_v444():
    verify_dylib(V444_MTL_SRC, V444_MTL_SHA)
    out = sp.check_output(["/usr/bin/otool", "-D", str(V444_MTL_SRC)], text=True)
    need("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib" in out, f"Bad install_name: {out}")
    deps = sp.check_output(["/usr/bin/otool", "-L", str(V444_MTL_SRC)], text=True)
    need("QuartzCore" not in deps and "OpenGL" not in deps, f"Unexpected link dependency:\n{deps}")
    syms_new = sp.check_output(["/usr/bin/nm", "-gU", str(V444_MTL_SRC)], text=True)
    syms_ref = sp.check_output(["/usr/bin/nm", "-gU", str(V443_MTL_REF)], text=True)
    names_new = [l.split()[-1] for l in syms_new.splitlines() if l.strip()]
    names_ref = [l.split()[-1] for l in syms_ref.splitlines() if l.strip()]
    need(names_new == names_ref and len(names_new) == 19, f"ABI mismatch: {names_new} vs {names_ref}")
    log("local v4.44 dylib verified OK (SHA + codesign + install_name + 19/19 ABI + zero QuartzCore/OpenGL deps)")


def preflight():
    verify_local_v444()
    for p in (LIVE_MTL, SYS_BACKUP_DIR.parent):
        need(p.exists() and p.resolve() == p and p.stat().st_uid == 0, f"Unsafe path/ownership: {p}")
    cur = sha(LIVE_MTL.read_bytes())
    if cur == V443_MTL_SHA:
        verify_codesign(LIVE_MTL)
        log("preflight OK: live system is clean v4.43 (ready for v4.44 apply)")
        return "v4.43"
    if cur == V444_MTL_SHA:
        verify_codesign(LIVE_MTL)
        log("preflight OK: live system already has v4.44 installed (ready for rollback if needed)")
        return "v4.44"
    raise RuntimeError(f"Unexpected live libv9mtlinitfix.dylib SHA: {cur}")


def apply():
    need(os.getuid() == 0, "Must run apply as root (sudo)")
    state = preflight()
    need(state == "v4.43", "Live system is not on v4.43; aborting apply")
    need(not SYS_BACKUP_DIR.exists() and not SYS_BACKUP_DIR.is_symlink(), f"Backup dir exists: {SYS_BACKUP_DIR}")

    SYS_BACKUP_DIR.mkdir(mode=0o700)
    try:
        data = read_checked(V444_MTL_SRC, V444_MTL_SHA)
        write_new_file(SYS_BACKUP_MTL, data, 0o755)
        os.chown(SYS_BACKUP_MTL, 0, 0)
        verify_dylib(SYS_BACKUP_MTL, V444_MTL_SHA)
        need(
            SYS_BACKUP_MTL.stat().st_dev == LIVE_MTL.stat().st_dev,
            "Staging dir must reside on same APFS volume as /Library/GPUBundles",
        )
        swap_atomic(LIVE_MTL, SYS_BACKUP_MTL)
        os.sync()
        try:
            verify_dylib(LIVE_MTL, V444_MTL_SHA)
            verify_dylib(SYS_BACKUP_MTL, V443_MTL_SHA)
        except BaseException:
            swap_atomic(LIVE_MTL, SYS_BACKUP_MTL)
            os.sync()
            raise
    except BaseException:
        if SYS_BACKUP_DIR.exists() and sha(LIVE_MTL.read_bytes()) == V443_MTL_SHA:
            shutil.rmtree(SYS_BACKUP_DIR, ignore_errors=True)
        raise

    log("APPLIED libv9mtlinitfix.dylib v4.44 atomically. v4.43 backup retained at", SYS_BACKUP_MTL)
    log("Quit and relaunch Codex / Chromium / Electron apps to pick up v4.44 (no system reboot required).")


def rollback():
    need(os.getuid() == 0, "Must run rollback as root (sudo)")
    state = preflight()
    need(state == "v4.44", "Live system is not on v4.44; nothing to roll back")
    need(SYS_BACKUP_MTL.is_file() and not SYS_BACKUP_MTL.is_symlink(), f"Missing backup: {SYS_BACKUP_MTL}")
    verify_dylib(SYS_BACKUP_MTL, V443_MTL_SHA)
    swap_atomic(LIVE_MTL, SYS_BACKUP_MTL)
    os.sync()
    try:
        verify_dylib(LIVE_MTL, V443_MTL_SHA)
    except BaseException:
        swap_atomic(LIVE_MTL, SYS_BACKUP_MTL)
        os.sync()
        raise
    shutil.rmtree(SYS_BACKUP_DIR)
    log("ROLLED BACK libv9mtlinitfix.dylib to v4.43 byte-for-byte. Backup dir cleaned.")


def simulate():
    verify_local_v444()
    verify_dylib(V443_MTL_REF, V443_MTL_SHA)
    with tempfile.TemporaryDirectory(prefix="sim_mtl_v444_") as td_str:
        td = Path(td_str)
        sim_live = td / "live/libv9mtlinitfix.dylib"
        sim_bak = td / "bak/libv9mtlinitfix.dylib"
        sim_live.parent.mkdir(parents=True)
        sim_bak.parent.mkdir(mode=0o700)

        shutil.copyfile(V443_MTL_REF, sim_live)
        sim_live.chmod(0o755)
        verify_dylib(sim_live, V443_MTL_SHA)

        write_new_file(sim_bak, read_checked(V444_MTL_SRC, V444_MTL_SHA), 0o755)
        verify_dylib(sim_bak, V444_MTL_SHA)

        swap_atomic(sim_live, sim_bak)
        verify_dylib(sim_live, V444_MTL_SHA)
        verify_dylib(sim_bak, V443_MTL_SHA)

        swap_atomic(sim_live, sim_bak)
        verify_dylib(sim_live, V443_MTL_SHA)
        verify_dylib(sim_bak, V444_MTL_SHA)
        log("SIMULATION PASSED (v4.43 -> v4.44 atomic swap + full rollback verified byte-for-byte)")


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
        print("Usage: deploy_mtl_v444.py [simulate|preflight|apply|rollback]", file=sys.stderr)
        sys.exit(2)
