#!/usr/bin/env python3
"""Journaled, crash-recoverable atomic installer & rollback for K3502ZA v31 independent-audit fixes (all 9 userland items).

Targets:
  1. /Library/GPUBundles/V9AV1/libv9hdr10sync.dylib             (v4.11 -> v4.12)
  2. /Library/GPUBundles/V9AV1/libv9av1_autoload.dylib          (v6.2  -> v6.3)
  3. /Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib            (v4.45 -> v4.46)
  4. /Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle  (libxedrv v30 -> v31-audit)
  5. /Library/GPUBundles/XeOpenCL/libCLVMIGCPlugin.dylib        (O1+OCL-M3; refreshes com.apple.cvmsServ)
  6. /Library/GPUBundles/V9AV1/libv9h264enc.dylib               (V1+VCS-M1)
  7. /Library/GPUBundles/V9AV1/libv9hevcenc.dylib               (V1+HEVC-M1+VCS-M1)
  8. /Library/GPUBundles/V9AV1/libixdec_10bit.dylib             (IXD-H1/H2/H3/M2)
  9. /Library/GPUBundles/V9AV1/libv9vulkan_av1.dylib            (VK-M1+AVP-M1+VP9-M1)

Backup dir: /Library/Application Support/K3502ZA-V31AuditFix-20261221/
Preserves /Library/Application Support/K3502ZA-V30AuditFix-20261220/ untouched.
Uses APFS atomic renamex_np (RENAME_SWAP) + fsynced journal.json; never leaves mixed state on error.

Usage:
  python3 install_v31_auditfix_userland.py simulate
  python3 install_v31_auditfix_userland.py preflight
  sudo python3 install_v31_auditfix_userland.py apply
  sudo python3 install_v31_auditfix_userland.py rollback
  sudo python3 install_v31_auditfix_userland.py recover --target old|new
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import shutil
import stat
import subprocess as sp
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List

DEP_DIR = Path(__file__).resolve().parent
D252_DIR = DEP_DIR.parent
STAGE_DIR = D252_DIR / "stage"
BACKUP_DIR = Path("/Library/Application Support/K3502ZA-V31AuditFix-20261221")


@dataclass(frozen=True)
class ItemSpec:
    key: str
    is_bundle: bool
    live: Path
    staged: Path
    old_hash: str   # file sha256 or bundle tree digest (live v31)
    new_hash: str   # file sha256 or bundle tree digest (new v31-auditfix)
    old_xe_sha: str = ""
    new_xe_sha: str = ""


ITEMS: List[ItemSpec] = [
    ItemSpec(
        key="libv9hdr10sync.dylib",
        is_bundle=False,
        live=Path("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib"),
        staged=STAGE_DIR / "libv9hdr10sync.dylib",
        old_hash="ca08fdb5b04c53e2018d9362f4d8b34a782a1e3db9b1a7c1f4a39a6f0474d958",
        new_hash="96c4402e1675755b184b0985fcec3f63b82f139a9572dc7e79a23338aa3f8cba",
    ),
    ItemSpec(
        key="libv9av1_autoload.dylib",
        is_bundle=False,
        live=Path("/Library/GPUBundles/V9AV1/libv9av1_autoload.dylib"),
        staged=STAGE_DIR / "libv9av1_autoload.dylib",
        old_hash="36ea10c9961fb0bdec91b23444a22728313a0cdd4ea37c8007d57084cf63eee2",
        new_hash="6fdbd04ff0a89ccd7fdff3b6b62cd258061bd6ff3c46c73598e831931af749b7",
    ),
    ItemSpec(
        key="libv9mtlinitfix.dylib",
        is_bundle=False,
        live=Path("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib"),
        staged=STAGE_DIR / "libv9mtlinitfix.dylib",
        old_hash="301bcfb2e00ce3f1d2578949786a5319872022dbbf7b94d77929f5b73155550a",
        new_hash="e3ace02ac1a68ca861c7cc971adc8ee275387084d57522ca05718d3e349de6bb",
    ),
    ItemSpec(
        key="AppleIntelTGLGraphicsMTLDriver.bundle",
        is_bundle=True,
        live=Path("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle"),
        staged=STAGE_DIR / "AppleIntelTGLGraphicsMTLDriver.bundle",
        old_hash="d19f5fcbc3c202336ff20a9c66c1c24d8cc50856e470ee18e24ce007771fb1e8",
        new_hash="af0b55646d58fdb1fc9aa29868bfa553433e5342f1bf8e65b3b88672c5127d2f",
        old_xe_sha="656e98674671554144d21dfa505babd92782d7d35d8cd93926e0331d577d79ac",
        new_xe_sha="da98c5eff3057f2fcbae0c33dce4742e1b290fc84baf8e27a8065edc976d69b9",
    ),
    ItemSpec(
        key="libCLVMIGCPlugin.dylib",
        is_bundle=False,
        live=Path("/Library/GPUBundles/XeOpenCL/libCLVMIGCPlugin.dylib"),
        staged=STAGE_DIR / "libCLVMIGCPlugin.dylib",
        old_hash="f3fd6d1ac5654a526d8193a369abec0ba5bb1c15d9004021f93e8e81e6979a01",
        new_hash="30c5a261def441b00b14ce229068608abf54aabbc2e72827abd637eabb72df48",
    ),
    ItemSpec(
        key="libv9h264enc.dylib",
        is_bundle=False,
        live=Path("/Library/GPUBundles/V9AV1/libv9h264enc.dylib"),
        staged=STAGE_DIR / "libv9h264enc.dylib",
        old_hash="c48c7f6ab8337c6f16911eb830a36296289219d4eebfa68cababf4f8ea9f1e8a",
        new_hash="5039bfe83384e8392624987114737ee7fd3db9884ad2b998426658f17425fe58",
    ),
    ItemSpec(
        key="libv9hevcenc.dylib",
        is_bundle=False,
        live=Path("/Library/GPUBundles/V9AV1/libv9hevcenc.dylib"),
        staged=STAGE_DIR / "libv9hevcenc.dylib",
        old_hash="7463d2ccf1ced41a48c62e368a930fa37bf07f0bea9173522f407652d723a186",
        new_hash="c305d8628764dd3c75555d15204b80ddc59ddc98788771297ceb374253c7a10e",
    ),
    ItemSpec(
        key="libixdec_10bit.dylib",
        is_bundle=False,
        live=Path("/Library/GPUBundles/V9AV1/libixdec_10bit.dylib"),
        staged=STAGE_DIR / "libixdec_10bit.dylib",
        old_hash="29116404d7dd6921c9cb6e5387517f299f9acd0e359e594be07874610f3f47cc",
        new_hash="45ac876da3cf30c1a2ab17fccd6d9e239b2c7a6aa9df117a04f5fde91a3a8cb7",
    ),
    ItemSpec(
        key="libv9vulkan_av1.dylib",
        is_bundle=False,
        live=Path("/Library/GPUBundles/V9AV1/libv9vulkan_av1.dylib"),
        staged=STAGE_DIR / "libv9vulkan_av1.dylib",
        old_hash="cc80f3eb802aff2b161ec24bf8dc936297628029cf7af57effb6674a4c3645c0",
        new_hash="c1efb90e4a62631f28462cc28532fc6db8fad009b63e8ab30321ba3c67fdfadb",
    ),
]


def need(cond: bool, msg: str) -> None:
    if not cond:
        raise RuntimeError(msg)


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha_file(p: Path) -> str:
    return sha_bytes(p.read_bytes())


def copy_tree_clean(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for root, _, files in os.walk(src):
        rel = Path(root).relative_to(src)
        cur = dst / rel
        cur.mkdir(parents=True, exist_ok=True)
        for fn in files:
            sf = Path(root) / fn
            df = cur / fn
            need(not sf.is_symlink(), f"Unexpected symlink in bundle: {sf}")
            shutil.copyfile(sf, df)
            df.chmod(stat.S_IMODE(sf.stat().st_mode))


def chown_tree(root_path: Path, uid: int, gid: int) -> None:
    os.chown(root_path, uid, gid)
    for root, dirs, files in os.walk(root_path):
        for name in dirs + files:
            os.chown(Path(root) / name, uid, gid)


def bundle_digest(path: Path) -> str:
    need(path.is_dir() and not path.is_symlink(), f"Not a real dir: {path}")
    r = {}
    for f in sorted(path.rglob("*")):
        need(not f.is_symlink(), f"Unexpected symlink: {f}")
        if f.is_file():
            r[str(f.relative_to(path))] = sha_file(f)
    return sha_bytes(json.dumps(r, sort_keys=True).encode())


def item_hash(path: Path, is_bundle: bool) -> str:
    return bundle_digest(path) if is_bundle else sha_file(path)


def verify_codesign_ascii(path: Path, deep: bool = False) -> None:
    """Verify codesign strictly; copy to /private/tmp ASCII path if path has non-ASCII chars."""
    s = str(path.resolve())
    args = ["/usr/bin/codesign", "--verify", "--strict"] + (["--deep"] if deep else [])
    if s.isascii():
        sp.run(args + [s], check=True)
        return
    with tempfile.TemporaryDirectory(prefix="cs_ver_", dir="/private/tmp") as td:
        t = Path(td) / path.name
        if deep or path.is_dir():
            copy_tree_clean(path, t)
        else:
            shutil.copyfile(path, t)
            t.chmod(0o755)
        sp.run(args + [str(t)], check=True)


def verify_item(item: ItemSpec, path: Path, expected: str, check_sign: bool = True) -> None:
    got = item_hash(path, item.is_bundle)
    need(got == expected, f"Hash mismatch for {item.key} at {path}: got {got}, expected {expected}")
    if item.is_bundle:
        xe_exp = item.old_xe_sha if expected == item.old_hash else item.new_xe_sha
        xe_got = sha_file(path / "Contents/MacOS/libxedrv.dylib")
        need(xe_got == xe_exp, f"libxedrv mismatch at {path}: got {xe_got}, expected {xe_exp}")
    if check_sign:
        verify_codesign_ascii(path, deep=item.is_bundle)


def write_new_file(path: Path, data: bytes, mode: int = 0o755) -> None:
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    path.chmod(mode)
    need(path.read_bytes() == data, f"Readback mismatch: {path}")


def write_journal(path: Path, payload: dict) -> None:
    payload = dict(payload)
    payload["ts_utc"] = datetime.now(timezone.utc).isoformat()
    tmp = path.with_suffix(".tmp")
    raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode()
    with tmp.open("wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    tmp.chmod(0o600)
    os.replace(tmp, path)


def real_swap_atomic(a: Path, b: Path) -> None:
    fn = ctypes.CDLL(None, use_errno=True).renamex_np
    if fn(os.fsencode(a), os.fsencode(b), 2):  # RENAME_SWAP = 2
        raise OSError(ctypes.get_errno(), f"renamex_np RENAME_SWAP failed: {a} <-> {b}")
    print("exchanged", a, "<->", b, flush=True)


def check_opencl_trust(path: Path) -> int:
    lib = ctypes.CDLL("/System/Library/PrivateFrameworks/GPUSupport.framework/Versions/A/Libraries/libGPUSupportMercury.dylib")
    fn = lib.gpu_bundle_is_path_trusted
    fn.argtypes = [ctypes.c_char_p]
    fn.restype = ctypes.c_int
    return int(fn(str(path).encode("utf-8")))


def restart_cvms_daemon() -> None:
    sp.run(["/usr/bin/pkill", "-x", "CVMCompiler"], check=False)
    res = sp.run(["/bin/launchctl", "kickstart", "-k", "system/com.apple.cvmsServ"], capture_output=True, text=True)
    if res.returncode == 0:
        print("OK  : refreshed system/com.apple.cvmsServ", flush=True)
    else:
        print(f"WARN: launchctl kickstart cvmsServ rc={res.returncode}: {res.stderr.strip()}", flush=True)


def inspect_all(live_map: Dict[str, Path], backup_dir: Path) -> dict:
    states = {}
    bak_states = {}
    for it in ITEMS:
        lp = live_map[it.key]
        lh = item_hash(lp, it.is_bundle)
        if lh == it.old_hash:
            states[it.key] = "old"
        elif lh == it.new_hash:
            states[it.key] = "new"
        else:
            states[it.key] = f"unknown({lh[:12]})"
        bp = backup_dir / it.key
        if bp.exists():
            bh = item_hash(bp, it.is_bundle)
            if bh == it.old_hash:
                bak_states[it.key] = "old"
            elif bh == it.new_hash:
                bak_states[it.key] = "new"
            else:
                bak_states[it.key] = f"unknown({bh[:12]})"
        else:
            bak_states[it.key] = "absent"
    jpath = backup_dir / "journal.json"
    journal = json.loads(jpath.read_text()) if jpath.is_file() else None
    vals = set(states.values())
    if vals == {"old"}:
        overall = "all_old"
    elif vals == {"new"}:
        overall = "all_new"
    elif any(v.startswith("unknown(") for v in vals):
        overall = "unknown"
    else:
        overall = "mixed"
    return {"overall": overall, "live": states, "backup": bak_states, "journal": journal}


def stage_into_backup(backup_dir: Path, live_map: Dict[str, Path], chown_root: bool, check_sign: bool) -> None:
    need(not backup_dir.exists() and not backup_dir.is_symlink(), f"Backup dir exists: {backup_dir}")
    backup_dir.mkdir(mode=0o700)
    try:
        for it in ITEMS:
            bp = backup_dir / it.key
            if it.is_bundle:
                copy_tree_clean(it.staged, bp)
                if chown_root:
                    chown_tree(bp, 0, 0)
            else:
                write_new_file(bp, it.staged.read_bytes(), 0o755)
                if chown_root:
                    os.chown(bp, 0, 0)
            verify_item(it, bp, it.new_hash, check_sign=check_sign)
            need(bp.stat().st_dev == live_map[it.key].stat().st_dev,
                 f"Cross-volume backup not allowed for {it.key}")
    except BaseException:
        shutil.rmtree(backup_dir, ignore_errors=True)
        raise


def recover_all(
    live_map: Dict[str, Path],
    backup_dir: Path,
    target: str,
    swap_fn: Callable[[Path, Path], None] = real_swap_atomic,
    check_sign: bool = True,
    require_root: bool = True,
    cleanup_if_old: bool = False,
    refresh_cvms: bool = True,
) -> dict:
    need(target in ("old", "new"), f"Invalid target: {target}")
    if require_root:
        need(os.geteuid() == 0, "Must run recover as root")
    st = inspect_all(live_map, backup_dir)
    need(st["overall"] != "unknown", f"Unknown live state: {st['live']}")
    jpath = backup_dir / "journal.json"
    for it in ITEMS:
        need(not st["backup"][it.key].startswith("unknown(") and st["backup"][it.key] != "absent",
             f"Backup missing/unknown for {it.key}: {st['backup'][it.key]}")
        if st["live"][it.key] != target:
            need(st["backup"][it.key] == target,
                 f"Cannot recover {it.key} to {target}: live={st['live'][it.key]} bak={st['backup'][it.key]}")
            swap_fn(live_map[it.key], backup_dir / it.key)
            write_journal(jpath, {"op": "recover", "target": target, "swapped": it.key})
    os.sync()
    other = "new" if target == "old" else "old"
    for it in ITEMS:
        verify_item(it, live_map[it.key], it.old_hash if target == "old" else it.new_hash, check_sign=check_sign)
        verify_item(it, backup_dir / it.key, it.old_hash if other == "old" else it.new_hash, check_sign=check_sign)
    write_journal(jpath, {"op": "recover", "target": target, "phase": "verified"})
    if refresh_cvms:
        restart_cvms_daemon()
    final = inspect_all(live_map, backup_dir)
    if cleanup_if_old and target == "old" and backup_dir.exists():
        shutil.rmtree(backup_dir)
    return final


def apply_all(
    live_map: Dict[str, Path],
    backup_dir: Path,
    swap_fn: Callable[[Path, Path], None] = real_swap_atomic,
    check_sign: bool = True,
    require_root: bool = True,
    chown_root: bool = True,
    refresh_cvms: bool = True,
) -> dict:
    if require_root:
        need(os.geteuid() == 0, "Must run apply as root")
    for it in ITEMS:
        verify_item(it, it.staged, it.new_hash, check_sign=check_sign)
        lp = live_map[it.key]
        need(lp.exists() and lp.resolve() == lp, f"Unsafe live path: {lp}")
        if require_root:
            need(lp.stat().st_uid == 0, f"Unexpected owner on {lp}")
    st = inspect_all(live_map, backup_dir)
    need(st["overall"] == "all_old", f"Live state is not clean v31 baseline: {st['overall']} {st['live']}")

    stage_into_backup(backup_dir, live_map, chown_root=chown_root, check_sign=check_sign)
    jpath = backup_dir / "journal.json"
    try:
        write_journal(jpath, {"op": "apply", "phase": "staged", "count": len(ITEMS)})
        for idx, it in enumerate(ITEMS, 1):
            swap_fn(live_map[it.key], backup_dir / it.key)
            write_journal(jpath, {"op": "apply", "phase": f"swapped_{idx}", "last": it.key})
        os.sync()
        for it in ITEMS:
            verify_item(it, live_map[it.key], it.new_hash, check_sign=check_sign)
            verify_item(it, backup_dir / it.key, it.old_hash, check_sign=check_sign)
        if refresh_cvms:
            cl_path = live_map["libCLVMIGCPlugin.dylib"]
            trust_rc = check_opencl_trust(cl_path)
            need(trust_rc == 0, f"gpu_bundle_is_path_trusted returned {trust_rc}")
            restart_cvms_daemon()
        write_journal(jpath, {"op": "apply", "phase": "verified", "count": len(ITEMS)})
        return inspect_all(live_map, backup_dir)
    except BaseException:
        recover_all(
            live_map, backup_dir, target="old", swap_fn=real_swap_atomic,
            check_sign=check_sign, require_root=False, cleanup_if_old=True,
            refresh_cvms=refresh_cvms,
        )
        raise


def rollback_all(
    live_map: Dict[str, Path],
    backup_dir: Path,
    swap_fn: Callable[[Path, Path], None] = real_swap_atomic,
    check_sign: bool = True,
    require_root: bool = True,
    refresh_cvms: bool = True,
) -> dict:
    if require_root:
        need(os.geteuid() == 0, "Must run rollback as root")
    st = inspect_all(live_map, backup_dir)
    need(st["overall"] in ("all_new", "mixed"), f"Nothing to roll back: {st['overall']} {st['live']}")
    jpath = backup_dir / "journal.json"
    write_journal(jpath, {"op": "rollback", "phase": "started"})
    try:
        for idx, it in enumerate(reversed(ITEMS), 1):
            if st["live"][it.key] != "old":
                need(st["backup"][it.key] == "old", f"Missing old backup for {it.key}")
                swap_fn(live_map[it.key], backup_dir / it.key)
                write_journal(jpath, {"op": "rollback", "phase": f"swapped_{idx}", "last": it.key})
        os.sync()
        for it in ITEMS:
            verify_item(it, live_map[it.key], it.old_hash, check_sign=check_sign)
            verify_item(it, backup_dir / it.key, it.new_hash, check_sign=check_sign)
    except BaseException:
        recover_all(
            live_map, backup_dir, target="old", swap_fn=real_swap_atomic,
            check_sign=check_sign, require_root=False, cleanup_if_old=False,
            refresh_cvms=refresh_cvms,
        )
        raise
    if refresh_cvms:
        restart_cvms_daemon()
    final = inspect_all(live_map, backup_dir)
    shutil.rmtree(backup_dir)
    return final


def make_sim_env(td: Path):
    td = td.resolve()
    live_root = td / "live"
    bak = td / "bak"
    live_map: Dict[str, Path] = {}
    for it in ITEMS:
        dst = live_root / it.key
        dst.parent.mkdir(parents=True, exist_ok=True)
        if it.is_bundle:
            copy_tree_clean(it.live, dst)
        else:
            shutil.copyfile(it.live, dst)
            dst.chmod(0o755)
        live_map[it.key] = dst
    return live_map, bak


def simulate() -> None:
    for it in ITEMS:
        verify_item(it, it.staged, it.new_hash, check_sign=True)
        verify_item(it, it.live, it.old_hash, check_sign=True)

    # 1. Clean apply + rollback across all 9 items
    with tempfile.TemporaryDirectory(prefix="sim252_clean_") as td:
        lm, bak = make_sim_env(Path(td))
        st1 = apply_all(lm, bak, require_root=False, chown_root=False, refresh_cvms=False)
        need(st1["overall"] == "all_new", f"bad apply: {st1}")
        st2 = rollback_all(lm, bak, require_root=False, refresh_cvms=False)
        need(st2["overall"] == "all_old" and not bak.exists(), f"bad rollback: {st2}")
    print("PASS [1_clean_apply_rollback]: 9/9 items old -> new -> old byte-for-byte")

    # 2. Fault injection on swap #5 during apply -> auto-reverts all to old
    with tempfile.TemporaryDirectory(prefix="sim252_appfail_") as td:
        lm, bak = make_sim_env(Path(td))
        cnt = [0]
        def fail5(a: Path, b: Path) -> None:
            cnt[0] += 1
            if cnt[0] == 5:
                raise OSError(5, "injected EIO on swap #5")
            real_swap_atomic(a, b)
        raised = False
        try:
            apply_all(lm, bak, swap_fn=fail5, require_root=False, chown_root=False, refresh_cvms=False)
        except OSError:
            raised = True
        need(raised, "Expected injected OSError")
        st = inspect_all(lm, bak)
        need(st["overall"] == "all_old" and not bak.exists(), f"dirty state after apply fault: {st}")
    print("PASS [2_apply_swap5_fault_autorevert]: clean all_old, backup cleaned")

    # 3. Mixed crash state with NO journal -> recover new & old
    with tempfile.TemporaryDirectory(prefix="sim252_mixed_") as td:
        lm, bak = make_sim_env(Path(td))
        apply_all(lm, bak, require_root=False, chown_root=False, refresh_cvms=False)
        real_swap_atomic(lm["libv9mtlinitfix.dylib"], bak / "libv9mtlinitfix.dylib")
        real_swap_atomic(lm["libv9vulkan_av1.dylib"], bak / "libv9vulkan_av1.dylib")
        (bak / "journal.json").unlink()
        mid = inspect_all(lm, bak)
        need(mid["overall"] == "mixed", f"expected mixed: {mid}")
        rn = recover_all(lm, bak, target="new", require_root=False, refresh_cvms=False)
        need(rn["overall"] == "all_new", f"recover new failed: {rn}")
        real_swap_atomic(lm["libixdec_10bit.dylib"], bak / "libixdec_10bit.dylib")
        ro = recover_all(lm, bak, target="old", require_root=False, cleanup_if_old=True, refresh_cvms=False)
        need(ro["overall"] == "all_old" and not bak.exists(), f"recover old failed: {ro}")
    print("PASS [3_mixed_crash_no_journal_recover]: mixed -> all_new and mixed -> all_old")

    # 4. Unknown hash rejected cleanly
    with tempfile.TemporaryDirectory(prefix="sim252_unk_") as td:
        lm, bak = make_sim_env(Path(td))
        lm["libv9vulkan_av1.dylib"].write_bytes(b"bad")
        raised = False
        try:
            apply_all(lm, bak, check_sign=False, require_root=False, chown_root=False, refresh_cvms=False)
        except RuntimeError:
            raised = True
        need(raised and not bak.exists(), "should reject unknown hash")
    print("PASS [4_unknown_hash_rejected]: aborted cleanly with no backup left")
    print("ALL 9-ITEM USERLAND SIMULATION TESTS PASSED (4/4)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["simulate", "preflight", "apply", "rollback", "recover"])
    ap.add_argument("--target", choices=["old", "new"], default="old")
    args = ap.parse_args()
    live_map = {it.key: it.live for it in ITEMS}

    if args.action == "simulate":
        simulate()
        return 0
    if args.action == "preflight":
        for it in ITEMS:
            verify_item(it, it.staged, it.new_hash, check_sign=True)
        print("OpenCL path trust:", check_opencl_trust(live_map["libCLVMIGCPlugin.dylib"]))
        print(json.dumps(inspect_all(live_map, BACKUP_DIR), indent=2, ensure_ascii=False))
        return 0
    if args.action == "apply":
        res = apply_all(live_map, BACKUP_DIR)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        print("APPLIED all 9 v31-audit-fix userland items. Backup retained at:", BACKUP_DIR)
        return 0
    if args.action == "rollback":
        res = rollback_all(live_map, BACKUP_DIR)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        print("ROLLED BACK all 9 items to exact v31 baseline. Backup dir cleaned.")
        return 0
    if args.action == "recover":
        res = recover_all(live_map, BACKUP_DIR, target=args.target)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
