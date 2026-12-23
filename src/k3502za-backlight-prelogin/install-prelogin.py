"""Install the kernel F6 notification consumer and the existing backlight service."""

from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import plistlib
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parent
PROJECT = Path('/Users/a123456/Documents/k3502z 背光/macos-backlight')
EFI = Path('/private/tmp/k3502za-internal-efi/EFI/OC')
HELPER = Path('/usr/local/bin/kbl_helper')
APP = Path('/Users/a123456/Applications/ASUS键盘背光.app')
KEXT = EFI / 'Kexts/K3502ZABacklight.kext'
DAEMON = Path('/Library/LaunchDaemons/org.local.asus.k3502za-backlight-helper.plist')
SERVICE = 'system/org.local.asus.k3502za-backlight-helper'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def manifest(folder):
    return {str(path.relative_to(folder)): digest(path)
            for path in folder.rglob('*') if path.is_file()}


def identify():
    info = plistlib.loads(subprocess.check_output(
        ['/usr/sbin/diskutil', 'info', '-plist', 'disk0s10']))
    assert info['Internal'] and info['DiskUUID'].upper() == '9C84351A-3C37-40DE-897C-8AA97861A58B'
    assert info['MountPoint'] == '/private/tmp/k3502za-internal-efi'


def replace_file(source, target, uid, gid, mode=0o644):
    with TemporaryDirectory(prefix='.kbl-prelogin-', dir=target.parent) as tmp:
        staged = Path(tmp) / target.name
        with staged.open('xb') as stream:
            stream.write(source.read_bytes())
            stream.flush()
            os.fsync(stream.fileno())
        os.chown(staged, uid, gid)
        staged.chmod(mode)
        staged.replace(target)
    assert target.read_bytes() == source.read_bytes()


def helper_status():
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(2)
        connection.connect('/var/run/k3502za-backlight.sock')
        connection.sendall(b'STATUS\n')
        return connection.recv(256).decode().strip()


def start_helper():
    subprocess.run(['/bin/launchctl', 'bootstrap', 'system', str(DAEMON)], check=True)
    for _ in range(50):
        try:
            status = helper_status()
            if status.startswith('OK kext=1'):
                return status
        except OSError:
            pass
        time.sleep(0.1)
    raise RuntimeError('Backlight helper did not become ready')


