#!/usr/bin/env python3
"""Install the reviewed tool-only EFI after explicit user authorization.

Full verified backup goes to the workspace. Only five added files and the
two-setting menu config change are written; existing binaries stay identical.
No sleep, restart, logout, display-off, panic, pmset or live NVRAM operations.
"""
import datetime
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import uuid
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
PARTITION = '44850DE5-5A93-43B2-AAC9-C455AF6047E4'
PACKAGE = ROOT / 'export/ASUS-K3502ZA-PrebootCapture-v1'
stamp = datetime.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S')
OUT = ROOT / ('install-' + stamp)
OUT.mkdir()
verification = json.loads((PACKAGE / 'verification.json').read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(folder):
    result = {}
    for path in sorted(folder.rglob('*')):
        if path.is_symlink():
            raise RuntimeError('Unexpected symlink: ' + str(path))
        if path.is_file():
            result[str(path.relative_to(folder))] = digest(path)
    return result


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def partition_info():
    result = subprocess.run(['/usr/sbin/diskutil', 'info', '-plist', PARTITION], capture_output=True, check=True, timeout=30)
    info = plistlib.loads(result.stdout)
    assert info['DiskUUID'] == PARTITION and info['BusProtocol'] == 'USB'
    assert info.get('WritableVolume') and info.get('MountPoint')
    return info


def replace_verified(source, target):
    temporary = target.with_name('.asus-sleep-stage-' + uuid.uuid4().hex)
    try:
        shutil.copyfile(source, temporary)
        assert digest(temporary) == digest(source)
        with temporary.open('rb') as stream:
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        assert digest(target) == digest(source)
    finally:
        if temporary.exists():
            temporary.unlink()


info = partition_info()
efi = Path(info['MountPoint']) / 'EFI'
before = manifest(efi)
candidate = manifest(PACKAGE / 'EFI')
assert before == verification['baseline_manifest'], 'Physical EFI differs from reviewed baseline; stop'
assert candidate == verification['candidate_manifest'], 'Candidate payload changed; stop'
assert verification['changed_efi_files'] == ['OC/config.plist']
assert len(verification['added_efi_files']) == 5
assert candidate['OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'] == before['OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen']
assert shutil.disk_usage(efi).free >= 8 * 1024 * 1024 + sum((PACKAGE / 'EFI' / rel).stat().st_size for rel in verification['added_efi_files'])
save('partition-before.json', info)
save('manifest-before.json', before)
backup = OUT / 'backup/EFI'
shutil.copytree(efi, backup, copy_function=shutil.copyfile)
assert manifest(backup) == before, 'Full local backup failed verification'
save('backup-manifest.json', manifest(backup))
assert manifest(efi) == before, 'EFI changed while backing up; stop'
second_info = partition_info()
assert second_info['MountPoint'] == info['MountPoint'] and second_info['DeviceIdentifier'] == info['DeviceIdentifier']

added_written = []
created_directories = []
config_attempted = False
try:
    for relative in verification['added_efi_files']:
        source, target = PACKAGE / 'EFI' / relative, efi / relative
        assert not target.exists(), 'New target unexpectedly exists: ' + relative
        missing = []
        parent = target.parent
        while not parent.exists():
            missing.append(parent)
            parent = parent.parent
        for parent in reversed(missing):
            parent.mkdir()
            created_directories.append(parent)
        # Record rollback responsibility before the rename.
        added_written.append(relative)
        replace_verified(source, target)
    expected_with_old_config = dict(candidate)
    expected_with_old_config['OC/config.plist'] = before['OC/config.plist']
    assert manifest(efi) == expected_with_old_config, 'Unexpected pre-config changes'
    config_attempted = True
    replace_verified(PACKAGE / 'EFI/OC/config.plist', efi / 'OC/config.plist')
    assert manifest(efi) == candidate, 'Installed EFI does not equal the reviewed export'
    result = subprocess.run(['/usr/bin/plutil', '-lint', str(efi / 'OC/config.plist')], capture_output=True, text=True, timeout=15)
    (OUT / 'plutil.txt').write_text(result.stdout + result.stderr)
    assert result.returncode == 0
    os.sync()
except Exception as error:
    rollback_errors = []
    if config_attempted:
        try:
            current_hash = digest(efi / 'OC/config.plist')
            assert current_hash in [before['OC/config.plist'], candidate['OC/config.plist']], 'Config changed externally; preserve it for review'
            replace_verified(backup / 'OC/config.plist', efi / 'OC/config.plist')
        except Exception as failure:
            rollback_errors.append(str(failure))
    for relative in reversed(added_written):
        target = efi / relative
        try:
            if target.exists():
                assert digest(target) == candidate[relative], 'Added target changed externally; preserve: ' + relative
                target.unlink()
        except Exception as failure:
            rollback_errors.append(str(failure))
    for parent in reversed(created_directories):
        try:
            parent.rmdir()
        except OSError:
            pass
    restored = manifest(efi) == before
    save('failure.json', {'error': str(error), 'rollback_errors': rollback_errors, 'baseline_restored': restored})
    raise

record = {
    'installed_local': datetime.datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
    'status': 'tool EFI installed to disk; ordinary boot qualification pending',
    'partition_uuid': PARTITION, 'device_at_install': info['DeviceIdentifier'], 'efi': str(efi),
    'full_backup': str(backup), 'backup_verified': True,
    'all_installed_files_match_reviewed_export': True, 'installed_files': len(candidate),
    'changed_existing_files': ['OC/config.plist'], 'added_files': verification['added_efi_files'],
    'existing_binaries_and_bcs_v9_unchanged': True, 'boot_args_unchanged': True,
    'config_sha256_before': before['OC/config.plist'], 'config_sha256_after': candidate['OC/config.plist'],
    'ng_sha256': candidate['OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'],
    'ng_uuid': 'FDC78ED0-A570-377B-ABE7-4048557E38ED',
    'power_actions': [], 'pmset_changes': [], 'system_driver_changes': [],
    'runtime_tool_validated': False,
}
save('installation.json', record)
save('manifest-after.json', manifest(efi))
(ROOT / 'latest-installation.txt').write_text(str(OUT) + '\n')
stored = Path(info['MountPoint']) / 'ASUS-SleepCapture-v1-20261031'
if stored.is_dir():
    (stored / '安装状态.json').write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
    old_notice = stored / '尚未安装.txt'
    if old_notice.exists():
        old_notice.unlink()
    (stored / '已安装-尚未重启.txt').write_text('取证工具版EFI已安装，未自动重启或测试睡眠。\n当前BCS v9及所有原有二进制未变。\n下一次由用户手动启动时选择ASUS Sleep Evidence - UEFI Shell，先按说明验证普通启动取证通道。\n')
state_path = ROOT.parent / 'current-status.json'
state = json.loads(state_path.read_text())
state.update({'physical_efi_installed': True, 'tool_installation': str(OUT / 'installation.json'),
              'tool_runtime_qualified': False, 'installation_power_actions': [],
              'next': 'User manually boots and qualifies the UEFI tool; do not trigger reboot, sleep or panic.'})
state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(record, ensure_ascii=False, indent=2))
