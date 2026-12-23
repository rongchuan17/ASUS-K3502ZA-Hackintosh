#!/usr/bin/env python3
"""Stage and atomically install a client over the verified previous release."""

import argparse
import ctypes
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import plistlib
import stat
import subprocess
import tempfile
from typing import NamedTuple

BASE = Path(__file__).resolve().parent
RECEIPT = BASE / 'deployment.json'
MANIFEST = BASE / 'handoff-20261121/installed-manifest.json'
APP = Path('/Library/Application Support/ASUSFingerprintLogin/ASUS指纹登录.app')
BINARY = Path('Contents/MacOS/ASUS指纹登录')
PLIST = Path('Contents/Info.plist')
BUNDLE_FILES = (BINARY, PLIST, Path('Contents/_CodeSignature/CodeResources'))
OLD_HASH = 'b48619e73a6b212bd9f2306052073e50dd9c25f4605b5fbe949a8a828167b18c'
DIAGNOSTIC_HASH = '92b03cc8870cf12281564b89976b47c56df09115093c67c49346e578af720fb1'
SERVICE = '/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-service'
SERVICE_HASH = '765acbf70b99d9bcb7f73cff42c5ce42cd3b2e63e05291ed84d9f3e6ed30d3f0'


class Update(NamedTuple):
    version: str
    previous: str
    previous_hash: str
    candidate: Path

    @property
    def backup(self):
        return BASE / 'build' / f'backup-{self.previous}' / APP.name


DIAGNOSTIC = Update('1.0.5-ui-diagnostics', '1.0.4-ui-host', OLD_HASH, BASE / 'build/ui-diagnostics' / APP.name)
CONFIRM = Update('1.0.6-ui-confirm', DIAGNOSTIC.version, DIAGNOSTIC_HASH, BASE / 'build/ui-confirm' / APP.name)


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def read_file(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), 'rb') as source:
        require(stat.S_ISREG(os.fstat(source.fileno()).st_mode), f'Expected a regular file: {path}')
        return source.read()


def sha256(path):
    return hashlib.sha256(read_file(path)).hexdigest()


def verify_bundle(bundle, version, expected_hash=None):
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(bundle)], check=True)
    info = plistlib.loads(read_file(bundle / PLIST))
    require(info['CFBundleIdentifier'] == 'org.local.asus.ft9366-prelogin.app', 'Unexpected bundle identity')
    require(info['CFBundleExecutable'] == BINARY.name, 'Unexpected client binary name')
    require(info['CFBundleShortVersionString'] == version, f'Unexpected version at {bundle}')
    binary_hash = sha256(bundle / BINARY)
    require(expected_hash is None or binary_hash == expected_hash, f'Client hash mismatch at {bundle}')
    return binary_hash


def check_installation(update, expected_client):
    manifest = json.loads(MANIFEST.read_bytes())
    require(manifest[str(APP / BINARY)]['sha256'] == OLD_HASH, 'Unexpected original client hash')
    require(manifest[SERVICE]['sha256'] == SERVICE_HASH, 'Unexpected service hash')
    receipt = json.loads(RECEIPT.read_bytes())
    require(receipt['version'] == update.previous, f'Expected the {update.previous} deployment receipt')
    expected_previous = {path: item['sha256'] for path, item in manifest.items()}
    expected_previous[str(APP / BINARY)] = update.previous_hash
    require(receipt['files'] == expected_previous, 'Receipt differs from expected hashes')
    for name, entry in manifest.items():
        path = Path(name)
        info = path.lstat()
        expected = expected_client if path == APP / BINARY else entry['sha256']
        require(sha256(path) == expected, f'Installed file hash mismatch: {path}')
        require((info.st_uid, info.st_gid, oct(stat.S_IMODE(info.st_mode))) ==
                (entry['uid'], entry['gid'], entry['mode']), f'Installed file ownership or mode mismatch: {path}')
    return receipt


def copy_bundle(source, destination):
    for relative in BUNDLE_FILES:
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(read_file(source / relative))
        target.chmod(0o755 if relative == BINARY else 0o644)
    for directory in (destination, *(item for item in destination.rglob('*') if item.is_dir())):
        directory.chmod(0o755)


def prepare(update):
    check_installation(update, update.previous_hash)
    previous_version = update.previous.split('-', 1)[0]
    verify_bundle(APP, previous_version, update.previous_hash)
    if not update.backup.exists():
        copy_bundle(APP, update.backup)
    verify_bundle(update.backup, previous_version, update.previous_hash)
    print(verify_bundle(update.candidate, update.version.split('-', 1)[0]))


