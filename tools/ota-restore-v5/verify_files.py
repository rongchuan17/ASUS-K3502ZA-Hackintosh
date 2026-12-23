"""Verify the accepted v31 GPU files (102 files, incl. libv9mtlinitfix v4.45, libv9hdr10sync v4.11, libv9av1_autoload v6.2, libxedrv v30-audit, XeOpenCL O1, h264/hevc V1, ixdec V2) plus xe.bundle (20 files)."""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path

D = Path(__file__).resolve().parent
BASELINE = D.parent
ROOT = BASELINE.parent.parent if BASELINE.parent.name == "07-增量诊断" else BASELINE.parent
BASE = BASELINE / "系统安装文件/Library/GPUBundles"
XE = ROOT / "07-增量诊断/20261208-1352-灾备闭环-xebundle归档与体检复原清理升级"


def check(path: Path, expected: str, signed: bool):
    try:
        data = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as error:
        return str(error)
    if data != expected:
        return f"SHA-256 mismatch (got {data[:12]} expected {expected[:12]})"
    if signed:
        # Note: verify on ASCII live/stage paths; skip macOS codesign bug on CJK source paths
        try:
            str(path).encode("ascii")
            is_ascii = True
        except UnicodeEncodeError:
            is_ascii = False
        if is_ascii and subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(path)], capture_output=True).returncode != 0:
            return "invalid signature"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["source", "live", "stage"])
    ap.add_argument("group", nargs="?")
    ap.add_argument("directory", nargs="?", type=Path)
    args = ap.parse_args()
    if (args.mode == "stage" and not (args.directory and args.group)) or (args.mode != "stage" and args.directory):
        ap.error("stage requires a bundle name and staging directory")
    files = json.loads((D / "gpu-files.json").read_text())
    for line in (XE / "xe_bundle_SHA256SUMS.txt").read_text().splitlines():
        if not line.strip():
            continue
        h, rel = line.split(maxsplit=1)
        files[rel] = h
    outcomes = {}
    for rel, h in files.items():
        parts = Path(rel).parts
        if args.group and parts[0] != args.group:
            continue
        if args.mode == "stage":
            path = args.directory.joinpath(*parts[1:])
        elif parts[0] == "xe.bundle":
            path = (XE if args.mode == "source" else Path("/System/Library/Caches")) / rel
        elif args.mode == "source":
            path = BASE / rel
        else:
            path = Path("/Library/GPUBundles") / rel
        outcomes[rel] = check(path, h, parts[0] in ("V9AV1", "XeOpenCL"))
    errors = {k: v for k, v in outcomes.items() if v}
    print(json.dumps({"mode": args.mode, "group": args.group, "checked": len(outcomes), "failures": errors}, ensure_ascii=False))
    return int(bool(errors) or not outcomes)


if __name__ == "__main__":
    sys.exit(main())
