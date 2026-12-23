"""Install the verified framebuffer boot interrupt candidate on the external OpenCore USB."""

from hashlib import sha256
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
MOUNT = Path("/Volumes/OC")
CONFIG = MOUNT / "EFI/OC/config.plist"
BACKUP = CONFIG.with_name("config.plist.bak-before-fb-boot-irq-20261114")
BUNDLE = CONFIG.parent / "Kexts/NootedGreenEDPWakePlaneHoldHDAWakeBootIRQ.kext"
PARTITION = "44850DE5-5A93-43B2-AAC9-C455AF6047E4"
PRIOR_HASH = "61f409f2591fffd3787c8c2c4473a538c8414fab791ae7743b96a3bd3570b1f6"
NEXT_HASH = "f8f9be0f68f8c96f4bf8ef7c133f377cdc983ee6ae6ca45b322a535fc42f7b1a"


def identify():
    info = plistlib.loads(subprocess.check_output(
        ["/usr/sbin/diskutil", "info", "-plist", str(MOUNT)],
    ))
    assert info["DiskUUID"].upper() == PARTITION and info["MountPoint"] == str(MOUNT)
    assert info["Internal"] is False and info["BusProtocol"] == "USB"
    return info["DeviceIdentifier"]


def manifest(bundle):
    entries = list(bundle.rglob("*"))
    assert not any(p.is_symlink() for p in entries)
    return {str(p.relative_to(bundle)): sha256(p.read_bytes()).hexdigest()
            for p in entries if p.is_file()}


def verify_signature(path):
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(path)], check=True)


def write_verified(path, data):
    with path.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    assert path.read_bytes() == data


def main():
    device = identify()
    lid = CONFIG.parent / "ACPI/SSDT-LID-PRW.aml"
    assert sha256(lid.read_bytes()).hexdigest() == (
        "4bf7a9d5a2330dc3dcaba200234aa94e907d3a1da2b2b6a96dc17c8b778aa9a9"
    )
    previous = CONFIG.read_bytes()
    candidate = (ROOT / "config.plist").read_bytes()
    assert sha256(previous).hexdigest() == PRIOR_HASH
    assert sha256(candidate).hexdigest() == NEXT_HASH
    build = ROOT / "candidate-build"
    result = json.loads((build / "result.json").read_text())
    source = build / "NootedGreen.kext"
    expected = manifest(source)
    assert expected["Contents/MacOS/NootedGreen"] == result["sha256"]
    verify_signature(source)

    if not BUNDLE.exists():
        with TemporaryDirectory(prefix=".fb-boot-irq-kext-", dir=BUNDLE.parent) as tmp:
            staged = Path(tmp) / BUNDLE.name
            shutil.copytree(source, staged, copy_function=shutil.copyfile)
            verify_signature(staged)
            assert manifest(staged) == expected and identify() == device and not BUNDLE.exists()
            staged.rename(BUNDLE)
    verify_signature(BUNDLE)
    assert manifest(BUNDLE) == expected
    if not BACKUP.exists():
        write_verified(BACKUP, previous)
    assert BACKUP.read_bytes() == previous
    with TemporaryDirectory(prefix=".fb-boot-irq-config-", dir=CONFIG.parent) as tmp:
        staged = Path(tmp) / CONFIG.name
        write_verified(staged, candidate)
        assert identify() == device and CONFIG.read_bytes() == previous
        staged.replace(CONFIG)
    subprocess.run(["/bin/sync"], check=True)
    assert identify() == device and CONFIG.read_bytes() == candidate
    assert BACKUP.read_bytes() == previous and manifest(BUNDLE) == expected
    verify_signature(BUNDLE)
    receipt = dict(device=device, partition_uuid=PARTITION, config=str(CONFIG),
                   config_sha256=NEXT_HASH, backup=str(BACKUP), backup_sha256=PRIOR_HASH,
                   kext=str(BUNDLE), kext_uuid=result["module_uuid"], kext_manifest=expected)
    (ROOT / "usb-deployment.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
