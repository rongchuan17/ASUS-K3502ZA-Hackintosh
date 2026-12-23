"""Install the verified HDA wake candidate on the external OpenCore USB."""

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
BACKUP = CONFIG.with_name("config.plist.bak-before-hda-wake-timeout-20261114")
BUNDLE = CONFIG.parent / "Kexts/NootedGreenEDPWakePlaneHoldHDAWake.kext"
PARTITION = "44850DE5-5A93-43B2-AAC9-C455AF6047E4"
PRIOR_HASH = "4f8fdc69017ce7aeb7a1660b18d04d7d4d3187c99ac5126ca7619db5ac6186d1"
NEXT_HASH = "18322127615a2470e543f7fc5c94f45f84471da6658c6c6f2ddccbaaab974ca0"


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
        with TemporaryDirectory(prefix=".hda-wake-kext-", dir=BUNDLE.parent) as tmp:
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
    with TemporaryDirectory(prefix=".hda-wake-config-", dir=CONFIG.parent) as tmp:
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
