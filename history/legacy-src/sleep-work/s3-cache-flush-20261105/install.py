"""Install the approved S3 cache candidate. No power actions."""
from pathlib import Path
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import plistlib
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
VOLUME = Path('/Volumes/OC')
EFI = VOLUME / 'EFI/OC'
BINARY = 'Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'
ARGUMENT = '-ngreenasuss3flush'
GUID = '7C436110-AB2A-4BBB-A880-FE41995C9F82'
RESCUE = VOLUME / 'ASUS-S3-FLUSH-ROLLBACK-20261105'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def manifest():
    return {str(p.relative_to(EFI)): sha(p) for p in EFI.rglob('*') if p.is_file()}

def replace(path, source):
    fd, temp = tempfile.mkstemp(prefix='.asus-s3flush-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as output:
            output.write(source.read_bytes())
            output.flush()
            os.fsync(output.fileno())
        assert sha(Path(temp)) == sha(source)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)

proof = json.loads((ROOT / 'verification.json').read_text())
expected = json.loads((ROOT / 'efi-before-manifest.json').read_text())
candidate = ROOT / 'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
config = ROOT / 'config.candidate.plist'
backups = {BINARY: ROOT / 'efi-before/NootedGreen', 'config.plist': ROOT / 'efi-before/config.plist'}
targets = {BINARY: candidate, 'config.plist': config}

info = plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil', 'info', '-plist', str(VOLUME)]))
assert info['DiskUUID'] == '44850DE5-5A93-43B2-AAC9-C455AF6047E4' and info['BusProtocol'] == 'USB'
assert sha(candidate) == proof['candidate_sha256']
assert all(sha(p) == expected[name] for name, p in backups.items())
old = plistlib.loads(backups['config.plist'].read_bytes())
new = plistlib.loads(config.read_bytes())
new_args = new['NVRAM']['Add'][GUID]['boot-args']
old_args = old['NVRAM']['Add'][GUID]['boot-args']
assert new_args.split() == old_args.split() + [ARGUMENT]
new['NVRAM']['Add'][GUID]['boot-args'] = old_args
assert new == old and 'boot-args' in old['NVRAM']['Delete'][GUID]
subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(candidate.parents[2])], check=True)
subprocess.run(['/usr/bin/plutil', '-lint', str(config)], check=True)
assert manifest() == expected, 'EFI changed since preparation'

# Leave a copy on the FAT partition for recovery even if macOS will not boot.
RESCUE.mkdir(exist_ok=True)
for name, src in backups.items():
    dest = RESCUE / src.name
    if not dest.exists():
        with dest.open('xb') as output:
            output.write(src.read_bytes())
            output.flush()
            os.fsync(output.fileno())
    assert sha(dest) == expected[name]
notes = RESCUE / 'RESTORE.txt'
if not notes.exists():
    notes.write_text(
        'To undo ASUS S3 cache-flush test, restore these files on the same UMaster partition:\n'
        '  config.plist -> EFI/OC/config.plist\n'
        '  NootedGreen -> EFI/OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen\n'
        'Keep all other files in place.\n'
    )
assert manifest() == expected, 'EFI changed while making recovery copies'

written = []
try:
    for name, source in targets.items():
        replace(EFI / name, source)
        written.append(name)
    after = manifest()
    assert after == {**expected, **{name: sha(src) for name, src in targets.items()}}
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str((EFI / BINARY).parents[2])], check=True)
    subprocess.run(['/usr/bin/plutil', '-lint', str(EFI / 'config.plist')], check=True)
except Exception:
    for name in reversed(written):
        replace(EFI / name, backups[name])
    assert manifest() == expected
    raise

record = {
    'installed_at': datetime.now(timezone(timedelta(hours=8))).isoformat(),
    'installed': True, 'module_uuid': proof['module_uuid'],
    'changed': list(targets), 'before': {n: expected[n] for n in targets},
    'after': {n: after[n] for n in targets},
    'boot_arg_added': ARGUMENT, 'other_efi_files_unchanged': True,
    'signature_verified': True, 'recovery_directory': str(RESCUE),
    'ordinary_boot_qualified': False, 'power_actions': [],
}
(ROOT / 'efi-after-manifest.json').write_text(json.dumps(after, indent=2) + '\n')
(ROOT / 'installation-receipt.json').write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(record, ensure_ascii=False, indent=2))