def swap(first, second):
    rename = ctypes.CDLL('/usr/lib/libSystem.B.dylib', use_errno=True).renameatx_np
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    at_fdcwd, rename_swap = -2, 0x00000002
    if rename(at_fdcwd, os.fsencode(first), at_fdcwd, os.fsencode(second), rename_swap):
        raise OSError(ctypes.get_errno(), 'Could not atomically exchange client bundles')


def install(update, expected_hash):
    require(os.geteuid() == 0, 'Installation requires native administrator authorization')
    check_installation(update, update.previous_hash)
    verify_bundle(update.backup, update.previous.split('-', 1)[0], update.previous_hash)
    version = update.version.split('-', 1)[0]
    root = APP.parent.lstat()
    require(stat.S_ISDIR(root.st_mode) and root.st_uid == 0 and not root.st_mode & 0o022,
            'Installed app parent must be a protected system directory')
    with tempfile.TemporaryDirectory(prefix='.ui-diagnostics-', dir=APP.parent) as staging:
        staged = Path(staging) / APP.name
        old_umask = os.umask(0o022)
        try:
            copy_bundle(update.candidate, staged)
        finally:
            os.umask(old_umask)
        for path in (staged, *staged.rglob('*')):
            os.chown(path, 0, 0)
        verify_bundle(staged, version, expected_hash)
        swap(APP, staged)
        try:
            verify_bundle(APP, version, expected_hash)
            check_installation(update, expected_hash)
        except BaseException:
            swap(APP, staged)
            raise
    print(f'Installed {update.version}: {expected_hash}')


def record(update, expected_hash):
    receipt = check_installation(update, expected_hash)
    verify_bundle(APP, update.version.split('-', 1)[0], expected_hash)
    receipt['files'][str(APP / BINARY)] = expected_hash
    receipt.update({
        'version': update.version,
        'updated_at': datetime.now().astimezone().isoformat(),
        'accessibility_verified': False,
        'accessibility_checks': {},
        'direct_entry_checks': {},
        'ui_actual_login_verified': False,
        'previous_client_backup': str(update.backup),
    })
    if update == DIAGNOSTIC:
        receipt['validation_scope'] = 'Installed bundle signature and hashes verified. LoginWindow UI capture pending.'
        receipt['prelogin_test'] = '1.0.4 failed actual LoginWindow submission. 1.0.5 is a read-only measurement build.'
        receipt['ui_diagnostics'] = {'writes_login_ui': False}
    else:
        receipt['validation_scope'] = 'Installed client signature and hashes verified. Real AXConfirm and desktop login tests pending.'
        receipt['prelogin_test'] = '1.0.6 installed; actual LoginWindow submission and successful desktop entry pending.'
        receipt['ui_fix'] = ('Require the frontmost Apple-signed SecurityAgent login window, target FocusedUser, and the same '
                             'locally focused UserPasswordTextField before writing and invoking its AXConfirm action.')
        receipt['ui_diagnostics'] = {
            'first_form_rejection': 'login_action_unrecognized',
            'global_focus_status': -25204,
            'app_focus_is_password': True,
            'password_settable': True,
            'observed_action': 'AXConfirm',
            'evidence': str(BASE / 'login-ui-diagnostics-20261121.log'),
        }
    with tempfile.NamedTemporaryFile(mode='w', dir=BASE, delete=False, encoding='utf-8') as output:
        json.dump(receipt, output, ensure_ascii=False, indent=2)
        output.write('\n')
    Path(output.name).replace(RECEIPT)
    print(f'Recorded {update.version}: {expected_hash}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm', action='store_true', help='update from diagnostics to the AXConfirm client')
    parser.add_argument('action', choices=('prepare', 'install', 'record'))
    parser.add_argument('candidate_sha256', nargs='?')
    args = parser.parse_args()
    update = CONFIRM if args.confirm else DIAGNOSTIC
    if args.action == 'prepare':
        prepare(update)
        return
    expected = args.candidate_sha256
    require(expected and len(expected) == 64 and all(char in '0123456789abcdef' for char in expected),
            'Supply the verified candidate SHA-256 from the prepare step')
    (install if args.action == 'install' else record)(update, expected)


if __name__ == '__main__':
    main()
