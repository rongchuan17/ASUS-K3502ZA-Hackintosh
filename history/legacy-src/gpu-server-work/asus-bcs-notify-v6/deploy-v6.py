#!/usr/bin/env python3
"""Deploy the verified v6 notification candidate and add its sole opt-in argument. No power operations."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import shutil
import subprocess

root = Path(__file__).resolve().parent
deployment = Path((root/'latest-deployment.txt').read_text().strip())
plan = json.loads((deployment/'plan.json').read_text())
efi = Path(plan['efi_root'])


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(folder):
    return {str(p.relative_to(folder)): digest(p)
            for p in sorted(folder.rglob('*')) if p.is_file()}


def replace(source, target):
    temporary = target.with_name('.'+target.name+'.bcs-v6-staging')
    if temporary.exists():
        raise RuntimeError('Unexpected staging file: '+str(temporary))
    try:
        shutil.copyfile(source, temporary)
        assert digest(temporary) == digest(source)
        with temporary.open('rb') as stream:
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()


assert manifest(efi) == plan['backup_manifest'], 'EFI changed after backup; stop'
assert manifest(deployment/'backup/EFI') == plan['backup_manifest']
stage = deployment/'stage'
assert manifest(stage/'NootedGreen.kext') == plan['candidate_manifest']
assert digest(stage/'config.plist') == plan['config_after_sha256']
subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(stage/'NootedGreen.kext')], check=True)
subprocess.run(['/usr/bin/plutil', '-lint', str(stage/'config.plist')], check=True)
binary_rel = 'OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'
targets = [(stage/'NootedGreen.kext/Contents/MacOS/NootedGreen', binary_rel),
           (stage/'config.plist', 'OC/config.plist')]
changed = []
try:
    for source, relative in targets:
        # Record rollback responsibility before the rename and verification.
        changed.append(relative)
        replace(source, efi/relative)
        assert digest(efi/relative) == digest(source)
    after = manifest(efi)
    expected = dict(plan['backup_manifest'])
    expected[binary_rel] = plan['candidate_sha256']
    expected['OC/config.plist'] = plan['config_after_sha256']
    assert after == expected, 'Unexpected EFI differences'
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(efi/'OC/Kexts/NootedGreen.kext')], check=True)
    subprocess.run(['/usr/bin/plutil', '-lint', str(efi/'OC/config.plist')], check=True)
except Exception:
    for relative in reversed(changed):
        replace(deployment/'backup/EFI'/relative, efi/relative)
    assert manifest(efi) == plan['backup_manifest'], 'Rollback verification failed'
    raise

report = {'status': 'deployed_to_disk', 'runtime_validated': False,
          'power_operation_performed': False, 'full_backup_verified': True,
          'time_local': datetime.datetime.now().isoformat(),
          'changed_efi_files': [relative for _, relative in targets],
          'after_manifest': after, 'candidate_uuid': plan['candidate_uuid'],
          'backup': str(deployment/'backup/EFI'),
          'rollback_v5': str(root/'ASUS-BCS-v6-notify/rollback-v5/NootedGreen.kext')}
(deployment/'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
print(json.dumps({k: v for k, v in report.items() if k != 'after_manifest'}, ensure_ascii=False, indent=2))
