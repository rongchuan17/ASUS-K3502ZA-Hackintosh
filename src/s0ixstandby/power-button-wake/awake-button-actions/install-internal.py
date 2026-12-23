"""Install the power button actions and their system shutdown helper."""

from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
from tempfile import TemporaryDirectory


BUILD = Path(__file__).resolve().parent
MOUNT = Path('/private/tmp/k3502za-internal-efi')
CONFIG = MOUNT / 'EFI/OC/config.plist'
PARTITION = '9C84351A-3C37-40DE-897C-8AA97861A58B'
KEXT_NAME = 'S0ixStandbyButtonActions.kext'
KEXT_SOURCE = BUILD / 'build/Release/S0ixStandby.kext'
KEXT_TARGET = CONFIG.parent / 'Kexts' / KEXT_NAME
HELPER = Path('/Library/PrivilegedHelperTools/com.k3502za.power-button')
DAEMON = Path('/Library/LaunchDaemons/com.k3502za.power-button.plist')
SERVICE = 'system/com.k3502za.power-button'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def identify():
    info = plistlib.loads(subprocess.check_output(
        ['/usr/sbin/diskutil', 'info', '-plist', 'disk0s10']))
    assert info['Internal'] and info['DiskUUID'].upper() == PARTITION
    assert info['MountPoint'] == str(MOUNT)


def manifest(folder):
    return {str(path.relative_to(folder)): digest(path)
            for path in sorted(folder.rglob('*')) if path.is_file()}


def write_new(path, data, mode=0o644):
    with path.open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    path.chmod(mode)
    assert path.read_bytes() == data


def install_root_file(path, source, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.power-button-', dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        write_new(staged, source.read_bytes(), mode)
        os.chown(staged, 0, 0)
        staged.replace(path)


def main():
    assert os.geteuid() == 0
    identify()
    original = CONFIG.read_bytes()
    candidate = (BUILD / 'config.plist').read_bytes()
    assert original == (BUILD / 'config.before.plist').read_bytes()
    assert sha256(original).hexdigest() == 'd6238a1f61cdd6d29d3154b198e0cb00be59bdacd4ef360ba48bfad6c4b291e2'
    assert sha256(candidate).hexdigest() == 'c03426b17fdfe51cbab7e3e99f9d6ff2d303b589264f105aa14d6e763e80b388'
    assert digest(KEXT_SOURCE / 'Contents/MacOS/S0ixStandby') == 'a1c94a5a94fc80000de1ccba617d3c8b350657330d323348a3ce10f0901498ca'
    assert digest(BUILD / 'power-button-service') == '67d708b63b83b1b26073cdb501535159369015a58764e630d4968d72d035449b'
    assert digest(BUILD / 'com.k3502za.power-button.plist') == '5bcedafecec14d60cfd045a2efb52b456f90d22d8b25b7d9cceb354c72f204ad'
    assert not HELPER.exists() and not DAEMON.exists() and not KEXT_TARGET.exists()
    backup = CONFIG.with_name(f'config.plist.bak-before-button-actions-{datetime.now():%Y%m%d-%H%M%S}')

    try:
        install_root_file(HELPER, BUILD / 'power-button-service', 0o755)
        install_root_file(DAEMON, BUILD / 'com.k3502za.power-button.plist', 0o644)
        subprocess.run([str(HELPER), '--check'], check=True)
        subprocess.run(['/bin/launchctl', 'bootstrap', 'system', str(DAEMON)], check=True)
        subprocess.run(['/bin/launchctl', 'kickstart', SERVICE], check=True)
        status = subprocess.check_output(['/bin/launchctl', 'print', SERVICE], text=True)
        assert 'state = running' in status and str(HELPER) in status
        with TemporaryDirectory(prefix='.button-actions-', dir=CONFIG.parent) as tmp:
            stage = Path(tmp)
            shutil.copytree(KEXT_SOURCE, stage / KEXT_NAME)
            assert manifest(stage / KEXT_NAME) == manifest(KEXT_SOURCE)
            write_new(stage / 'config.plist', candidate)
            identify()
            assert CONFIG.read_bytes() == original
            write_new(backup, original)
            (stage / KEXT_NAME).rename(KEXT_TARGET)
            (stage / 'config.plist').replace(CONFIG)
        subprocess.run(['/bin/sync'], check=True)
        identify()
        assert CONFIG.read_bytes() == candidate and backup.read_bytes() == original
        assert manifest(KEXT_TARGET) == manifest(KEXT_SOURCE)
    except BaseException:
        if CONFIG.read_bytes() == candidate:
            with TemporaryDirectory(prefix='.button-restore-', dir=CONFIG.parent) as tmp:
                restored = Path(tmp) / 'config.plist'
                write_new(restored, original)
                restored.replace(CONFIG)
        subprocess.run(['/bin/launchctl', 'bootout', SERVICE], capture_output=True, check=False)
        DAEMON.unlink(missing_ok=True)
        HELPER.unlink(missing_ok=True)
        if KEXT_TARGET.exists():
            shutil.rmtree(KEXT_TARGET)
        raise

    # Remove the inactive session helper left by the unsuccessful authorization check.
    inactive_helper = Path('/Users/a123456/Library/Application Support/K3502ZAPowerButton/power-button-session')
    if inactive_helper.is_file() and digest(inactive_helper) == 'adc7081ee71708f4f245a541b20fdd43517bf86c2a5883da4f22c1b8f808b505':
        inactive_helper.unlink()
        if not any(inactive_helper.parent.iterdir()):
            inactive_helper.parent.rmdir()

    receipt = {
        'partition_uuid': PARTITION,
        'config_sha256': sha256(candidate).hexdigest(),
        'backup': str(backup),
        'backup_sha256': sha256(original).hexdigest(),
        'kext': KEXT_NAME,
        'kext_files': manifest(KEXT_TARGET),
        'system_helper': str(HELPER),
        'system_helper_sha256': digest(HELPER),
        'launch_daemon': str(DAEMON),
        'launch_daemon_sha256': digest(DAEMON),
        'threshold_ms': {'sleep': 500, 'shutdown': 2000},
        'trigger': 'button release',
        'verification': 'build, duration and notification simulations, signatures, ocvalidate, running system helper; physical gestures pending reboot',
    }
    receipt_path = BUILD / 'internal-deployment.json'
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    os.chown(receipt_path, 501, 20)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
