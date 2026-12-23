"""Specific approved standalone-directory copy. Default is read-only precheck."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
import hashlib
import json
import os
import re
import subprocess

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()
manifest = json.loads((ROOT / "export-manifest.json").read_text())
source = Path(manifest["package"])
target = Path(manifest["proposed_new_directory"])
volume = Path("/Volumes/OC")
case = json.loads((source / "case.json").read_text())


def run(command):
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout


def files(path):
    result = {}
    for p in sorted(path.rglob("*")):
        if p.is_symlink():
            raise RuntimeError("symlinks are not permitted in this copy")
        if p.is_file():
            result[str(p.relative_to(path))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return result


mount = re.search(r"^/dev/(\S+) on /Volumes/OC \(", run(["/sbin/mount"]), re.M)
if not mount:
    raise SystemExit("UMaster volume not mounted")
media = run(["/usr/sbin/ioreg", "-r", "-c", "IOMedia", "-l", "-w0"])
blocks = [b for b in media.split("+-o ") if f'"BSD Name" = "{mount[1]}"' in b]
if len(blocks) != 1 or f'"UUID" = "{manifest["target_volume_partition_uuid"]}"' not in blocks[0]:
    raise SystemExit("partition UUID mismatch")
entry_id = re.search(r"id (0x[0-9a-f]+),", blocks[0])[1]
stack, chain = [], []
for line in run(["/usr/sbin/ioreg", "-p", "IOService", "-w0"]).splitlines():
    if "+-o " not in line:
        continue
    depth = line.index("+-o ")
    while stack and stack[-1][0] >= depth:
        stack.pop()
    stack.append((depth, line[depth + 4:]))
    if f"id {entry_id}," in line:
        chain = [text for _, text in stack]
        break
if not any("UMaster" in text and "IOUSBHostDevice" in text for text in chain):
    raise SystemExit("USB device ancestry mismatch")
if target.parent != volume or target.exists() or target.is_symlink():
    raise SystemExit("target must be a new directory immediately under /Volumes/OC")
for name in (case["seed_file"], case["read_file"]):
    if (volume / name).exists():
        raise SystemExit("case output already exists; preserve it and stop")
source_files = files(source)
if set(source_files) != set(manifest["files"]) | {"export-manifest.json"}:
    raise SystemExit("unexpected package contents")
if any(source_files.get(name) != digest for name, digest in manifest["files"].items()):
    raise SystemExit("candidate hash mismatch")
if json.loads((source / "export-manifest.json").read_text()) != manifest:
    raise SystemExit("package export record mismatch")
efi = volume / "EFI"
before = files(efi)
if (before.get("OC/config.plist") != manifest["baseline_config_sha256"]
        or before.get("OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen") != manifest["baseline_ng_sha256"]):
    raise SystemExit("baseline code/config mismatch")
if files(Path(manifest["baseline_snapshot"])) != before:
    raise SystemExit("local EFI snapshot no longer matches; refresh review before copying")
record = {"timestamp_local": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
          "case_uuid": case["case_uuid"], "partition_uuid": manifest["target_volume_partition_uuid"],
          "bsd_device": mount[1], "usb_ancestry": chain, "source": str(source), "target": str(target),
          "candidate_manifest": source_files, "efi_manifest_before": before,
          "backup_matches": True, "precheck_passed": True, "applied": False,
          "authorization": "User explicitly replied 允许 to copying this candidate and two user-manual ordinary restarts; no automatic power action or sleep authorized.",
          "power_actions": [], "existing_efi_files_changed": []}
if not args.apply:
    (ROOT / "checks/install-precheck.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"precheck_passed": True, "files_to_add": len(source_files), "target": str(target)}, ensure_ascii=False))
    raise SystemExit(0)

install = ROOT / ("install-" + datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d-%H%M%S"))
install.mkdir()
(install / "precheck.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
target.mkdir()  # Exclusive creation, no merging/overwriting.
try:
    for relative in source_files:
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as stream:
            stream.write((source / relative).read_bytes())
            stream.flush()
            os.fsync(stream.fileno())
    after_target = files(target)
    after_efi = files(efi)
    if after_target != source_files or files(source) != source_files:
        raise RuntimeError("copied package/source hash mismatch")
    if after_efi != before:
        raise RuntimeError("existing EFI changed during copy")
    if any((volume / name).exists() for name in (case["seed_file"], case["read_file"])):
        raise RuntimeError("case output unexpectedly appeared")
    record.update({"applied": True, "copied_files_verified": len(after_target),
                   "all_existing_efi_files_unchanged": True, "efi_manifest_after": after_efi,
                   "output_paths_still_absent": True, "files_added": list(after_target),
                   "rollback": "Skip loading; after archiving remove only this new directory and this case's two output files. No EFI replacement is needed."})
except Exception as error:
    record.update({"error": str(error), "partial_directory_preserved": str(target)})
    (install / "installation.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    raise
(install / "installation.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
(ROOT / "latest-installation.txt").write_text(str(install / "installation.json") + "\n")
print(json.dumps({"applied": True, "files_added": len(source_files), "existing_efi_files_unchanged": True,
                  "power_actions": [], "record": str(install / "installation.json")}, ensure_ascii=False))
