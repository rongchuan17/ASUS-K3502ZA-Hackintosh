"""Read identity and take a local EFI snapshot. Never writes the mounted volume."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import plistlib
import re
import subprocess

ROOT = Path(__file__).resolve().parent
VOLUME = Path("/Volumes/OC")
EXPECTED_PARTITION = "44850DE5-5A93-43B2-AAC9-C455AF6047E4"
EXPECTED_NG = "c713ad4dc4a366e69804a63de8ba30cf631610c1a979c252f8fc3c3219d2c411"
EXPECTED_CONFIG = "2c7f03cfe0b5c0ae12dd42e3aad6d5b100759a9f0927fe867597ed3010065064"
EXPECTED_UUID = "784060C7-220C-3635-81E9-9C359651EDD8"


def command(args):
    r = subprocess.run(args, capture_output=True, text=True, check=True)
    return r.stdout


def manifest(path):
    return {str(p.relative_to(path)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(path.rglob("*")) if p.is_file()}


mounts = command(["/sbin/mount"])
device = re.search(r"^/dev/(\S+) on /Volumes/OC \(", mounts, re.M)
if not device:
    raise SystemExit("expected volume is not mounted")
media = command(["/usr/sbin/ioreg", "-r", "-c", "IOMedia", "-l", "-w0"])
blocks = [b for b in media.split("+-o ") if f'"BSD Name" = "{device[1]}"' in b]
if len(blocks) != 1 or f'"UUID" = "{EXPECTED_PARTITION}"' not in blocks[0]:
    raise SystemExit("partition identity mismatch")
entry_id = re.search(r"id (0x[0-9a-f]+),", blocks[0])[1]
tree = command(["/usr/sbin/ioreg", "-p", "IOService", "-w0"])
stack = []
ancestry = []
for line in tree.splitlines():
    if "+-o " not in line:
        continue
    depth = line.index("+-o ")
    while stack and stack[-1][0] >= depth:
        stack.pop()
    stack.append((depth, line[depth + 4:]))
    if f"id {entry_id}," in line:
        ancestry = [s for _, s in stack]
        break
if not any("UMaster" in s and "IOUSBHostDevice" in s for s in ancestry):
    raise SystemExit("expected USB ancestry not found")
efi = VOLUME / "EFI"
before = manifest(efi)
if before.get("OC/config.plist") != EXPECTED_CONFIG or before.get("OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen") != EXPECTED_NG:
    raise SystemExit("baseline hash mismatch")
config = plistlib.loads((efi / "OC/config.plist").read_bytes())
args = config["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["boot-args"].strip()
boot = command(["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"]).strip()
boot_time = command(["/usr/sbin/sysctl", "-n", "kern.boottime"]).strip()
live_args = command(["/usr/sbin/sysctl", "-n", "kern.bootargs"]).strip()
loaded = command(["/usr/bin/kmutil", "showloaded", "--list-only"])
ng_line = [line for line in loaded.splitlines() if "com.StezzaPilot.NootedGreen" in line]
if len(ng_line) != 1 or EXPECTED_UUID not in ng_line[0] or live_args != args:
    raise SystemExit("loaded baseline mismatch")
properties = command(["/usr/sbin/ioreg", "-l", "-w0"])
expected = {"asus-bcs-build": '"v9-bcs-legacy-optin"', "asus-bcs-legacy-route": "Yes",
            "asus-sleepdiag-nvramfix-state": '"applied"', "asus-d13tc2-state": '"applied-21-sites"',
            "asus-ui-timeout-installed": "Yes", "asus-ui-timeout-build": '"ui-timeout-v1-on-v9"'}
if not all(f'"{k}" = {v}' in properties for k, v in expected.items()):
    raise SystemExit("repair markers mismatch")
backup = ROOT / "backup/EFI"
if not backup.exists():
    for relative in before:
        target = backup / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((efi / relative).read_bytes())
if manifest(backup) != before or manifest(efi) != before:
    raise SystemExit("EFI changed during snapshot or local backup mismatch")
result = {"captured_local": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
          "boot_uuid": boot, "boot_time_raw": boot_time, "loaded_ng_uuid": EXPECTED_UUID,
          "boot_args_match": True, "repair_markers_match": True,
          "volume": str(VOLUME), "bsd_device": device[1], "partition_uuid": EXPECTED_PARTITION,
          "usb_ancestry": ancestry, "efi_files": len(before), "efi_manifest": before,
          "local_backup": str(backup), "backup_matches": True, "source_unchanged": True,
          "snapshot_scope": "Regular-file paths and bytes verified by SHA256; FAT metadata is not asserted to be preserved.",
          "power_actions": [], "physical_writes": []}
(ROOT / "checks/baseline.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({k: result[k] for k in ("captured_local", "boot_uuid", "loaded_ng_uuid", "efi_files", "backup_matches", "source_unchanged")}, ensure_ascii=False))
