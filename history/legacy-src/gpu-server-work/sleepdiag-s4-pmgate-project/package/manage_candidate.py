"""Guarded S4 install/S2 rollback. Default is read-only check.

No reboot, sleep, display, wake, NVRAM, config or pmset writes.
An explicit user-approved round is required before using --apply.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import uuid
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
OC = Path('/Volumes/OC/EFI/OC')
ACTIVE = OC / 'Kexts/NootedGreen.kext'
CONFIG = OC / 'config.plist'
IDENTITY = json.loads((HERE / 'identity.json').read_text())

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def bundle(path):
    if not path.is_dir():
        return {}
    if any(p.is_symlink() for p in path.rglob('*')):
        raise RuntimeError('Unexpected symlink in bundle; refusing mutation')
    return {str(p.relative_to(path)): digest(p) for p in sorted(path.rglob('*')) if p.is_file()}

def check():
    if digest(CONFIG) != IDENTITY['config_sha256']:
        raise RuntimeError('Daily config hash changed; refusing overwrite or install')
    for name, field in [('candidate-S4', 'candidate'), ('rollback-S2', 'rollback')]:
        path = HERE / name / 'NootedGreen.kext'
        if bundle(path) != IDENTITY[field]:
            raise RuntimeError(name + ' bundle does not match saved manifest')
        subprocess.run(['codesign', '--verify', '--strict', str(path)], check=True)
    actual = bundle(ACTIVE)
    if actual == IDENTITY['rollback']:
        return 'S2'
    if actual == IDENTITY['candidate']:
        return 'S4'
    raise RuntimeError('Active bundle is neither captured S2 nor this exact S4; refusing mutation')

def apply(action):
    if action == 'install' and (HERE / 'WITHDRAWN.json').exists():
        raise RuntimeError('This S4 candidate is withdrawn; installation/repeat tests are blocked')
    state = check()
    desired = 'S4' if action == 'install' else 'S2'
    if state == desired:
        print('Already on disk:', desired, '(does not prove current kernel load)')
        return
    payload = HERE / ('candidate-S4' if desired == 'S4' else 'rollback-S2') / 'NootedGreen.kext'
    expected = IDENTITY['candidate' if desired == 'S4' else 'rollback']
    suffix = uuid.uuid4().hex
    stage = ACTIVE.parent / ('.NootedGreen-stage-' + suffix)
    saved = ACTIVE.parent / ('.NootedGreen-before-' + desired + '-' + suffix)
    shutil.copytree(payload, stage)
    try:
        if bundle(stage) != expected:
            raise RuntimeError('Staging copy hash mismatch')
        subprocess.run(['codesign', '--verify', '--strict', str(stage)], check=True)
        if check() != state:
            raise RuntimeError('Active bundle changed during staging')
        os.rename(ACTIVE, saved)
        try:
            os.rename(stage, ACTIVE)
        except BaseException:
            os.rename(saved, ACTIVE)
            raise
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    if bundle(ACTIVE) != expected:
        raise RuntimeError('Post-install verification failed; saved prior bundle remains at ' + str(saved))
    record = {'time_local': datetime.datetime.now(ZoneInfo('America/Los_Angeles')).isoformat(),
              'action': action, 'disk_state': desired, 'saved_previous_bundle': str(saved),
              'config_sha256': digest(CONFIG), 'reboot_requested': False,
              'power_test_requested': False, 'current_kernel_load_verified': False}
    (HERE / ('installation.json' if desired == 'S4' else 'rollback-completed.json')).write_text(json.dumps(record, indent=2))
    print(json.dumps(record, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', choices=['check', 'install', 'rollback'], default='check')
    parser.add_argument('--apply', action='store_true', help='mutate only after explicit per-round user authorization')
    args = parser.parse_args()
    if args.action == 'check':
        print('Verified disk state:', check(), '; no files changed')
    elif not args.apply:
        parser.error('Mutation requires --apply and explicit per-round user authorization')
    else:
        apply(args.action)
