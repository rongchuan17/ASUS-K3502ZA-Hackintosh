"""Install or roll back the lid wake declaration on the external test EFI."""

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
BACKUP = CONFIG.with_name("config.plist.bak-before-lid-prw-20261114")
TABLE = CONFIG.parent / "ACPI/SSDT-LID-PRW.aml"
PARTITION = "44850DE5-5A93-43B2-AAC9-C455AF6047E4"
BEFORE = "18322127615a2470e543f7fc5c94f45f84471da6658c6c6f2ddccbaaab974ca0"
AFTER = "61f409f2591fffd3787c8c2c4473a538c8414fab791ae7743b96a3bd3570b1f6"
TABLE_HASH = "4bf7a9d5a2330dc3dcaba200234aa94e907d3a1da2b2b6a96dc17c8b778aa9a9"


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
        table = (ROOT / TABLE.name).read_bytes()
        assert sha256(table).hexdigest() == TABLE_HASH
        if not TABLE.exists():
            with TemporaryDirectory(prefix=".lid-wake-", dir=TABLE.parent) as tmp:
                staged = Path(tmp) / TABLE.name
                put(staged, table)
                assert identify() == device and not TABLE.exists()
                staged.rename(TABLE)
        assert TABLE.read_bytes() == table
        if not BACKUP.exists():
            put(BACKUP, current)
        assert BACKUP.read_bytes() == current
        replacement = candidate
    else:
        assert current == candidate
        replacement = BACKUP.read_bytes()
        assert sha256(replacement).hexdigest() == BEFORE
    with TemporaryDirectory(prefix=".lid-wake-", dir=CONFIG.parent) as tmp:
        staged = Path(tmp) / CONFIG.name
        put(staged, replacement)
        assert identify() == device and CONFIG.read_bytes() == current
        staged.replace(CONFIG)
    subprocess.run(["/bin/sync"], check=True)
    assert identify() == device and CONFIG.read_bytes() == replacement
    assert sha256(BACKUP.read_bytes()).hexdigest() == BEFORE
    if action == "install":
        assert sha256(TABLE.read_bytes()).hexdigest() == TABLE_HASH
    receipt = dict(device=device, partition_uuid=PARTITION, action=action, config=str(CONFIG),
                   config_sha256=sha256(replacement).hexdigest(), backup=str(BACKUP),
                   backup_sha256=BEFORE, table=str(TABLE), table_sha256=TABLE_HASH)
    (ROOT / "usb-deployment.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