def main():
    assert os.geteuid() == 0
    identify()
    config = (EFI / 'config.plist').read_bytes()
    assert sha256(config).hexdigest() == 'c03426b17fdfe51cbab7e3e99f9d6ff2d303b589264f105aa14d6e763e80b388'
    assert digest(HELPER) == '64ac8741c8d0c1cf65cd19a5dd13d0a5fac9cb5ffa0ea9cf74b53192c8cf3863'
    assert digest(APP / 'Contents/MacOS/ASUS键盘背光') == '0db922c1a3ae330840a57a7b60eb8424340deb988b9d1e969baeca8edabe9b07'
    assert digest(KEXT / 'Contents/MacOS/K3502ZABacklight') == 'bd252d0e3bb6fa831fc30169078be06fd5b312ed3ec7cea399f499c6d0484513'
    expected = json.loads((ROOT / 'source-before-sha256.json').read_text())
    for path, before in expected.items():
        target = PROJECT / path
        actual = digest(target) if target.exists() else None
        assert actual == before
    assert digest(ROOT / 'build/kbl_helper') == '798ba6d187bfc30db3fe0117970aa881f33e1ea89f54c2a6b26e0481d2d46bb0'
    assert digest(ROOT / 'build/K3502ZABacklight.kext/Contents/MacOS/K3502ZABacklight') == 'e72f3cc4388322e3189cac949d5ccad6111c661345fd2fbfc6695f8dddfb924b'
    assert digest(ROOT / 'build/ASUS键盘背光.app/Contents/MacOS/ASUS键盘背光') == 'f29248dadd788687fb50b55a60663fcc8d65e83ee5cf293252e98376f54ab297'
    for bundle in (ROOT / 'build/K3502ZABacklight.kext', ROOT / 'build/ASUS键盘背光.app'):
        subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(bundle)], check=True)

    backup = ROOT / f'backup-{datetime.now():%Y%m%d-%H%M%S}'
    backup.mkdir()
    shutil.copytree(PROJECT, backup / 'project')
    shutil.copytree(KEXT, backup / KEXT.name)
    shutil.copytree(APP, backup / APP.name)
    shutil.copy2(HELPER, backup / 'kbl_helper')
    (backup / 'config.plist').write_bytes(config)
    old_helper_status = helper_status()

    with TemporaryDirectory(prefix='.kbl-prelogin-', dir=KEXT.parent) as ktmp, \
            TemporaryDirectory(prefix='.kbl-prelogin-', dir=APP.parent) as atmp:
        new_kext = Path(ktmp) / KEXT.name
        new_app = Path(atmp) / APP.name
        shutil.copytree(ROOT / 'build' / KEXT.name, new_kext)
        shutil.copytree(ROOT / 'build' / APP.name, new_app)
        assert manifest(new_kext) == manifest(ROOT / 'build' / KEXT.name)
        assert manifest(new_app) == manifest(ROOT / 'build' / APP.name)
        old_kext = Path(ktmp) / 'previous.kext'
        old_app = Path(atmp) / 'previous.app'
        try:
            identify()
            assert (EFI / 'config.plist').read_bytes() == config
            subprocess.run(['/bin/launchctl', 'bootout', SERVICE], check=True)
            replace_file(ROOT / 'build/kbl_helper', HELPER, 0, 0, 0o755)
            new_helper_status = start_helper()
            KEXT.rename(old_kext)
            new_kext.rename(KEXT)
            APP.rename(old_app)
            new_app.rename(APP)
            for relative in expected:
                replace_file(ROOT / relative, PROJECT / relative, 501, 20)
            # Keep future builds and installs in the original project on this version.
            shutil.copytree(ROOT / 'build', PROJECT / 'build', dirs_exist_ok=True)
            for path in [APP, *APP.rglob('*'), PROJECT, *PROJECT.rglob('*')]:
                os.chown(path, 501, 20)
            subprocess.run(['/bin/sync'], check=True)
            assert (EFI / 'config.plist').read_bytes() == config
            assert manifest(KEXT) == manifest(ROOT / 'build' / KEXT.name)
            assert digest(HELPER) == digest(ROOT / 'build/kbl_helper')
        except BaseException:
            subprocess.run(['/bin/launchctl', 'bootout', SERVICE], capture_output=True, check=False)
            replace_file(backup / 'kbl_helper', HELPER, 0, 0, 0o755)
            if old_kext.exists():
                if KEXT.exists(): shutil.rmtree(KEXT)
                old_kext.rename(KEXT)
            if old_app.exists():
                if APP.exists(): shutil.rmtree(APP)
                old_app.rename(APP)
            for relative, before in expected.items():
                target = PROJECT / relative
                if before:
                    replace_file(backup / 'project' / relative, target, 501, 20)
                else:
                    target.unlink(missing_ok=True)
            shutil.copytree(backup / 'project/build', PROJECT / 'build', dirs_exist_ok=True)
            start_helper()
            raise

    for path in [backup, *backup.rglob('*')]:
        os.chown(path, 501, 20)
    receipt = {
        'partition_uuid': '9C84351A-3C37-40DE-897C-8AA97861A58B',
        'config_sha256': sha256(config).hexdigest(),
        'project': str(PROJECT), 'backup': str(backup),
        'kext_sha256': digest(KEXT / 'Contents/MacOS/K3502ZABacklight'),
        'helper_sha256': digest(HELPER),
        'app_sha256': digest(APP / 'Contents/MacOS/ASUS键盘背光'),
        'helper_status_before': old_helper_status,
        'helper_status_after': new_helper_status,
        'verification': 'build, signatures, existing state-machine self-test, kernel notification and helper simulations, dry-run socket and power tests; login-screen hardware test pending reboot',
    }
    receipt_file = ROOT / 'deployment.json'
    receipt_file.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    os.chown(receipt_file, 501, 20)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
