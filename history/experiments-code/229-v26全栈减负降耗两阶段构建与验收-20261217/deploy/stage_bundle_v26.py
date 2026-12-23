#!/usr/bin/env python3
"""Stage AppleIntelTGLGraphicsMTLDriver.bundle with libxedrv.dylib v28-v26,
ad-hoc re-sign, and verify exact __TEXT/__text preservation and file manifest."""
from pathlib import Path
import hashlib, json, shutil, subprocess as sp

WS = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122")
V25 = WS / "221-v25去噪日用版与全量收益整合-20261217"
V26 = WS / "229-v26全栈减负降耗两阶段构建与验收-20261217"

# Start from verified v25 staged bundle (matches live v25 /Library/GPUBundles digest)
SRC_BUNDLE = V25 / "部署/stage/AppleIntelTGLGraphicsMTLDriver.bundle"
NEW_XE = V26 / "stage1-userland/xe-v28/libxedrv.dylib"
DST_BUNDLE = V26 / "deploy/stage/AppleIntelTGLGraphicsMTLDriver.bundle"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def tree(p):
    return {str(f.relative_to(p)): sha(f.read_bytes()) for f in sorted(p.rglob("*")) if f.is_file()}


def digest(p):
    return sha(json.dumps(tree(p), sort_keys=True).encode())


def main():
    ref_digest = digest(SRC_BUNDLE)
    assert ref_digest == "c5ee8f25b274fe178a3e8ace07f6b0a5a0e4f656650a93cf3485df62351841ab", ref_digest

    if DST_BUNDLE.exists():
        shutil.rmtree(DST_BUNDLE)
    DST_BUNDLE.parent.mkdir(parents=True, exist_ok=True)

    # Copy file-by-file preserving permissions, no symlinks
    for f in sorted(SRC_BUNDLE.rglob("*")):
        assert not f.is_symlink(), f
        rel = f.relative_to(SRC_BUNDLE)
        out = DST_BUNDLE / rel
        if f.is_dir():
            out.mkdir(parents=True, exist_ok=True)
        else:
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, out)
            out.chmod(f.stat().st_mode & 0o777)

    assert digest(DST_BUNDLE) == ref_digest

    # Drop in signed libxedrv.dylib v28-v26
    xe_dst = DST_BUNDLE / "Contents/MacOS/libxedrv.dylib"
    shutil.copyfile(NEW_XE, xe_dst)
    xe_dst.chmod(0o755)

    # Re-sign bundle ad-hoc (exact same method as v25: signs main binary & CodeResources, preserves libigdmd & libxedrv)
    sp.run(["/usr/bin/codesign", "-f", "-s", "-", str(DST_BUNDLE)], check=True)
    sp.run(["/usr/bin/codesign", "--verify", "--strict", "--deep", str(DST_BUNDLE)], check=True)

    m_old, m_new = tree(SRC_BUNDLE), tree(DST_BUNDLE)
    assert set(m_old) == set(m_new)
    changed = {k for k in m_old if m_old[k] != m_new[k]}
    exe = "Contents/MacOS/AppleIntelTGLGraphicsMTLDriver"
    assert changed <= {exe, "Contents/MacOS/libxedrv.dylib", "Contents/_CodeSignature/CodeResources"}, changed
    assert m_new["Contents/MacOS/libxedrv.dylib"] == sha(NEW_XE.read_bytes())

    def text_sec(p):
        return sp.check_output(["/usr/bin/otool", "-s", "__TEXT", "__text", str(p / exe)]).splitlines()[1:]

    t_old = text_sec(SRC_BUNDLE)
    t_new = text_sec(DST_BUNDLE)
    assert len(t_old) > 100 and t_old == t_new

    new_digest = digest(DST_BUNDLE)
    info = {
        "old_v25_bundle_digest": ref_digest,
        "new_v26_bundle_digest": new_digest,
        "changed_files": {k: m_new[k] for k in sorted(changed)},
        "text_section_lines": len(t_new),
        "text_section_identical": True,
        "codesign_strict_deep": True,
        "file_count": len(m_new),
    }
    (V26 / "deploy/bundle-stage-v26.json").write_text(json.dumps(info, indent=2) + "\n")
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
