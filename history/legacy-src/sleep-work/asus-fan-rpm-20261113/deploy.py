#!/usr/bin/env python3
"""Check or replace the fan kext on the designated external OpenCore volume."""

import argparse
from hashlib import sha256
from pathlib import Path
import os
import plistlib
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent
VOLUME = Path("/Volumes/OC")
NAME = "AsusK35FanControl.kext"
TARGET = VOLUME / "EFI/OC/Kexts" / NAME
BACKUP = BASE / "rollback-v1.0.3" / NAME
PREVIOUS = BASE / "rollback-v1.0.7" / NAME
CANDIDATE = BASE / "build" / NAME
PARTITION = "44850DE5-5A93-43B2-AAC9-C455AF6047E4"


def bundle_files(bundle):
    return {path.relative_to(bundle): path.read_bytes() for path in bundle.rglob("*")
            if path.is_file() and not path.name.startswith(".")}


def replace_file(path, contents):
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".k35fan-")
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(contents)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def verify_target():
    disk = plistlib.loads(subprocess.check_output(
        ["/usr/sbin/diskutil", "info", "-plist", str(VOLUME)]))
    if (disk.get("DiskUUID", "").upper() != PARTITION or disk.get("BusProtocol") != "USB"
            or disk.get("Internal") is not False or disk.get("MountPoint") != str(VOLUME)):
        raise RuntimeError("The expected external OpenCore partition is not mounted at /Volumes/OC.")


def verify_config():
    config = VOLUME / "EFI/OC/config.plist"
    original = config.read_bytes()
    enabled = [entry for entry in plistlib.loads(original)["Kernel"]["Add"] if entry["Enabled"]]
    order = [entry["BundlePath"] for entry in enabled]
    if order.count(NAME) != 1 or order.count("VirtualSMC.kext") != 1:
        raise RuntimeError("Expected exactly one enabled fan kext and one VirtualSMC entry.")
    fan = enabled[order.index(NAME)]
    if (order.index("VirtualSMC.kext") >= order.index(NAME)
            or fan["PlistPath"] != "Contents/Info.plist"
            or fan["ExecutablePath"] != "Contents/MacOS/AsusK35FanControl"):
        raise RuntimeError("OpenCore's fan kext entry or dependency order differs from the reviewed EFI.")
    return config, original


def switch_bundle(before, after, bundle, expected_config):
    config, config_bytes = expected_config
    if bundle_files(TARGET) != before or config.read_bytes() != config_bytes:
        raise RuntimeError("The EFI changed during preflight.")
    changed = []
    try:
        for relative in sorted(before):
            if before[relative] != after[relative]:
                path = TARGET / relative
                if path.read_bytes() != before[relative]:
                    raise RuntimeError(f"The EFI file changed during installation: {path}")
                replace_file(path, after[relative])
                changed.append(relative)
        if bundle_files(TARGET) != after:
            raise RuntimeError("EFI kext readback differs from the selected bundle.")
        subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(TARGET)], check=True)
        if config.read_bytes() != config_bytes:
            raise RuntimeError("The OpenCore config changed during installation.")
    except (Exception, KeyboardInterrupt):
        for relative in reversed(changed):
            path = TARGET / relative
            if path.read_bytes() == after[relative]:
                replace_file(path, before[relative])
        raise
    print(f"Verified {bundle} on {TARGET}")
    print(f"config.plist SHA256 {sha256(config_bytes).hexdigest()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "install", "rollback"))
    action = parser.parse_args().action
    verify_target()
    config = verify_config()
    for bundle in (BACKUP, PREVIOUS, CANDIDATE):
        subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(bundle)], check=True)
    backup, previous, candidate, current = map(bundle_files, (BACKUP, PREVIOUS, CANDIDATE, TARGET))
    if backup.keys() != candidate.keys() or previous.keys() != candidate.keys() or len(backup) != 3:
        raise RuntimeError("The backup and candidate bundle layouts differ.")
    if current not in (backup, previous, candidate):
        raise RuntimeError("The installed fan kext matches none of the reviewed versions.")
    print("Installed on disk:", "candidate" if current == candidate else
          "v1.0.7" if current == previous else "v1.0.3")
    if action == "install":
        subprocess.run([str(BASE / "build/preflight")], check=True)
        switch_bundle(current, candidate, "candidate", config)
    elif action == "rollback":
        switch_bundle(current, backup, "v1.0.3", config)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error))
