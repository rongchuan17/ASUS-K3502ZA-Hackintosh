#!/usr/bin/env python3
"""Separate hash integrity, signature validity, and compatibility exceptions (fixes A1).

Fixes A1 defects in 01-当前已验证基线/工具/verify_files.py:
  1. Stages non-ASCII (CJK) source paths onto a clean ASCII temp directory before invoking
     `codesign --verify --strict --deep`, eliminating silent signature skips on archive paths.
  2. Verifies ALL Mach-O dylibs and top-level .bundle packages (not just V9AV1 / XeOpenCL).
  3. Explicitly records known compatibility exceptions (e.g. AppleIntelGraphicsShared.bundle:
     obsolete resource envelope / custom omit rules) separately from strict passes and failures.
  4. Emits distinct JSON sections for hash integrity, signature verification, compatibility
     exceptions, and explicitly marks hardware/fault-injection coverage as out-of-scope.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple

D = Path(__file__).resolve().parent
WS = D.parent.parent
BASELINE = WS / "01-当前已验证基线"
BASE = BASELINE / "系统安装文件/Library/GPUBundles"
XE = WS / "07-增量诊断/20261208-1352-灾备闭环-xebundle归档与体检复原清理升级"
GPU_JSON = BASELINE / "工具/gpu-files.json"

# Documented upstream compatibility exceptions (retained unmodified; verified by SHA-256).
SIGNATURE_EXCEPTIONS: Dict[str, str] = {
    "AppleIntelGraphicsShared.bundle": "resource envelope is obsolete (custom omit rules)",
}


def is_ascii_path(p: Path) -> bool:
    try:
        str(p).encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def verify_codesign_strict(path: Path, deep: bool = False) -> Tuple[str, str]:
    cmd = ["/usr/bin/codesign", "--verify", "--strict"]
    if deep:
        cmd.append("--deep")
    cmd.append(str(path))
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode == 0:
        return ("valid", "")
    return ("invalid", (p.stderr or p.stdout).strip())


def verify_signature_with_ascii_staging(path: Path, deep: bool, stage_root: Path) -> Tuple[str, str, bool]:
    """Returns (status, detail, used_ascii_staging)."""
    if is_ascii_path(path):
        st, detail = verify_codesign_strict(path, deep=deep)
        return (st, detail, False)
    dst = stage_root / path.name
    if dst.exists():
        if dst.is_dir():
            shutil.rmtree(dst)
        else:
            dst.unlink()
    if path.is_dir():
        shutil.copytree(path, dst, symlinks=True)
    else:
        shutil.copy2(path, dst)
    st, detail = verify_codesign_strict(dst, deep=deep)
    return (st, detail, True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["source", "live"])
    ap.add_argument("--skip-signatures", action="store_true")
    args = ap.parse_args()

    files: Dict[str, str] = json.loads(GPU_JSON.read_text())
    for line in (XE / "xe_bundle_SHA256SUMS.txt").read_text().splitlines():
        if not line.strip():
            continue
        h, rel = line.split(maxsplit=1)
        files[rel] = h

    hash_failures: Dict[str, str] = {}
    bundles_to_check: Dict[str, Path] = {}
    dylibs_to_check: Dict[str, Path] = {}

    for rel, expected in sorted(files.items()):
        parts = Path(rel).parts
        if parts[0] == "xe.bundle":
            p = (XE if args.mode == "source" else Path("/System/Library/Caches")) / rel
        elif args.mode == "source":
            p = BASE / rel
        else:
            p = Path("/Library/GPUBundles") / rel

        try:
            got = hashlib.sha256(p.read_bytes()).hexdigest()
        except OSError as exc:
            hash_failures[rel] = str(exc)
            continue
        if got != expected:
            hash_failures[rel] = f"SHA-256 mismatch (got {got[:12]} expected {expected[:12]})"

        if parts[0].endswith(".bundle"):
            bpath = (XE if parts[0] == "xe.bundle" else (BASE if args.mode == "source" else Path("/Library/GPUBundles"))) / parts[0]
            bundles_to_check[parts[0]] = bpath
        elif parts[-1].endswith(".dylib"):
            dylibs_to_check[rel] = p

    sig_valid: List[str] = []
    sig_exceptions: Dict[str, dict] = {}
    sig_failures: Dict[str, dict] = {}
    ascii_staged_count = 0

    if not args.skip_signatures:
        with tempfile.TemporaryDirectory(prefix="k3502za_sig_ascii_", dir="/private/tmp") as td:
            stage_root = Path(td)
            for name, bpath in sorted(bundles_to_check.items()):
                status, detail, staged = verify_signature_with_ascii_staging(bpath, deep=True, stage_root=stage_root)
                if staged:
                    ascii_staged_count += 1
                if status == "valid":
                    sig_valid.append(name)
                elif name in SIGNATURE_EXCEPTIONS and SIGNATURE_EXCEPTIONS[name] in detail:
                    sig_exceptions[name] = {
                        "expected_exception": SIGNATURE_EXCEPTIONS[name],
                        "observed": detail,
                        "ascii_staged": staged,
                    }
                else:
                    sig_failures[name] = {"detail": detail, "ascii_staged": staged}

            for rel, dpath in sorted(dylibs_to_check.items()):
                if rel.split("/")[0] in bundles_to_check:
                    continue  # covered by deep bundle verification above
                status, detail, staged = verify_signature_with_ascii_staging(dpath, deep=False, stage_root=stage_root)
                if staged:
                    ascii_staged_count += 1
                if status == "valid":
                    sig_valid.append(rel)
                else:
                    sig_failures[rel] = {"detail": detail, "ascii_staged": staged}

    report = {
        "mode": args.mode,
        "hash_integrity": {
            "checked": len(files),
            "passed": len(files) - len(hash_failures),
            "failures": hash_failures,
        },
        "signature_verification": {
            "skipped": args.skip_signatures,
            "strict_passed_count": len(sig_valid),
            "strict_passed": sig_valid,
            "ascii_staged_count": ascii_staged_count,
            "compatibility_exceptions": sig_exceptions,
            "failures": sig_failures,
        },
        "hardware_functional_coverage": "not_evaluated_by_static_verifier",
        "fault_injection_coverage": "not_evaluated_by_static_verifier",
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if (hash_failures or sig_failures) else 0


if __name__ == "__main__":
    sys.exit(main())
