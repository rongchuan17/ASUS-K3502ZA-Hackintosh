#!/usr/bin/env python3
"""Atomic deploy / rollback / preflight / status tool for 239 XeOpenCL CVMS plugin.

Target path (required by AppleIntelTGLGraphicsGLDriver::initCvms):
  /Library/GPUBundles/XeOpenCL/libCLVMIGCPlugin.dylib

Zero existing files in /Library/GPUBundles/ or /System/ are modified.
"""

import argparse
import ctypes
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SRC_DYLIB = BASE_DIR / "build" / "libCLVMIGCPlugin.dylib"
STATE_FILE = BASE_DIR / "deploy" / "rollback_state.json"

TARGET_DIR = Path("/Library/GPUBundles/XeOpenCL")
TARGET_DYLIB = TARGET_DIR / "libCLVMIGCPlugin.dylib"
CODESIGN_ID = "com.k3502za.xeopencl.libCLVMIGCPlugin"

REQUIRED_DEPS = [
    Path("/Library/GPUBundles/AppleIntelTGLGraphicsGLDriver.bundle/Contents/MacOS/AppleIntelTGLGraphicsGLDriver"),
    Path("/Library/GPUBundles/AppleIntelGraphicsShared.bundle/Contents/MacOS/libigc.dylib"),
    Path("/System/Library/Frameworks/OpenCL.framework/Versions/A/Libraries/libCLVMIGCPlugin.dylib"),
    Path("/System/Library/Frameworks/OpenCL.framework/Resources/runtime.cligc64.bc"),
]

REQUIRED_EXPORTS = {
    "_cvmsPluginServiceInitialize",
    "_cvmsPluginServiceTerminate",
    "_cvmsPluginElementBuild",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_trust(path: Path) -> int:
    """Return 0 if GPUSupport's gpu_bundle_is_path_trusted accepts path."""
    lib = ctypes.CDLL("/System/Library/PrivateFrameworks/GPUSupport.framework/Versions/A/Libraries/libGPUSupportMercury.dylib")
    fn = lib.gpu_bundle_is_path_trusted
    fn.argtypes = [ctypes.c_char_p]
    fn.restype = ctypes.c_int
    return int(fn(str(path).encode("utf-8")))


def check_exports(dylib: Path) -> set:
    out = subprocess.check_output(["nm", "-gU", str(dylib)], text=True)
    syms = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] == "T":
            syms.add(parts[2])
    return syms


def check_install_name(dylib: Path) -> str:
    out = subprocess.check_output(["otool", "-D", str(dylib)], text=True)
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return lines[1] if len(lines) >= 2 else ""


