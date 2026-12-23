#!/usr/bin/env python3
"""Install only the two dedicated bundles and their boot-args configuration."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
MOUNT = Path('/private/tmp/k3502za-bootargs-efi')
EFI = MOUNT / 'EFI'
CONFIG = EFI / 'OC/config.plist'
PARTITION_UUID = '9C84351A-3C37-40DE-897C-8AA97861A58B'
BACKUP = 'OC/config.plist.bak-before-builtin-defaults-20261122'
GUID = '7C436110-AB2A-4BBB-A880-FE41995C9F82'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def manifest(tree):
    return {str(p.relative_to(tree)): sha(p.read_bytes())
            for p in sorted(tree.rglob('*')) if p.is_file()}


def verify_identity():
    info = plistlib.loads(subprocess.check_output(
        ['/usr/sbin/diskutil', 'info', '-plist', 'disk0s10']))
    assert info['DiskUUID'].upper() == PARTITION_UUID
    assert info['MountPoint'] == str(MOUNT) and info['Internal'] is True


def write_config(old, new):
    assert CONFIG.read_bytes() == old, 'Config changed; refusing overwrite'
    stage = CONFIG.with_name('config.builtin-defaults.tmp')
    with stage.open('xb') as handle:
        handle.write(new)
        handle.flush()
        os.fsync(handle.fileno())
    assert CONFIG.read_bytes() == old
    os.replace(stage, CONFIG)
    os.sync()
    assert CONFIG.read_bytes() == new


def main():
    assert sys.argv[1:] in (['--apply'], ['--rollback'])
    verify_identity()
    old = (ROOT / 'config.before.plist').read_bytes()
    new = (ROOT / 'config.candidate.plist').read_bytes()
    validation = json.loads((ROOT / 'validation.json').read_text())
    before, candidate = plistlib.loads(old), plistlib.loads(new)
    check = plistlib.loads(new)
    check['NVRAM']['Add'][GUID]['boot-args'] = before['NVRAM']['Add'][GUID]['boot-args']
    for kind, name in validation['new_bundles'].items():
        entries = [x for x in check['Kernel']['Add'] if x.get('Enabled') and x['BundlePath'] == name]
        assert len(entries) == 1
        entries[0]['BundlePath'] = validation['baseline_bundles'][kind]
    assert check == before, 'Unexpected config changes'
    if sys.argv[1] == '--rollback':
        expected = json.loads((ROOT / 'efi-manifest.after.json').read_text())
        assert manifest(EFI) == expected, 'EFI changed after deployment; review first'
        write_config(new, old)
        receipt = {'action': 'rollback', 'config_sha256': sha(old),
                   'note': 'Original bundle paths restored; new unused bundles retained.'}
        filename = 'rollback.json'
    else:
        expected = json.loads((ROOT / 'efi-manifest.before.json').read_text())
        assert manifest(EFI) == expected, 'EFI changed since preparation; review first'
        assert CONFIG.read_bytes() == old
        staged_manifest = json.loads((ROOT / 'staged-kexts-manifest.json').read_text())
        assert manifest(ROOT / 'staged-kexts') == staged_manifest
        assert not (EFI / BACKUP).exists()
        (EFI / BACKUP).write_bytes(old)
        expected[BACKUP] = sha(old)
        for name in validation['new_bundles'].values():
            source = ROOT / 'staged-kexts' / name
            destination = EFI / 'OC/Kexts' / name
            stage = destination.with_name(name + '.staging')
            assert not stage.exists() and not destination.exists()
            shutil.copytree(source, stage)
            assert manifest(stage) == manifest(source)
            subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(stage)], check=True)
            os.rename(stage, destination)
            for relative, digest in manifest(source).items():
                expected['OC/Kexts/' + name + '/' + relative] = digest
        assert manifest(EFI) == expected, 'Unexpected file changes before config switch'
        for entry in candidate['Kernel']['Add']:
            if not entry.get('Enabled'):
                continue
            bundle = EFI / 'OC/Kexts' / entry['BundlePath']
            info = plistlib.loads((bundle / entry['PlistPath']).read_bytes())
            if entry['ExecutablePath']:
                assert (bundle / entry['ExecutablePath']).is_file()
            if entry['BundlePath'] in validation['new_bundles'].values():
                assert info['CFBundleIdentifier'] in ('com.StezzaPilot.NootedGreen', 'com.labrouss.S0ixStandby')
        write_config(old, new)
        expected['OC/config.plist'] = sha(new)
        actual = manifest(EFI)
        assert actual == expected, 'Unexpected EFI file changes after write'
        (ROOT / 'efi-manifest.after.json').write_text(json.dumps(actual, ensure_ascii=False, indent=2) + '\n')
        receipt = {'action': 'apply', 'config_sha256': sha(new),
                   'verified_efi_files': len(actual), 'new_bundles': validation['new_bundles'],
                   'boot_args': candidate['NVRAM']['Add'][GUID]['boot-args'],
                   'boot_arg_count': validation['after_count'], 'boot_arg_bytes': validation['after_bytes'],
                   'migrated_count': 35, 'original_bundles_retained': True,
                   'on_efi_backup': str(EFI / BACKUP)}
        filename = 'deployment.json'
    receipt.update({'time': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
                    'partition_uuid': PARTITION_UUID, 'nvram_written': False,
                    'reboot_performed': False, 'real_boot_and_sleep_validation': 'pending'})
    (ROOT / filename).write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
