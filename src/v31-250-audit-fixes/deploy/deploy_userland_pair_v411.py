#!/usr/bin/env python3
"""Journaled, crash-recoverable atomic pair installer/rollback script (fixes R1).

Fixes both R1 defects from Audit 247:
  1. Immutable rollback reference defaults to 01-当前已验证基线/回退/Userland-v29/
     (never points at upgraded 01-当前已验证基线/系统安装文件/).
  2. Treats (libv9hdr10sync.dylib, libv9av1_autoload.dylib) as a journaled pair state machine:
     recognizes all 4 known hash combinations (old+old, new+new, old+new, new+old),
     writes an fsynced journal before each renamex_np(RENAME_SWAP), automatically reverses
     partial swaps on error, and provides `recover --target old|new` for any interrupted
     mixed state (with or without journal.json).

Never touches live system files in `simulate` mode.
Usage:
  python3 deploy_userland_pair_v411.py simulate
  python3 deploy_userland_pair_v411.py preflight
  sudo python3 deploy_userland_pair_v411.py apply
  sudo python3 deploy_userland_pair_v411.py rollback
  sudo python3 deploy_userland_pair_v411.py recover --target old|new
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import shutil
import subprocess as sp
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

DEP_DIR = Path(__file__).resolve().parent
WORK_DIR = DEP_DIR.parent
WS_DIR = WORK_DIR.parent

V29_HDR_SHA = "7dd21d9d642e52912122bbe5fc2a85bf85f0ce20ae58264e05714dc8e6f09f2e"
V29_AUTO_SHA = "39cad4a567cfc7ba46b67d312bd809d057c232d238e8d118324764dd186bf165"
V410_HDR_SHA = "105eaad5c6a173ef65bd0f2e99bea5827bbec0f4582b7058d04275bfc427120c"
V61_AUTO_SHA = "50dbcbcb3da0663d48b0362d2ec054ff26ff156f158ad87ee0007a1a5c461713"

HDR_NAME = "libv9hdr10sync.dylib"
AUTO_NAME = "libv9av1_autoload.dylib"


@dataclass(frozen=True)
class PairSpec:
    old_hdr_sha: str
    old_auto_sha: str
    new_hdr_sha: str
    new_auto_sha: str
    old_hdr_ref: Path
    old_auto_ref: Path
    new_hdr_cand: Path
    new_auto_cand: Path
    live_hdr: Path
    live_auto: Path
    backup_dir: Path

    @property
    def bak_hdr(self) -> Path:
        return self.backup_dir / HDR_NAME

    @property
    def bak_auto(self) -> Path:
        return self.backup_dir / AUTO_NAME

    @property
    def journal_path(self) -> Path:
        return self.backup_dir / "journal.json"


def need(cond: bool, msg: str) -> None:
    if not cond:
        raise RuntimeError(msg)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def read_checked(path: Path, expected_sha: str) -> bytes:
    data = path.read_bytes()
    got = sha256_bytes(data)
    need(got == expected_sha, f"SHA mismatch for {path}: got {got}, expected {expected_sha}")
    return data


def verify_codesign(path: Path) -> None:
    sp.run(["/usr/bin/codesign", "--verify", "--strict", str(path.resolve())], check=True)


def verify_dylib(path: Path, expected_sha: str, check_sign: bool = True) -> None:
    read_checked(path, expected_sha)
    if check_sign:
        verify_codesign(path)


def write_new_file(path: Path, data: bytes, mode: int = 0o755) -> None:
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    path.chmod(mode)
    need(path.read_bytes() == data, f"Readback mismatch: {path}")


def write_journal(path: Path, payload: dict) -> None:
    tmp = path.with_suffix(".tmp")
    encoded = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode()
    with tmp.open("wb") as f:
        f.write(encoded)
        f.flush()
        os.fsync(f.fileno())
    tmp.chmod(0o600)
    os.replace(tmp, path)


def real_swap_atomic(a: Path, b: Path) -> None:
    fn = ctypes.CDLL(None, use_errno=True).renamex_np
    if fn(os.fsencode(a), os.fsencode(b), 2):
        raise OSError(ctypes.get_errno(), f"renamex_np RENAME_SWAP failed: {a} <-> {b}")


def classify_pair(hdr_sha: str, auto_sha: str, spec: PairSpec) -> str:
    h_old = (hdr_sha == spec.old_hdr_sha)
    h_new = (hdr_sha == spec.new_hdr_sha)
    a_old = (auto_sha == spec.old_auto_sha)
    a_new = (auto_sha == spec.new_auto_sha)
    if h_old and a_old:
        return "old+old"
    if h_new and a_new:
        return "new+new"
    if h_old and a_new:
        return "old+new"
    if h_new and a_old:
        return "new+old"
    return f"unknown(hdr={hdr_sha[:12]},auto={auto_sha[:12]})"


def default_v29_v30_spec() -> PairSpec:
    return PairSpec(
        old_hdr_sha=V29_HDR_SHA,
        old_auto_sha=V29_AUTO_SHA,
        new_hdr_sha=V410_HDR_SHA,
        new_auto_sha=V61_AUTO_SHA,
        old_hdr_ref=(WS_DIR / "01-当前已验证基线/回退/Userland-v29" / HDR_NAME).resolve(),
        old_auto_ref=(WS_DIR / "01-当前已验证基线/回退/Userland-v29" / AUTO_NAME).resolve(),
        new_hdr_cand=(WS_DIR / "246-恢复GVA硬解与锁屏时钟RenderBox同步-20261220/userland/build" / HDR_NAME).resolve(),
        new_auto_cand=(WS_DIR / "246-恢复GVA硬解与锁屏时钟RenderBox同步-20261220/userland/build" / AUTO_NAME).resolve(),
        live_hdr=Path("/Library/GPUBundles/V9AV1") / HDR_NAME,
        live_auto=Path("/Library/GPUBundles/V9AV1") / AUTO_NAME,
        backup_dir=Path("/Library/Application Support/K3502ZA-RenderBoxSync-v410-20261220"),
    )


def inspect_state(spec: PairSpec) -> dict:
    live_h = sha256_file(spec.live_hdr)
    live_a = sha256_file(spec.live_auto)
    live_cls = classify_pair(live_h, live_a, spec)
    bak_cls: Optional[str] = None
    bak_h = bak_a = None
    if spec.bak_hdr.is_file() and spec.bak_auto.is_file():
        bak_h = sha256_file(spec.bak_hdr)
        bak_a = sha256_file(spec.bak_auto)
        bak_cls = classify_pair(bak_h, bak_a, spec)
    journal = None
    if spec.journal_path.is_file():
        journal = json.loads(spec.journal_path.read_text())
    return {
        "live": live_cls,
        "backup": bak_cls,
        "live_hdr_sha": live_h,
        "live_auto_sha": live_a,
        "backup_hdr_sha": bak_h,
        "backup_auto_sha": bak_a,
        "journal": journal,
    }


def apply_pair(
    spec: PairSpec,
    swap_fn: Callable[[Path, Path], None] = real_swap_atomic,
    check_sign: bool = True,
    require_root: bool = True,
    chown_root: bool = True,
) -> dict:
    if require_root:
        need(os.getuid() == 0, "Must run apply as root (sudo)")
    verify_dylib(spec.new_hdr_cand, spec.new_hdr_sha, check_sign)
    verify_dylib(spec.new_auto_cand, spec.new_auto_sha, check_sign)
    st = inspect_state(spec)
    need(st["live"] == "old+old", f"Cannot apply from live state {st['live']}")
    need(not spec.backup_dir.exists() and not spec.backup_dir.is_symlink(), f"Backup dir exists: {spec.backup_dir}")

    spec.backup_dir.mkdir(mode=0o700)
    try:
        write_new_file(spec.bak_hdr, read_checked(spec.new_hdr_cand, spec.new_hdr_sha), 0o755)
        write_new_file(spec.bak_auto, read_checked(spec.new_auto_cand, spec.new_auto_sha), 0o755)
        if chown_root:
            os.chown(spec.bak_hdr, 0, 0)
            os.chown(spec.bak_auto, 0, 0)
        verify_dylib(spec.bak_hdr, spec.new_hdr_sha, check_sign)
        verify_dylib(spec.bak_auto, spec.new_auto_sha, check_sign)
        need(spec.bak_hdr.stat().st_dev == spec.live_hdr.stat().st_dev, "Backup and live must share APFS volume")

        write_journal(spec.journal_path, {"op": "apply", "phase": "staged"})
        swap_fn(spec.live_hdr, spec.bak_hdr)
        write_journal(spec.journal_path, {"op": "apply", "phase": "hdr_swapped"})
        swap_fn(spec.live_auto, spec.bak_auto)
        write_journal(spec.journal_path, {"op": "apply", "phase": "auto_swapped"})
        os.sync()

        verify_dylib(spec.live_hdr, spec.new_hdr_sha, check_sign)
        verify_dylib(spec.live_auto, spec.new_auto_sha, check_sign)
        verify_dylib(spec.bak_hdr, spec.old_hdr_sha, check_sign)
        verify_dylib(spec.bak_auto, spec.old_auto_sha, check_sign)
        write_journal(spec.journal_path, {"op": "apply", "phase": "verified"})
        return inspect_state(spec)
    except BaseException:
        # Automatic recovery back to clean old+old using real_swap_atomic (never fault-injected).
        recover_pair(spec, target="old", swap_fn=real_swap_atomic, check_sign=check_sign,
                     require_root=False, cleanup_if_old=True)
        raise


def recover_pair(
    spec: PairSpec,
    target: str,
    swap_fn: Callable[[Path, Path], None] = real_swap_atomic,
    check_sign: bool = True,
    require_root: bool = True,
    cleanup_if_old: bool = False,
) -> dict:
    """Reconciles ANY of the 4 known states (including mixed old+new / new+old) to clean `target`."""
    need(target in ("old", "new"), f"Invalid target: {target}")
    if require_root:
        need(os.getuid() == 0, "Must run recover as root (sudo)")
    st = inspect_state(spec)
    need(not st["live"].startswith("unknown("), f"Unrecognized live state: {st['live']}")
    need(st["backup"] is not None and not st["backup"].startswith("unknown("),
         f"Backup missing or unrecognized: {st['backup']}")

    want_hdr = spec.old_hdr_sha if target == "old" else spec.new_hdr_sha
    want_auto = spec.old_auto_sha if target == "old" else spec.new_auto_sha

    if st["live_hdr_sha"] != want_hdr:
        need(st["backup_hdr_sha"] == want_hdr,
             f"Cannot recover HDR to {target}: live={st['live_hdr_sha'][:12]} bak={st['backup_hdr_sha'][:12]}")
        swap_fn(spec.live_hdr, spec.bak_hdr)
        write_journal(spec.journal_path, {"op": "recover", "target": target, "phase": "hdr_reconciled"})

    if st["live_auto_sha"] != want_auto:
        need(st["backup_auto_sha"] == want_auto,
             f"Cannot recover AUTO to {target}: live={st['live_auto_sha'][:12]} bak={st['backup_auto_sha'][:12]}")
        swap_fn(spec.live_auto, spec.bak_auto)
        write_journal(spec.journal_path, {"op": "recover", "target": target, "phase": "auto_reconciled"})

    os.sync()
    verify_dylib(spec.live_hdr, want_hdr, check_sign)
    verify_dylib(spec.live_auto, want_auto, check_sign)
    other_hdr = spec.new_hdr_sha if target == "old" else spec.old_hdr_sha
    other_auto = spec.new_auto_sha if target == "old" else spec.old_auto_sha
    verify_dylib(spec.bak_hdr, other_hdr, check_sign)
    verify_dylib(spec.bak_auto, other_auto, check_sign)
    write_journal(spec.journal_path, {"op": "recover", "target": target, "phase": "verified"})

    final_state = inspect_state(spec)
    if cleanup_if_old and target == "old" and spec.backup_dir.exists():
        shutil.rmtree(spec.backup_dir)
    return final_state


def rollback_pair(
    spec: PairSpec,
    swap_fn: Callable[[Path, Path], None] = real_swap_atomic,
    check_sign: bool = True,
    require_root: bool = True,
) -> dict:
    if require_root:
        need(os.getuid() == 0, "Must run rollback as root (sudo)")
    st = inspect_state(spec)
    need(st["live"] in ("new+new", "old+new", "new+old"), f"Cannot rollback from live state {st['live']}")
    need(st["backup"] is not None and not st["backup"].startswith("unknown("),
         f"Backup missing or unrecognized: {st['backup']}")
    write_journal(spec.journal_path, {"op": "rollback", "phase": "started"})
    try:
        # Swap auto then hdr (reverse order of apply) so any partial state is tracked cleanly.
        if st["live_auto_sha"] != spec.old_auto_sha:
            need(st["backup_auto_sha"] == spec.old_auto_sha, "Backup AUTO hash does not match old baseline")
            swap_fn(spec.live_auto, spec.bak_auto)
            write_journal(spec.journal_path, {"op": "rollback", "phase": "auto_swapped"})
        if st["live_hdr_sha"] != spec.old_hdr_sha:
            need(st["backup_hdr_sha"] == spec.old_hdr_sha, "Backup HDR hash does not match old baseline")
            swap_fn(spec.live_hdr, spec.bak_hdr)
            write_journal(spec.journal_path, {"op": "rollback", "phase": "hdr_swapped"})
        os.sync()
        verify_dylib(spec.live_hdr, spec.old_hdr_sha, check_sign)
        verify_dylib(spec.live_auto, spec.old_auto_sha, check_sign)
        verify_dylib(spec.bak_hdr, spec.new_hdr_sha, check_sign)
        verify_dylib(spec.bak_auto, spec.new_auto_sha, check_sign)
    except BaseException:
        # Do NOT leave a mixed pair behind; keep backup dir until cleanly reconciled.
        recover_pair(spec, target="old", swap_fn=real_swap_atomic, check_sign=check_sign,
                     require_root=False, cleanup_if_old=False)
        raise
    final_state = inspect_state(spec)
    shutil.rmtree(spec.backup_dir)
    return final_state


def _make_sim_spec(td: Path, base: PairSpec) -> PairSpec:
    live = td / "live"
    bak = td / "bak"
    live.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(base.old_hdr_ref, live / HDR_NAME)
    (live / HDR_NAME).chmod(0o755)
    shutil.copyfile(base.old_auto_ref, live / AUTO_NAME)
    (live / AUTO_NAME).chmod(0o755)
    return PairSpec(
        old_hdr_sha=base.old_hdr_sha,
        old_auto_sha=base.old_auto_sha,
        new_hdr_sha=base.new_hdr_sha,
        new_auto_sha=base.new_auto_sha,
        old_hdr_ref=base.old_hdr_ref,
        old_auto_ref=base.old_auto_ref,
        new_hdr_cand=base.new_hdr_cand,
        new_auto_cand=base.new_auto_cand,
        live_hdr=live / HDR_NAME,
        live_auto=live / AUTO_NAME,
        backup_dir=bak,
    )


def simulate(base: PairSpec) -> None:
    # Verify immutable rollback refs (NOT upgraded 01/系统安装文件/).
    verify_dylib(base.old_hdr_ref, base.old_hdr_sha, True)
    verify_dylib(base.old_auto_ref, base.old_auto_sha, True)
    verify_dylib(base.new_hdr_cand, base.new_hdr_sha, True)
    verify_dylib(base.new_auto_cand, base.new_auto_sha, True)

    # 1. Clean apply + clean rollback
    with tempfile.TemporaryDirectory(prefix="sim_r1_clean_") as td:
        sp1 = _make_sim_spec(Path(td), base)
        st = apply_pair(sp1, check_sign=True, require_root=False, chown_root=False)
        need(st["live"] == "new+new" and st["backup"] == "old+old", f"Bad after apply: {st}")
        st2 = rollback_pair(sp1, check_sign=True, require_root=False)
        need(st2["live"] == "old+old" and not sp1.backup_dir.exists(), f"Bad after rollback: {st2}")
    print("PASS [1_clean_apply_rollback]: old+old -> new+new -> old+old")

    # 2. Fault injection: apply swap #2 fails -> auto-reverts to clean old+old
    with tempfile.TemporaryDirectory(prefix="sim_r1_appfail2_") as td:
        sp2 = _make_sim_spec(Path(td), base)
        calls = [0]

        def fail_on_second(a: Path, b: Path) -> None:
            calls[0] += 1
            if calls[0] == 2:
                raise OSError(5, "injected EIO on swap #2")
            real_swap_atomic(a, b)

        raised = False
        try:
            apply_pair(sp2, swap_fn=fail_on_second, check_sign=True, require_root=False, chown_root=False)
        except OSError:
            raised = True
        need(raised, "Expected injected OSError")
        st = inspect_state(sp2)
        need(st["live"] == "old+old" and not sp2.backup_dir.exists(), f"Left dirty state: {st}")
    print("PASS [2_apply_swap2_fault_autorevert]: clean old+old, backup cleaned")

    # 3. Fault injection: rollback swap #2 fails -> auto-recovers clean old+old
    with tempfile.TemporaryDirectory(prefix="sim_r1_rbfail2_") as td:
        sp3 = _make_sim_spec(Path(td), base)
        apply_pair(sp3, check_sign=True, require_root=False, chown_root=False)
        calls = [0]

        def fail_on_rb2(a: Path, b: Path) -> None:
            calls[0] += 1
            if calls[0] == 2:
                raise OSError(5, "injected EIO on rollback swap #2")
            real_swap_atomic(a, b)

        raised = False
        try:
            rollback_pair(sp3, swap_fn=fail_on_rb2, check_sign=True, require_root=False)
        except OSError:
            raised = True
        need(raised, "Expected injected OSError on rollback")
        st = inspect_state(sp3)
        need(st["live"] == "old+old" and st["backup"] == "new+new", f"Bad post-fault rollback: {st}")
    print("PASS [3_rollback_swap2_fault_reconciled]: live=old+old backup=new+new (zero mixed state)")

    # 4. Crash leaving mixed state (live=new+old, backup=old+new) WITH NO journal -> recover old & new
    with tempfile.TemporaryDirectory(prefix="sim_r1_mixed_noj_") as td:
        sp4 = _make_sim_spec(Path(td), base)
        apply_pair(sp4, check_sign=True, require_root=False, chown_root=False)
        # Simulate crash right after swapping auto only during rollback, and delete journal.
        real_swap_atomic(sp4.live_auto, sp4.bak_auto)
        sp4.journal_path.unlink()
        mid = inspect_state(sp4)
        need(mid["live"] == "new+old" and mid["backup"] == "old+new", f"Setup failed: {mid}")
        rec_old = recover_pair(sp4, target="old", check_sign=True, require_root=False, cleanup_if_old=False)
        need(rec_old["live"] == "old+old" and rec_old["backup"] == "new+new", f"Recover old failed: {rec_old}")
        # Also test recovering from old+new -> new+new!
        real_swap_atomic(sp4.live_auto, sp4.bak_auto)
        mid2 = inspect_state(sp4)
        need(mid2["live"] == "old+new" and mid2["backup"] == "new+old", f"Setup 2 failed: {mid2}")
        rec_new = recover_pair(sp4, target="new", check_sign=True, require_root=False, cleanup_if_old=False)
        need(rec_new["live"] == "new+new" and rec_new["backup"] == "old+old", f"Recover new failed: {rec_new}")
    print("PASS [4_crash_mixed_states_no_journal]: new+old -> old+old and old+new -> new+new")

    # 5. Unknown hash rejected without touching files
    with tempfile.TemporaryDirectory(prefix="sim_r1_unknown_") as td:
        sp5 = _make_sim_spec(Path(td), base)
        (sp5.live_hdr).write_bytes(b"corrupt")
        raised = False
        try:
            apply_pair(sp5, check_sign=False, require_root=False, chown_root=False)
        except RuntimeError:
            raised = True
        need(raised and not sp5.backup_dir.exists(), "Unknown hash should abort cleanly")
    print("PASS [5_unknown_hash_rejected]: aborted without mutation")

    print("ALL R1 DEPLOY/ROLLBACK SIMULATION TESTS PASSED (5/5)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["simulate", "preflight", "apply", "rollback", "recover"])
    ap.add_argument("--target", choices=["old", "new"], default="old")
    args = ap.parse_args()
    spec = default_v29_v30_spec()

    if args.action == "simulate":
        simulate(spec)
        return 0
    if args.action == "preflight":
        verify_dylib(spec.old_hdr_ref, spec.old_hdr_sha, True)
        verify_dylib(spec.old_auto_ref, spec.old_auto_sha, True)
        verify_dylib(spec.new_hdr_cand, spec.new_hdr_sha, True)
        verify_dylib(spec.new_auto_cand, spec.new_auto_sha, True)
        print(json.dumps(inspect_state(spec), indent=2, ensure_ascii=False))
        return 0
    if args.action == "apply":
        print(json.dumps(apply_pair(spec), indent=2, ensure_ascii=False))
        return 0
    if args.action == "rollback":
        print(json.dumps(rollback_pair(spec), indent=2, ensure_ascii=False))
        return 0
    if args.action == "recover":
        print(json.dumps(recover_pair(spec, target=args.target), indent=2, ensure_ascii=False))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
