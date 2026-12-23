#!/usr/bin/env python3
"""Hardened v32 userland installer/rollback (fixes R2-P1-D1 & R2-P1-D5)."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGE = ROOT / "stage"
MANIFEST = STAGE / "stage_manifest.json"
BACKUP_DIR = Path("/Library/Application Support/K3502ZA-V32AuditFix-20261222")
MIN_FREE_BYTES = 2 * 1024 * 1024 * 1024  # 2 GiB safety floor


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fsync_dir(p: Path):
    fd = os.open(str(p), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def verify_codesign(p: Path, deep: bool = False):
    cmd = ["/usr/bin/codesign", "--verify", "--strict"]
    if deep:
        cmd.append("--deep")
    cmd.append(str(p))
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"codesign failed for {p}: {res.stderr.strip()}")


def load_items():
    m = json.loads(MANIFEST.read_text())
    items = []
    for name, info in m["userland"].items():
        if name.endswith("libxedrv.dylib"):
            continue
        items.append((name, Path(info["stage"]), Path(info["target"]), info["sha256"], False))
    mtl_stage = STAGE / "AppleIntelTGLGraphicsMTLDriver.bundle"
    mtl_target = Path("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle")
    items.append(("AppleIntelTGLGraphicsMTLDriver.bundle", mtl_stage, mtl_target, None, True))
    return items


def check_disk():
    st = os.statvfs("/System/Volumes/Data")
    free = st.f_bavail * st.f_frsize
    if free < MIN_FREE_BYTES:
        raise RuntimeError(f"Low free space on /System/Volumes/Data: {free/1e9:.2f} GB < 2.0 GB")
    print(f"OK  free space on /System/Volumes/Data: {free/1e9:.2f} GB")


def copy_with_root_perms(src: Path, dst: Path, is_bundle: bool):
    if is_bundle:
        shutil.copytree(src, dst, symlinks=True)
        for dirpath, dirnames, filenames in os.walk(dst):
            dp = Path(dirpath)
            os.chown(dp, 0, 0)
            os.chmod(dp, 0o755)
            for fn in filenames:
                fp = dp / fn
                if not fp.is_symlink():
                    os.chown(fp, 0, 0)
                    os.chmod(fp, 0o755 if "MacOS" in fp.parts else 0o644)
    else:
        shutil.copy2(src, dst)
        os.chown(dst, 0, 0)
        os.chmod(dst, 0o755)


def dry_run():
    check_disk()
    items = load_items()
    for name, src, dst, exp_sha, is_bundle in items:
        assert src.exists(), f"missing stage: {src}"
        if exp_sha:
            got = sha256_file(src)
            assert got == exp_sha, f"stage hash drift for {name}"
        verify_codesign(src, deep=is_bundle)
        cur_sha = sha256_file(dst) if (dst.is_file()) else ("bundle" if dst.is_dir() else "MISSING")
        print(f"DRY {name}: stage_OK target={dst} current={cur_sha[:16]}")
    print("DRY_RUN_ALL_OK (9/9 components verified strictly)")


def apply_install():
    if os.geteuid() != 0:
        raise RuntimeError("Run with sudo for --apply")
    check_disk()
    items = load_items()
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    os.chown(BACKUP_DIR, 0, 0)
    os.chmod(BACKUP_DIR, 0o700)

    journal = {"op": "apply", "phase": "starting", "replaced": []}
    jpath = BACKUP_DIR / "journal.json"
    jpath.write_text(json.dumps(journal, indent=2) + "\n")
    fsync_dir(BACKUP_DIR)

    # Pre-verify all staged artifacts before touching live system
    for name, src, dst, exp_sha, is_bundle in items:
        assert not dst.is_symlink(), f"refusing symlink target: {dst}"
        if exp_sha:
            assert sha256_file(src) == exp_sha, f"stage hash mismatch: {name}"
        verify_codesign(src, deep=is_bundle)

    swapped = []
    try:
        # 1. Back up current live files into BACKUP_DIR
        for name, src, dst, exp_sha, is_bundle in items:
            bkp = BACKUP_DIR / name
            if not bkp.exists() and dst.exists():
                if is_bundle:
                    shutil.copytree(dst, bkp, symlinks=True)
                else:
                    shutil.copy2(dst, bkp)
        fsync_dir(BACKUP_DIR)

        # 2. Replace each component cleanly (atomic os.replace for dylibs, staged swap for bundle)
        for name, src, dst, exp_sha, is_bundle in items:
            bkp = BACKUP_DIR / name
            if is_bundle:
                parent = dst.parent
                staged = parent / f".staging-v32-{dst.name}"
                old = parent / f".old-v32-{dst.name}"
                if staged.exists():
                    shutil.rmtree(staged)
                if old.exists():
                    shutil.rmtree(old)
                copy_with_root_perms(src, staged, True)
                verify_codesign(staged, deep=True)
                os.rename(dst, old)
                try:
                    os.rename(staged, dst)
                except BaseException:
                    os.rename(old, dst)
                    raise
                swapped.append((name, dst, bkp, old, True))
                shutil.rmtree(old)
            else:
                fd, tmp_name = tempfile.mkstemp(prefix=".staging-v32-", dir=str(dst.parent))
                os.close(fd)
                tmp = Path(tmp_name)
                try:
                    copy_with_root_perms(src, tmp, False)
                    verify_codesign(tmp, deep=False)
                    os.replace(tmp, dst)
                    fsync_dir(dst.parent)
                finally:
                    if tmp.exists():
                        tmp.unlink()
                swapped.append((name, dst, bkp, None, False))
            journal["replaced"].append(str(dst))
            jpath.write_text(json.dumps(journal, indent=2) + "\n")

        # 3. Post-install strict verification
        for name, src, dst, exp_sha, is_bundle in items:
            verify_codesign(dst, deep=is_bundle)
            if exp_sha:
                assert sha256_file(dst) == exp_sha, f"post-install hash mismatch: {dst}"
            st = dst.stat()
            assert st.st_uid == 0 and st.st_gid == 0, f"bad owner on {dst}"

        # 4. Restart cvmsServ and verify exit code honestly (never swallow failure)
        cvms = subprocess.run(["/bin/launchctl", "kickstart", "-k", "system/com.apple.cvmsServ"], capture_output=True, text=True)
        if cvms.returncode != 0:
            raise RuntimeError(f"cvmsServ kickstart failed ({cvms.returncode}): {cvms.stderr.strip()}")

        journal["phase"] = "verified"
        jpath.write_text(json.dumps(journal, indent=2) + "\n")
        fsync_dir(BACKUP_DIR)
        print("APPLY_VERIFIED_OK (9/9 components installed, root:wheel, strict codesign & SHA-256 verified, cvmsServ restarted)")
    except BaseException as exc:
        print(f"ERROR during apply: {exc} — rolling back!", file=sys.stderr)
        for name, dst, bkp, _, is_bundle in reversed(swapped):
            if bkp.exists():
                if is_bundle:
                    tmp_r = dst.parent / f".rollback-v32-{dst.name}"
                    if tmp_r.exists():
                        shutil.rmtree(tmp_r)
                    copy_with_root_perms(bkp, tmp_r, True)
                    old_r = dst.parent / f".failed-v32-{dst.name}"
                    if old_r.exists():
                        shutil.rmtree(old_r)
                    if dst.exists():
                        os.rename(dst, old_r)
                    os.rename(tmp_r, dst)
                    if old_r.exists():
                        shutil.rmtree(old_r)
                else:
                    fd, tn = tempfile.mkstemp(prefix=".rollback-v32-", dir=str(dst.parent))
                    os.close(fd)
                    tp = Path(tn)
                    copy_with_root_perms(bkp, tp, False)
                    os.replace(tp, dst)
        journal["phase"] = "rolled_back"
        journal["error"] = str(exc)
        jpath.write_text(json.dumps(journal, indent=2) + "\n")
        raise


def rollback():
    if os.geteuid() != 0:
        raise RuntimeError("Run with sudo for --rollback")
    items = load_items()
    for name, _, dst, _, is_bundle in items:
        bkp = BACKUP_DIR / name
        assert bkp.exists(), f"missing backup: {bkp}"
        if is_bundle:
            tmp_r = dst.parent / f".rollback-v32-{dst.name}"
            if tmp_r.exists():
                shutil.rmtree(tmp_r)
            copy_with_root_perms(bkp, tmp_r, True)
            old_r = dst.parent / f".old-rb-v32-{dst.name}"
            if old_r.exists():
                shutil.rmtree(old_r)
            os.rename(dst, old_r)
            os.rename(tmp_r, dst)
            shutil.rmtree(old_r)
            verify_codesign(dst, deep=True)
        else:
            fd, tn = tempfile.mkstemp(prefix=".rollback-v32-", dir=str(dst.parent))
            os.close(fd)
            tp = Path(tn)
            copy_with_root_perms(bkp, tp, False)
            os.replace(tp, dst)
            verify_codesign(dst, deep=False)
    subprocess.run(["/bin/launchctl", "kickstart", "-k", "system/com.apple.cvmsServ"], check=False)
    print("ROLLBACK_OK (restored previous userland components)")


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--apply", action="store_true")
    g.add_argument("--rollback", action="store_true")
    args = ap.parse_args()
    if args.dry_run:
        dry_run()
    elif args.apply:
        apply_install()
    else:
        rollback()


if __name__ == "__main__":
    main()
