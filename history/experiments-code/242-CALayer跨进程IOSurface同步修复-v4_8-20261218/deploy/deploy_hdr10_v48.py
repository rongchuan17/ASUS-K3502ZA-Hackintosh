#!/usr/bin/env python3
"""Atomic, rollback-safe installer & rollback script for libv9hdr10sync.dylib v4.8:
  - Target: /Library/GPUBundles/V9AV1/libv9hdr10sync.dylib
  - Backup: /Library/Application Support/K3502ZA-HDR10-v48-20261218/libv9hdr10sync.dylib (exact v4.7)

Zero kernel/EFI changes. Zero app signature changes. Uses APFS atomic renamex_np (RENAME_SWAP)
so live dylib is never partially written and rollback restores v4.7 byte-for-byte in one command.

Hot kill-switch (no rollback needed to test A/B):
  - Per-app env: V9CALAYER_SYNC_DISABLE=1
  - Runtime file: touch /tmp/v9calayer-sync-disable  (takes effect within ~2.15s)

Usage:
  python3 deploy_hdr10_v48.py simulate       # Offline dry-run atomic swap + rollback test
  python3 deploy_hdr10_v48.py preflight      # Read-only check of local v4.8 + live v4.7
  sudo python3 deploy_hdr10_v48.py apply     # Atomic swap v4.7 -> v4.8 (backs up v4.7)
  sudo python3 deploy_hdr10_v48.py rollback  # Atomic swap v4.8 -> v4.7 byte-for-byte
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

LIVE_HDR = Path("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib")
SYS_BACKUP_DIR = Path("/Library/Application Support/K3502ZA-HDR10-v48-20261218")
SYS_BACKUP_HDR = SYS_BACKUP_DIR / LIVE_HDR.name

V48_HDR_SRC = WORK_DIR / "build/libv9hdr10sync.dylib"
V47_HDR_REF = WS_DIR / "01-当前已验证基线/系统安装文件/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib"

V47_HDR_SHA = "7a406bb27d0feb26a6dfdb742007fcf54ba451879270ad01fd412bfd18af4278"
V48_HDR_SHA = "2cde84429094a5b7b2710c80fb4e3fdc13377425dfeefc316ed2f3b69676f1c3"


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


def verify_local_v48():
    verify_dylib(V48_HDR_SRC, V48_HDR_SHA)
    out = sp.check_output(["/usr/bin/otool", "-D", str(V48_HDR_SRC)], text=True)
    need("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib" in out, f"Bad install_name: {out}")
    deps = sp.check_output(["/usr/bin/otool", "-L", str(V48_HDR_SRC)], text=True)
    need("QuartzCore" not in deps and "OpenGL" not in deps, f"Unexpected link dependency:\n{deps}")
    log("local v4.8 dylib verified OK (SHA + codesign + install_name + zero QuartzCore/OpenGL deps)")


def preflight():
    verify_local_v48()
    for p in (LIVE_HDR, SYS_BACKUP_DIR.parent):
        need(p.exists() and p.resolve() == p and p.stat().st_uid == 0, f"Unsafe path/ownership: {p}")
    cur = sha(LIVE_HDR.read_bytes())
    if cur == V47_HDR_SHA:
        verify_codesign(LIVE_HDR)
        log("preflight OK: live system is clean v4.7 (ready for v4.8 apply)")
        return "v4.7"
    if cur == V48_HDR_SHA:
        verify_codesign(LIVE_HDR)
        log("preflight OK: live system already has v4.8 installed (ready for rollback if needed)")
        return "v4.8"
    raise RuntimeError(f"Unexpected live libv9hdr10sync.dylib SHA: {cur}")


def apply():
    need(os.getuid() == 0, "Must run apply as root (sudo)")
    state = preflight()
    need(state == "v4.7", "Live system is not on v4.7; aborting apply")
    need(not SYS_BACKUP_DIR.exists() and not SYS_BACKUP_DIR.is_symlink(), f"Backup dir exists: {SYS_BACKUP_DIR}")

    SYS_BACKUP_DIR.mkdir(mode=0o700)
    try:
        data = read_checked(V48_HDR_SRC, V48_HDR_SHA)
        write_new_file(SYS_BACKUP_HDR, data, 0o755)
        os.chown(SYS_BACKUP_HDR, 0, 0)
        verify_dylib(SYS_BACKUP_HDR, V48_HDR_SHA)
        need(
            SYS_BACKUP_HDR.stat().st_dev == LIVE_HDR.stat().st_dev,
            "Staging dir must reside on same APFS volume as /Library/GPUBundles",
        )
        swap_atomic(LIVE_HDR, SYS_BACKUP_HDR)
        os.sync()
        try:
            verify_dylib(LIVE_HDR, V48_HDR_SHA)
            verify_dylib(SYS_BACKUP_HDR, V47_HDR_SHA)
        except BaseException:
            swap_atomic(LIVE_HDR, SYS_BACKUP_HDR)
            os.sync()
            raise
    except BaseException:
        if SYS_BACKUP_DIR.exists() and sha(LIVE_HDR.read_bytes()) == V47_HDR_SHA:
            shutil.rmtree(SYS_BACKUP_DIR, ignore_errors=True)
        raise

    log("APPLIED libv9hdr10sync.dylib v4.8 atomically. v4.7 backup retained at", SYS_BACKUP_HDR)
    log("Quit and relaunch Codex / Chromium apps to pick up v4.8 (no system reboot required).")


def rollback():
    need(os.getuid() == 0, "Must run rollback as root (sudo)")
    state = preflight()
    need(state == "v4.8", "Live system is not on v4.8; nothing to roll back")
    need(SYS_BACKUP_HDR.is_file() and not SYS_BACKUP_HDR.is_symlink(), f"Missing backup: {SYS_BACKUP_HDR}")
    verify_dylib(SYS_BACKUP_HDR, V47_HDR_SHA)
    swap_atomic(LIVE_HDR, SYS_BACKUP_HDR)
    os.sync()
    try:
        verify_dylib(LIVE_HDR, V47_HDR_SHA)
    except BaseException:
        swap_atomic(LIVE_HDR, SYS_BACKUP_HDR)
        os.sync()
        raise
    shutil.rmtree(SYS_BACKUP_DIR)
    log("ROLLED BACK libv9hdr10sync.dylib to v4.7 byte-for-byte. Backup dir cleaned.")


def simulate():
    verify_local_v48()
    verify_dylib(V47_HDR_REF, V47_HDR_SHA)
    with tempfile.TemporaryDirectory(prefix="sim_hdr10_v48_") as td_str:
        td = Path(td_str)
        sim_live = td / "live/libv9hdr10sync.dylib"
        sim_bak = td / "bak/libv9hdr10sync.dylib"
        sim_live.parent.mkdir(parents=True)
        sim_bak.parent.mkdir(mode=0o700)

        shutil.copyfile(V47_HDR_REF, sim_live)
        sim_live.chmod(0o755)
        verify_dylib(sim_live, V47_HDR_SHA)

        write_new_file(sim_bak, read_checked(V48_HDR_SRC, V48_HDR_SHA), 0o755)
        verify_dylib(sim_bak, V48_HDR_SHA)

        swap_atomic(sim_live, sim_bak)
        verify_dylib(sim_live, V48_HDR_SHA)
        verify_dylib(sim_bak, V47_HDR_SHA)

        swap_atomic(sim_live, sim_bak)
        verify_dylib(sim_live, V47_HDR_SHA)
        verify_dylib(sim_bak, V48_HDR_SHA)
        log("SIMULATION PASSED (v4.7 -> v4.8 atomic swap + full rollback verified byte-for-byte)")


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
        print("Usage: deploy_hdr10_v48.py [simulate|preflight|apply|rollback]", file=sys.stderr)
        sys.exit(2)
