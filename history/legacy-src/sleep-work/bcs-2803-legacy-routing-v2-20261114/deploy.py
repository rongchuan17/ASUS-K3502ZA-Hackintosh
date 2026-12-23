"""Install or roll back the BCS 2803 legacy routing v2 candidate on the external OC disk."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
MOUNT = Path('/Volumes/OC')
OC = MOUNT / 'EFI/OC'
CONFIG = OC / 'config.plist'
BASELINE = OC / 'Kexts/NootedGreenEDPWakePlaneHoldHDAWakeBootIRQBCS2803.kext'
CANDIDATE = OC / 'Kexts/NootedGreenEDPWakePlaneHoldHDAWakeBootIRQBCS2803V2.kext'
SOURCE = ROOT / 'candidate-build/NootedGreen.kext'
RECEIPT = ROOT / 'usb-deployment.json'
PARTITION_UUID = '44850DE5-5A93-43B2-AAC9-C455AF6047E4'
BASELINE_HASH = '6797ec95994fa8914af795059d6b85731ef8290674fdfc7ad533cbd65993c88a'
EXECUTABLE = 'Contents/MacOS/NootedGreen'


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def bundle_manifest(bundle):
    return {
        str(path.relative_to(bundle)): digest(path.read_bytes())
        for path in sorted(bundle.rglob('*')) if path.is_file()
    }


def disk_info():
    info = plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil', 'info', '-plist', str(MOUNT)]))
    require(
        info.get('DiskUUID') == PARTITION_UUID and info.get('MountPoint') == str(MOUNT)
        and info.get('Internal') is False and info.get('BusProtocol') == 'USB',
        'The expected external OpenCore partition is unavailable.',
    )
    return info


def replace_config(expected, replacement):
    require(CONFIG.read_bytes() == expected, 'OpenCore config changed. Stopping before replacement.')
    stage = CONFIG.with_name('config.plist.stage-bcs-2803-legacy-routing-v2')
    with stage.open('xb') as handle:
        try:
            handle.write(replacement)
            handle.flush()
            os.fsync(handle.fileno())
            require(stage.read_bytes() == replacement, 'Staged config verification failed.')
            require(CONFIG.read_bytes() == expected, 'OpenCore config changed while staging.')
            stage.replace(CONFIG)
        finally:
            stage.unlink(missing_ok=True)
    require(CONFIG.read_bytes() == replacement, 'OpenCore config readback failed.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('install', 'rollback', 'check'))
    action = parser.parse_args().action
    info = disk_info()
    original = (ROOT / 'rollback-config.plist').read_bytes()
    updated = (ROOT / 'candidate-config.plist').read_bytes()
    require(digest((BASELINE / EXECUTABLE).read_bytes()) == BASELINE_HASH,
            'The rollback driver differs from the running baseline.')
    result = json.loads((ROOT / 'candidate-build/result.json').read_text())
    manifest = bundle_manifest(SOURCE)
    require(manifest.get(EXECUTABLE) == result['sha256'], 'Candidate build hash mismatch.')
    original_entry = f'<string>{BASELINE.name}</string>'.encode()
    updated_entry = f'<string>{CANDIDATE.name}</string>'.encode()
    require(original.count(original_entry) == 1 and original.replace(original_entry, updated_entry, 1) == updated,
            'Unexpected configuration difference.')
    backup = OC / 'config.plist.bak-before-bcs-2803-legacy-routing-v2-20261114'

    if action == 'install':
        require(CONFIG.read_bytes() == original, 'OpenCore config differs from the recorded baseline.')
        if not backup.exists():
            with backup.open('xb') as handle:
                handle.write(original)
                handle.flush()
                os.fsync(handle.fileno())
        require(backup.read_bytes() == original, 'OpenCore backup verification failed.')
        if not CANDIDATE.exists():
            stage = CANDIDATE.with_name(CANDIDATE.name + '.stage')
            stage.mkdir()
            try:
                for name in manifest:
                    target = stage / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(SOURCE / name, target)
                require(bundle_manifest(stage) == manifest, 'Staged kext verification failed.')
                stage.rename(CANDIDATE)
            finally:
                if stage.exists():
                    shutil.rmtree(stage)
        require(bundle_manifest(CANDIDATE) == manifest, 'External kext readback failed.')
        subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(CANDIDATE)], check=True)
        replace_config(original, updated)
    elif action == 'rollback':
        require(backup.read_bytes() == original, 'OpenCore backup verification failed.')
        replace_config(updated, original)

    active = CONFIG.read_bytes()
    require(active in (original, updated), 'Active config differs from both verified versions.')
    if active == updated:
        require(backup.read_bytes() == original and bundle_manifest(CANDIDATE) == manifest,
                'External backup or kext readback failed.')
    receipt = {
        'device': info['DeviceIdentifier'],
        'partition_uuid': PARTITION_UUID,
        'active_config': str(CONFIG),
        'active_config_sha256': digest(active),
        'candidate_selected': active == updated,
        'backup_config': str(backup),
        'backup_config_sha256': digest(original),
        'candidate_kext': str(CANDIDATE),
        'candidate_uuid': result['module_uuid'],
        'candidate_manifest': manifest,
    }
    if action != 'check':
        RECEIPT.write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
