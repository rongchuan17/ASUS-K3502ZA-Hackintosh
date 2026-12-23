"""Restore the two files changed by the S3 cache candidate."""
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

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def manifest():
    return {str(p.relative_to(EFI)): sha(p) for p in EFI.rglob('*') if p.is_file()}

def replace(path, data):
    fd, temporary = tempfile.mkstemp(prefix='.asus-s3flush-restore-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)

before = json.loads((ROOT / 'efi-before-manifest.json').read_text())
after = json.loads((ROOT / 'efi-after-manifest.json').read_text())
info = plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil', 'info', '-plist', str(VOLUME)]))
assert info['DiskUUID'] == '44850DE5-5A93-43B2-AAC9-C455AF6047E4' and info['BusProtocol'] == 'USB'
assert manifest() == after, 'EFI changed after installation'
backups = {'config.plist': ROOT / 'efi-before/config.plist', BINARY: ROOT / 'efi-before/NootedGreen'}
assert all(sha(path) == before[name] for name, path in backups.items())
candidate = {name: (EFI / name).read_bytes() for name in backups}
written = []
try:
    for name, backup in backups.items():
        replace(EFI / name, backup.read_bytes())
        written.append(name)
    assert manifest() == before
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str((EFI / BINARY).parents[2])], check=True)
    subprocess.run(['/usr/bin/plutil', '-lint', str(EFI / 'config.plist')], check=True)
except Exception:
    for name in reversed(written):
        replace(EFI / name, candidate[name])
    assert manifest() == after
    raise

record = {
    'restored_at': datetime.now(timezone(timedelta(hours=8))).isoformat(),
    'restored': True, 'changed': list(backups),
    'efi_matches_pretest_manifest': True, 'signature_verified': True,
    'takes_effect_after_next_boot': True, 'power_actions': [],
}
(ROOT / 'restore-receipt.json').write_text(json.dumps(record, indent=2) + '\n')
print(json.dumps(record, indent=2))
