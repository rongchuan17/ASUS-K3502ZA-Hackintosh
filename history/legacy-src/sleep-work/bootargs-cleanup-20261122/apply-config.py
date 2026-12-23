#!/usr/bin/env python3
"""Apply or roll back this boot-args-only change with identity/hash guards."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import os
import plistlib
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
AUDIT = json.loads((ROOT / 'audit.json').read_text())
TARGET = Path(AUDIT['target'])
GUID = '7C436110-AB2A-4BBB-A880-FE41995C9F82'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    assert sys.argv[1:] in (['--apply'], ['--rollback'])
    rollback = sys.argv[1] == '--rollback'
    info = plistlib.loads(subprocess.check_output(
        ['/usr/sbin/diskutil', 'info', '-plist', AUDIT['device']]))
    assert info['DiskUUID'].upper() == AUDIT['partition_uuid']
    assert info['MountPoint'] == str(TARGET.parents[2])
    assert info['Internal'] is True
    old = (ROOT / ('config.candidate.plist' if rollback else 'config.before.plist')).read_bytes()
    new = (ROOT / ('config.before.plist' if rollback else 'config.candidate.plist')).read_bytes()
    assert sha(old) == AUDIT['config_after_sha256' if rollback else 'config_before_sha256']
    assert sha(new) == AUDIT['config_before_sha256' if rollback else 'config_after_sha256']
    before = plistlib.loads(old)
    check = plistlib.loads(new)
    check['NVRAM']['Add'][GUID]['boot-args'] = before['NVRAM']['Add'][GUID]['boot-args']
    assert check == before
    assert TARGET.read_bytes() == old, 'Config changed since backup; refusing to overwrite'
    baseline = json.loads((ROOT / 'efi-manifest.before.json').read_text())
    expected = dict(baseline)
    if rollback:
        expected['OC/config.plist'] = sha(old)
    tree = TARGET.parents[1]
    actual = {str(p.relative_to(tree)): sha(p.read_bytes())
              for p in sorted(tree.rglob('*')) if p.is_file()}
    assert actual == expected, 'EFI changed since backup; review before writing'
    temporary = TARGET.with_name('config.bootargs-cleanup.tmp')
    assert not temporary.exists()
    with temporary.open('xb') as handle:
        handle.write(new)
        handle.flush()
        os.fsync(handle.fileno())
    assert TARGET.read_bytes() == old
    os.replace(temporary, TARGET)
    os.sync()
    assert TARGET.read_bytes() == new
    actual = {str(p.relative_to(tree)): sha(p.read_bytes())
              for p in sorted(tree.rglob('*')) if p.is_file()}
    expected['OC/config.plist'] = sha(new)
    assert actual == expected, 'Unexpected EFI file difference after write'
    receipt = {
        'time': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
        'action': 'rollback' if rollback else 'apply',
        'target': str(TARGET), 'partition_uuid': info['DiskUUID'],
        'config_sha256': sha(new), 'verified_efi_files': len(actual),
        'changed_files': ['OC/config.plist'],
        'only_structural_change': AUDIT['only_structural_change'],
        'boot_args': plistlib.loads(new)['NVRAM']['Add'][GUID]['boot-args'],
        'nvram_written': False, 'reboot_performed': False,
    }
    (ROOT / ('rollback.json' if rollback else 'deployment.json')).write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
