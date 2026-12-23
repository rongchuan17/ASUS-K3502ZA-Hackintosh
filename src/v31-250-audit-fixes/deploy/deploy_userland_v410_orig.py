#!/usr/bin/env python3
"""Atomic, rollback-safe installer & rollback script for v4.10 RenderBox/loginwindow userland pair:
  - /Library/GPUBundles/V9AV1/libv9hdr10sync.dylib     (v4.9 -> v4.10)
  - /Library/GPUBundles/V9AV1/libv9av1_autoload.dylib  (v6   -> v6.1)
  - Backup dir: /Library/Application Support/K3502ZA-RenderBoxSync-v410-20261220/

Uses APFS atomic renamex_np (RENAME_SWAP) with automatic fail-safe reversal on any mismatch.

Hot kill-switches (no rollback needed):
  - RenderBox sync only:               touch /tmp/v9renderbox-sync-disable    (~2.15s)
  - loginwindow hdr10sync autoload:    touch /tmp/v9hdr10-loginwindow-disable (next loginwindow launch)
  - CGIOSurfaceContext / QuartzCore:   touch /tmp/v9cgiosurf-sync-disable     (~2.15s)

Usage:
  python3 deploy_userland_v410.py simulate   # Offline dry-run swap + rollback
  python3 deploy_userland_v410.py preflight  # Read-only verification of local + live files
  sudo python3 deploy_userland_v410.py apply
  sudo python3 deploy_userland_v410.py rollback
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
USER_DIR = DEP_DIR.parent
WS_DIR = USER_DIR.parent.parent

LIVE_HDR = Path("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib")
LIVE_AUTO = Path("/Library/GPUBundles/V9AV1/libv9av1_autoload.dylib")
SYS_BACKUP_DIR = Path("/Library/Application Support/K3502ZA-RenderBoxSync-v410-20261220")
SYS_BACKUP_HDR = SYS_BACKUP_DIR / LIVE_HDR.name
SYS_BACKUP_AUTO = SYS_BACKUP_DIR / LIVE_AUTO.name

CAND_HDR = (USER_DIR / "build/libv9hdr10sync.dylib").resolve()
CAND_AUTO = (USER_DIR / "build/libv9av1_autoload.dylib").resolve()
REF_HDR = (WS_DIR / "01-当前已验证基线/系统安装文件/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib").resolve()
REF_AUTO = (WS_DIR / "01-当前已验证基线/系统安装文件/Library/GPUBundles/V9AV1/libv9av1_autoload.dylib").resolve()

V49_HDR_SHA = "7dd21d9d642e52912122bbe5fc2a85bf85f0ce20ae58264e05714dc8e6f09f2e"
V410_HDR_SHA = "105eaad5c6a173ef65bd0f2e99bea5827bbec0f4582b7058d04275bfc427120c"
V6_AUTO_SHA = "39cad4a567cfc7ba46b67d312bd809d057c232d238e8d118324764dd186bf165"
V61_AUTO_SHA = "50dbcbcb3da0663d48b0362d2ec054ff26ff156f158ad87ee0007a1a5c461713"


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
    sp.run(["/usr/bin/codesign", "--verify", "--strict", str(Path(path).resolve())], check=True)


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
    if fn(os.fsencode(a), os.fsencode(b), 2):
        raise OSError(ctypes.get_errno(), f"renamex_np RENAME_SWAP failed: {a} <-> {b}")
    log("exchanged", a, "<->", b)


def verify_local_candidates():
    verify_dylib(CAND_HDR, V410_HDR_SHA)
    verify_dylib(CAND_AUTO, V61_AUTO_SHA)
    out_h = sp.check_output(["/usr/bin/otool", "-D", str(CAND_HDR)], text=True)
    need("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib" in out_h, f"Bad hdr install_name: {out_h}")
    deps_h = sp.check_output(["/usr/bin/otool", "-L", str(CAND_HDR)], text=True)
    need("QuartzCore" not in deps_h and "OpenGL" not in deps_h and "CoreGraphics" not in deps_h,
         f"Unexpected hdr dep:\n{deps_h}")
    out_a = sp.check_output(["/usr/bin/otool", "-D", str(CAND_AUTO)], text=True)
    need("/Library/GPUBundles/V9AV1/libv9av1_autoload.dylib" in out_a, f"Bad auto install_name: {out_a}")
    deps_a = sp.check_output(["/usr/bin/otool", "-L", str(CAND_AUTO)], text=True)
    need(deps_a.count("\t") == 2 and "libSystem.B.dylib" in deps_a, f"Unexpected auto deps:\n{deps_a}")
    log("local v4.10 hdr10sync + v6.1 autoload verified OK (SHA + codesign + install_name + minimal deps)")


def preflight():
    verify_local_candidates()
    for p in (LIVE_HDR, LIVE_AUTO, SYS_BACKUP_DIR.parent):
        need(p.exists() and p.resolve() == p and p.stat().st_uid == 0, f"Unsafe path/ownership: {p}")
    cur_h = sha(LIVE_HDR.read_bytes())
    cur_a = sha(LIVE_AUTO.read_bytes())
    if cur_h == V49_HDR_SHA and cur_a == V6_AUTO_SHA:
        verify_codesign(LIVE_HDR)
        verify_codesign(LIVE_AUTO)
        log("preflight OK: live system is clean v29 baseline (hdr10sync v4.9 + autoload v6); ready for apply")
        return "v29"
    if cur_h == V410_HDR_SHA and cur_a == V61_AUTO_SHA:
        verify_codesign(LIVE_HDR)
        verify_codesign(LIVE_AUTO)
        log("preflight OK: live system already has v4.10 + v6.1 installed; ready for rollback if needed")
        return "v410"
    raise RuntimeError(f"Unexpected live hashes: hdr={cur_h}, auto={cur_a}")


def apply():
    need(os.getuid() == 0, "Must run apply as root (sudo)")
    state = preflight()
    need(state == "v29", "Live system is not on v29 baseline; aborting apply")
    need(not SYS_BACKUP_DIR.exists() and not SYS_BACKUP_DIR.is_symlink(), f"Backup dir exists: {SYS_BACKUP_DIR}")

    SYS_BACKUP_DIR.mkdir(mode=0o700)
    swapped_hdr = False
    swapped_auto = False
    try:
        write_new_file(SYS_BACKUP_HDR, read_checked(CAND_HDR, V410_HDR_SHA), 0o755)
        os.chown(SYS_BACKUP_HDR, 0, 0)
        verify_dylib(SYS_BACKUP_HDR, V410_HDR_SHA)

        write_new_file(SYS_BACKUP_AUTO, read_checked(CAND_AUTO, V61_AUTO_SHA), 0o755)
        os.chown(SYS_BACKUP_AUTO, 0, 0)
        verify_dylib(SYS_BACKUP_AUTO, V61_AUTO_SHA)

        need(SYS_BACKUP_HDR.stat().st_dev == LIVE_HDR.stat().st_dev, "Must be on same APFS volume")
        swap_atomic(LIVE_HDR, SYS_BACKUP_HDR)
        swapped_hdr = True
        swap_atomic(LIVE_AUTO, SYS_BACKUP_AUTO)
        swapped_auto = True
        os.sync()

        verify_dylib(LIVE_HDR, V410_HDR_SHA)
        verify_dylib(SYS_BACKUP_HDR, V49_HDR_SHA)
        verify_dylib(LIVE_AUTO, V61_AUTO_SHA)
        verify_dylib(SYS_BACKUP_AUTO, V6_AUTO_SHA)
    except BaseException:
        if swapped_auto:
            swap_atomic(LIVE_AUTO, SYS_BACKUP_AUTO)
        if swapped_hdr:
            swap_atomic(LIVE_HDR, SYS_BACKUP_HDR)
        os.sync()
        if SYS_BACKUP_DIR.exists() and sha(LIVE_HDR.read_bytes()) == V49_HDR_SHA and sha(LIVE_AUTO.read_bytes()) == V6_AUTO_SHA:
            shutil.rmtree(SYS_BACKUP_DIR, ignore_errors=True)
        raise

    log("APPLIED libv9hdr10sync v4.10 + libv9av1_autoload v6.1 atomically.")
    log("Exact v29 backups retained at", SYS_BACKUP_DIR)


def rollback():
    need(os.getuid() == 0, "Must run rollback as root (sudo)")
    state = preflight()
    need(state == "v410", "Live system is not on v4.10 + v6.1; nothing to roll back")
    for p, expected in ((SYS_BACKUP_HDR, V49_HDR_SHA), (SYS_BACKUP_AUTO, V6_AUTO_SHA)):
        need(p.is_file() and not p.is_symlink(), f"Missing backup: {p}")
        verify_dylib(p, expected)
    swap_atomic(LIVE_AUTO, SYS_BACKUP_AUTO)
    swap_atomic(LIVE_HDR, SYS_BACKUP_HDR)
    os.sync()
    try:
        verify_dylib(LIVE_HDR, V49_HDR_SHA)
        verify_dylib(LIVE_AUTO, V6_AUTO_SHA)
    except BaseException:
        swap_atomic(LIVE_HDR, SYS_BACKUP_HDR)
        swap_atomic(LIVE_AUTO, SYS_BACKUP_AUTO)
        os.sync()
        raise
    shutil.rmtree(SYS_BACKUP_DIR)
    log("ROLLED BACK libv9hdr10sync (v4.9) + libv9av1_autoload (v6) byte-for-byte. Backup dir cleaned.")


def simulate():
    verify_local_candidates()
    verify_dylib(REF_HDR, V49_HDR_SHA)
    verify_dylib(REF_AUTO, V6_AUTO_SHA)
    with tempfile.TemporaryDirectory(prefix="sim_v410_") as td_str:
        td = Path(td_str)
        sim_live = td / "live"
        sim_bak = td / "bak"
        sim_live.mkdir(parents=True)
        sim_bak.mkdir(mode=0o700)

        lh, la = sim_live / LIVE_HDR.name, sim_live / LIVE_AUTO.name
        bh, ba = sim_bak / LIVE_HDR.name, sim_bak / LIVE_AUTO.name
        shutil.copyfile(REF_HDR, lh); lh.chmod(0o755)
        shutil.copyfile(REF_AUTO, la); la.chmod(0o755)
        verify_dylib(lh, V49_HDR_SHA); verify_dylib(la, V6_AUTO_SHA)

        write_new_file(bh, read_checked(CAND_HDR, V410_HDR_SHA), 0o755)
        write_new_file(ba, read_checked(CAND_AUTO, V61_AUTO_SHA), 0o755)
        verify_dylib(bh, V410_HDR_SHA); verify_dylib(ba, V61_AUTO_SHA)

        swap_atomic(lh, bh); swap_atomic(la, ba)
        verify_dylib(lh, V410_HDR_SHA); verify_dylib(bh, V49_HDR_SHA)
        verify_dylib(la, V61_AUTO_SHA); verify_dylib(ba, V6_AUTO_SHA)

        swap_atomic(la, ba); swap_atomic(lh, bh)
        verify_dylib(lh, V49_HDR_SHA); verify_dylib(bh, V410_HDR_SHA)
        verify_dylib(la, V6_AUTO_SHA); verify_dylib(ba, V61_AUTO_SHA)
        log("SIMULATION PASSED (v4.9+v6 <-> v4.10+v6.1 atomic swap + full rollback verified byte-for-byte)")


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
        print("Usage: deploy_userland_v410.py [simulate|preflight|apply|rollback]", file=sys.stderr)
        sys.exit(2)