def cmd_preflight() -> int:
    ok = True
    print("=== 239 XeOpenCL Preflight ===")
    if not SRC_DYLIB.is_file():
        print(f"FAIL: missing built plugin: {SRC_DYLIB}")
        return 1
    src_sha = sha256_file(SRC_DYLIB)
    src_sz = SRC_DYLIB.stat().st_size
    print(f"OK  : source dylib = {SRC_DYLIB} ({src_sz} bytes, sha256={src_sha})")

    inst_name = check_install_name(SRC_DYLIB)
    if inst_name != str(TARGET_DYLIB):
        print(f"FAIL: install_name mismatch: got {inst_name!r}, expected {str(TARGET_DYLIB)!r}")
        ok = False
    else:
        print(f"OK  : install_name = {inst_name}")

    exports = check_exports(SRC_DYLIB)
    missing_syms = REQUIRED_EXPORTS - exports
    if missing_syms:
        print(f"FAIL: missing required exports: {sorted(missing_syms)}")
        ok = False
    else:
        print(f"OK  : required exports present ({', '.join(sorted(REQUIRED_EXPORTS))})")

    for dep in REQUIRED_DEPS:
        if dep.is_file():
            print(f"OK  : dependency exists: {dep}")
        else:
            print(f"FAIL: missing runtime dependency: {dep}")
            ok = False

    trust_rc = check_trust(TARGET_DYLIB)
    if trust_rc == 0:
        print(f"OK  : gpu_bundle_is_path_trusted({TARGET_DYLIB}) == 0")
    else:
        print(f"FAIL: gpu_bundle_is_path_trusted({TARGET_DYLIB}) == {trust_rc}")
        ok = False

    if TARGET_DYLIB.exists():
        print(f"INFO: target already exists: {TARGET_DYLIB} (sha256={sha256_file(TARGET_DYLIB)})")
    else:
        print(f"INFO: target does not exist yet (clean new install): {TARGET_DYLIB}")

    print("PREFLIGHT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def cmd_simulate() -> int:
    if cmd_preflight() != 0:
        return 1
    print("\n=== 239 XeOpenCL Simulate (Staging Dry-Run) ===")
    with tempfile.TemporaryDirectory(prefix="xe_opencl_sim_", dir=str(BASE_DIR / "deploy")) as td:
        sim_dir = Path(td) / "XeOpenCL"
        sim_dir.mkdir(mode=0o755)
        tmp_dst = sim_dir / ".libCLVMIGCPlugin.dylib.tmp"
        final_dst = sim_dir / "libCLVMIGCPlugin.dylib"
        shutil.copy2(SRC_DYLIB, tmp_dst)
        os.chmod(tmp_dst, 0o755)
        os.replace(tmp_dst, final_dst)
        assert final_dst.is_file()
        assert sha256_file(final_dst) == sha256_file(SRC_DYLIB)
        assert (final_dst.stat().st_mode & 0o777) == 0o755
        print(f"OK  : atomic staging + sha256 match verified in temp dir (zero system changes)")
    print("SIMULATE: PASS")
    return 0


def restart_cvms_daemon() -> None:
    """Refresh on-demand CVMServer + CVMCompiler so stale in-memory error cache entries are cleared."""
    subprocess.run(["pkill", "-x", "CVMCompiler"], check=False)
    res = subprocess.run(
        ["launchctl", "kickstart", "-k", "system/com.apple.cvmsServ"],
        capture_output=True,
        text=True,
    )
    if res.returncode == 0:
        print("OK  : refreshed system/com.apple.cvmsServ (cleared stale in-memory CVMS cache)")
    else:
        print(f"WARN: launchctl kickstart system/com.apple.cvmsServ rc={res.returncode}: {res.stderr.strip()}")


def cmd_flush_cvms() -> int:
    if os.geteuid() != 0:
        print("FAIL: flush-cvms requires root privileges (run with sudo).", file=sys.stderr)
        return 1
    print("=== 239 XeOpenCL Flush CVMServer Cache ===")
    restart_cvms_daemon()
    print("FLUSH-CVMS: PASS")
    return 0


def cmd_apply() -> int:
    if os.geteuid() != 0:
        print("FAIL: apply requires root privileges (run with sudo).", file=sys.stderr)
        return 1
    if cmd_preflight() != 0:
        return 1

    print("\n=== 239 XeOpenCL Apply ===")
    prev_state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.is_file() else None
    dir_preexisted = prev_state["dir_preexisted"] if prev_state else TARGET_DIR.exists()
    dylib_preexisted = prev_state["dylib_preexisted"] if prev_state else TARGET_DYLIB.exists()
    backup_path = Path(prev_state["backup_path"]) if (prev_state and prev_state.get("backup_path")) else None

    if not prev_state and dylib_preexisted:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_dir = BASE_DIR / "deploy" / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"libCLVMIGCPlugin.dylib.bak.{ts}"
        shutil.copy2(TARGET_DYLIB, backup_path)
        print(f"INFO: backed up existing dylib to {backup_path}")

    TARGET_DIR.mkdir(mode=0o755, exist_ok=True)
    os.chown(TARGET_DIR, 0, 0)
    os.chmod(TARGET_DIR, 0o755)

    tmp_dst = TARGET_DIR / ".libCLVMIGCPlugin.dylib.tmp"
    shutil.copy2(SRC_DYLIB, tmp_dst)
    os.chown(tmp_dst, 0, 0)
    os.chmod(tmp_dst, 0o755)

    # Ad-hoc sign with explicit identifier so SecCodeCopySigningInformation returns a clean CDHash
    subprocess.run(
        ["codesign", "--force", "--sign", "-", "--identifier", CODESIGN_ID, str(tmp_dst)],
        check=True,
    )
    subprocess.run(
        ["codesign", "--verify", "--strict", "--verbose=2", str(tmp_dst)],
        check=True,
    )
    os.chown(tmp_dst, 0, 0)
    os.chmod(tmp_dst, 0o755)

    os.replace(tmp_dst, TARGET_DYLIB)

    installed_sha = sha256_file(TARGET_DYLIB)
    trust_rc = check_trust(TARGET_DYLIB)
    if trust_rc != 0:
        print(f"FAIL: post-install gpu_bundle_is_path_trusted returned {trust_rc}", file=sys.stderr)
        return 1

    st = TARGET_DYLIB.stat()
    if st.st_uid != 0 or st.st_gid != 0 or (stat.S_IMODE(st.st_mode) & 0o022) != 0:
        print(f"FAIL: unexpected ownership/permissions: uid={st.st_uid} gid={st.st_gid} mode={oct(st.st_mode)}", file=sys.stderr)
        return 1

    state = {
        "applied_utc": datetime.now(timezone.utc).isoformat(),
        "source_dylib": str(SRC_DYLIB),
        "source_sha256_presign": sha256_file(SRC_DYLIB),
        "target_dylib": str(TARGET_DYLIB),
        "installed_sha256": installed_sha,
        "codesign_id": CODESIGN_ID,
        "dir_preexisted": dir_preexisted,
        "dylib_preexisted": dylib_preexisted,
        "backup_path": str(backup_path) if backup_path else None,
    }
    STATE_FILE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    restart_cvms_daemon()
    print(f"OK  : installed {TARGET_DYLIB}")
    print(f"OK  : installed sha256 = {installed_sha}")
    print(f"OK  : owner=0:0 mode={oct(stat.S_IMODE(st.st_mode))} gpu_bundle_is_path_trusted=0")
    print(f"OK  : rollback state saved to {STATE_FILE}")
    print("APPLY: PASS")
    return 0


def cmd_rollback() -> int:
    if os.geteuid() != 0:
        print("FAIL: rollback requires root privileges (run with sudo).", file=sys.stderr)
        return 1
    print("=== 239 XeOpenCL Rollback ===")
    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.is_file() else {}
    backup_path = Path(state["backup_path"]) if state.get("backup_path") else None

    if backup_path and backup_path.is_file():
        tmp_dst = TARGET_DIR / ".libCLVMIGCPlugin.dylib.restore"
        shutil.copy2(backup_path, tmp_dst)
        os.chown(tmp_dst, 0, 0)
        os.chmod(tmp_dst, 0o755)
        os.replace(tmp_dst, TARGET_DYLIB)
        print(f"OK  : restored previous dylib from {backup_path}")
    else:
        if TARGET_DYLIB.exists():
            TARGET_DYLIB.unlink()
            print(f"OK  : removed {TARGET_DYLIB}")
        else:
            print(f"INFO: {TARGET_DYLIB} already absent")
        if TARGET_DIR.exists() and not state.get("dir_preexisted", False):
            try:
                TARGET_DIR.rmdir()
                print(f"OK  : removed empty directory {TARGET_DIR}")
            except OSError as exc:
                print(f"INFO: kept {TARGET_DIR} ({exc})")

    restart_cvms_daemon()
    print("ROLLBACK: PASS")
    return 0


def cmd_status() -> int:
    print("=== 239 XeOpenCL Status ===")
    if not TARGET_DYLIB.exists():
        print(f"STATE: NOT INSTALLED ({TARGET_DYLIB} absent)")
        return 0
    st = TARGET_DYLIB.stat()
    print(f"STATE: INSTALLED ({TARGET_DYLIB})")
    print(f"  size   : {st.st_size} bytes")
    print(f"  owner  : {st.st_uid}:{st.st_gid}")
    print(f"  mode   : {oct(stat.S_IMODE(st.st_mode))}")
    print(f"  sha256 : {sha256_file(TARGET_DYLIB)}")
    print(f"  trust  : gpu_bundle_is_path_trusted == {check_trust(TARGET_DYLIB)}")
    res = subprocess.run(["codesign", "-dvv", str(TARGET_DYLIB)], capture_output=True, text=True)
    if res.returncode == 0:
        for line in res.stderr.splitlines():
            if any(k in line for k in ("Identifier=", "Signature=", "CDHash=", "Authority=")):
                print(f"  sign   : {line}")
    else:
        print(f"  sign   : codesign check unavailable ({res.stderr.strip()})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Deploy / rollback 239 XeOpenCL CVMS plugin")
    ap.add_argument("action", choices=["preflight", "simulate", "apply", "rollback", "flush-cvms", "status"])
    args = ap.parse_args()
    return {
        "preflight": cmd_preflight,
        "simulate": cmd_simulate,
        "apply": cmd_apply,
        "rollback": cmd_rollback,
        "flush-cvms": cmd_flush_cvms,
        "status": cmd_status,
    }[args.action]()


if __name__ == "__main__":
    sys.exit(main())
