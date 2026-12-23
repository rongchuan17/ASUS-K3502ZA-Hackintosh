"""Install or roll back the native USB wake comparison on the external test EFI."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import plistlib
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
MOUNT = Path("/Volumes/OC")
CONFIG = MOUNT / "EFI/OC/config.plist"
BACKUP = CONFIG.with_name("config.plist.bak-before-usb-native-wake-20261115")
PARTITION = "44850DE5-5A93-43B2-AAC9-C455AF6047E4"
BEFORE = "a6a3251962a92088ca4588177929bb180bc80fab808f30c29e5f55fe56af01f2"
AFTER = "d294022158286bfaa8150482e284ef03e594dff291ecef2f1f2c9e5bd3f741eb"


def identify():
    info = plistlib.loads(subprocess.check_output(
        ["/usr/sbin/diskutil", "info", "-plist", str(MOUNT)],
    ))
    assert info["DiskUUID"].upper() == PARTITION and info["MountPoint"] == str(MOUNT)
    assert info["Internal"] is False and info["BusProtocol"] == "USB"
    return info["DeviceIdentifier"]


def put(path, data):
    with path.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    assert path.read_bytes() == data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "rollback"))
    action = parser.parse_args().action
    device = identify()
    current = CONFIG.read_bytes()
    candidate = (ROOT / "config.plist").read_bytes()
    assert sha256(candidate).hexdigest() == AFTER
    if action == "install":
        assert sha256(current).hexdigest() == BEFORE
        if not BACKUP.exists():
            put(BACKUP, current)
        assert BACKUP.read_bytes() == current
        replacement = candidate
    else:
        assert current == candidate
        replacement = BACKUP.read_bytes()
        assert sha256(replacement).hexdigest() == BEFORE
    with TemporaryDirectory(prefix=".usb-native-wake-", dir=CONFIG.parent) as tmp:
        staged = Path(tmp) / CONFIG.name
        put(staged, replacement)
        assert identify() == device and CONFIG.read_bytes() == current
        staged.replace(CONFIG)
    subprocess.run(["/bin/sync"], check=True)
    assert identify() == device and CONFIG.read_bytes() == replacement
    assert sha256(BACKUP.read_bytes()).hexdigest() == BEFORE
    receipt = dict(device=device, partition_uuid=PARTITION, action=action, config=str(CONFIG),
                   config_sha256=sha256(replacement).hexdigest(), backup=str(BACKUP),
                   backup_sha256=BEFORE, disabled=["SSDT-USB-Reset.aml", "UTBDefault.kext"] if action == "install" else [])
    (ROOT / "usb-deployment.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
