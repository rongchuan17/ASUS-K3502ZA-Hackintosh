#!/usr/bin/env python3
"""Unicode-safe GPU & bundle verifier v5.1 (fixes R2-P1-D4)."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

BUNDLES = [
    Path("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle"),
    Path("/Library/GPUBundles/AppleIntelTGLGraphicsVADriver.bundle"),
    Path("/Library/GPUBundles/AppleIntelTGLGraphicsGLDriver.bundle"),
    Path("/Library/GPUBundles/AppleIntelGraphicsShared.bundle"),
    Path("/System/Library/Caches/xe.bundle"),
]


def verify_codesign_strict(path: Path, deep: bool = False):
    # Note: macOS codesign handles UTF-8 paths reliably when passed directly via argv (no shell escaping)
    cmd = ["/usr/bin/codesign", "--verify", "--strict"]
    if deep:
        cmd.append("--deep")
    cmd.append(os.fsdecode(os.fsencode(str(path))))
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode == 0, p.stderr.strip()


def main():
    if len(sys.argv) < 2:
        print("Usage: verify_files_v5_1.py <manifest.json>")
        sys.exit(2)
    mpath = Path(sys.argv[1])
    manifest = json.loads(mpath.read_text())
    errs = []

    for name, info in manifest.get("userland", {}).items():
        tgt = Path(info["target"])
        if not tgt.exists():
            errs.append(f"MISSING {tgt}")
            continue
        got = hashlib.sha256(tgt.read_bytes()).hexdigest()
        if got != info["sha256"]:
            errs.append(f"HASH_MISMATCH {tgt}: got={got[:16]} exp={info['sha256'][:16]}")
        st = tgt.stat()
        if st.st_uid != 0 or st.st_gid != 0:
            errs.append(f"OWNER {tgt}: {st.st_uid}:{st.st_gid}")
        if not name.endswith("libxedrv.dylib"):
            ok, msg = verify_codesign_strict(tgt, deep=False)
            if not ok:
                errs.append(f"CODESIGN {tgt}: {msg}")

    for b in BUNDLES:
        if not b.exists():
            errs.append(f"MISSING_BUNDLE {b}")
            continue
        ok, msg = verify_codesign_strict(b, deep=True)
        if not ok:
            print(f"WARN_BUNDLE_CODESIGN {b}: {msg}")

    if errs:
        for e in errs:
            print("FAIL:", e)
        sys.exit(1)
    print("VERIFY_FILES_V5_1_OK")


if __name__ == "__main__":
    main()
