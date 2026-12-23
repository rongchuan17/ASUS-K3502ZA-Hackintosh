"""Stage or roll back the K3502ZA DSP boot test on the external OpenCore USB."""
import argparse
import hashlib
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parent
volume = Path('/Volumes/OC')
oc = volume / 'EFI/OC'
config = oc / 'config.plist'
backup = oc / 'config.plist.bak-before-k3502za-dmic-coreaudio-20261114'
source = root / 'TGLDmicCoreAudio.kext'
target = oc / 'Kexts/TGLDmicCoreAudio.kext'
original = (root / 'rollback-config.plist').read_bytes()
updated = (root / 'candidate-config.plist').read_bytes()


def require(condition, error):
    if not condition:
        raise SystemExit(error)


def manifest(bundle):
    return {
        path.relative_to(bundle): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in bundle.rglob('*') if path.is_file()
    }


def change_config(expected, replacement):
    with tempfile.NamedTemporaryFile(prefix='config.dmic-', dir=oc, delete=False) as out:
        stage = Path(out.name)
        try:
            out.write(replacement)
            out.flush()
            os.fsync(out.fileno())
            require(stage.read_bytes() == replacement, 'Staged config mismatch.')
            require(config.read_bytes() == expected, 'External config changed during staging.')
            stage.replace(config)
        finally:
            stage.unlink(missing_ok=True)
    require(config.read_bytes() == replacement, 'External config readback mismatch.')


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('action', choices=('install', 'rollback', 'check'))
action = parser.parse_args().action
info = plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil', 'info', '-plist', str(volume)]))
require(
    info.get('DiskUUID') == '44850DE5-5A93-43B2-AAC9-C455AF6047E4'
    and info.get('MountPoint') == str(volume)
    and info.get('Internal') is False
    and info.get('BusProtocol') == 'USB',
    'Expected external OpenCore USB volume is unavailable.',
)

active = config.read_bytes()
require(active in (original, updated), 'External config differs from both saved versions.')
if action == 'install':
    expected = manifest(source)
    require(expected and (source / 'Contents/MacOS/TGLDmic').is_file(), 'Missing built driver.')
    if not backup.exists():
        require(active == original, 'Original external config is unavailable.')
        with backup.open('xb') as out:
            out.write(original)
            out.flush()
            os.fsync(out.fileno())
    require(backup.read_bytes() == original, 'Backup readback mismatch.')
    if not target.exists():
        with tempfile.TemporaryDirectory(prefix='dmic-stage-', dir=target.parent) as work:
            stage = Path(work) / target.name
            shutil.copytree(source, stage)
            require(manifest(stage) == expected, 'Staged driver mismatch.')
            stage.rename(target)
    require(manifest(target) == expected, 'External driver readback mismatch.')
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(target)], check=True)
    if active == original:
        change_config(original, updated)
elif action == 'rollback' and active == updated:
    require(backup.read_bytes() == original, 'Backup readback mismatch.')
    change_config(updated, original)

active = config.read_bytes()
if active == updated:
    require(backup.read_bytes() == original and manifest(target) == manifest(source),
            'Installed driver or backup readback mismatch.')
print(f'{info["DeviceIdentifier"]}: {"Core Audio microphone" if active == updated else "stereo DMIC capture test"}')
print(f'config SHA-256: {hashlib.sha256(active).hexdigest()}')
