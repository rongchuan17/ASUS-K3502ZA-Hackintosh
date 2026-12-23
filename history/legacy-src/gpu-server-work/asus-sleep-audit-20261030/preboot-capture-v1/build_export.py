#!/usr/bin/env python3
"""Build a tool-only full EFI export from the verified v9 backup.

Reads the physical source only for hash checks. No writes outside this directory,
no mounts, firmware writes, driver changes, configuration application or power actions.
"""
import datetime
import hashlib
import json
import plistlib
import shutil
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
AUDIT = ROOT.parent
BASE = AUDIT / 'umaster-baseline-20261030-215955'
REF = AUDIT / 'capture-channel-audit/reference'
NAME = 'ASUS-K3502ZA-PrebootCapture-v1'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(folder):
    result = {}
    for path in sorted(folder.rglob('*')):
        if path.is_symlink():
            raise RuntimeError('Unexpected symlink: ' + str(path))
        if path.is_file():
            result[str(path.relative_to(folder))] = sha(path)
    return result


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def script(label):
    folder = 'CAP-' + label
    lines = [
        '@echo -off',
        'if not exist ASUS-SleepCapture-v1.id then',
        '  echo STOP: cd to EFI\\ASUS-SleepCapture on the intended USB first.',
        '  exit /b 1',
        'endif',
        f'if exist {folder} then',
        f'  echo STOP: {folder} already exists. Existing evidence is preserved.',
        '  exit /b 1',
        'endif',
        f'mkdir {folder}',
        f'if not exist {folder} then',
        '  echo STOP: capture directory could not be created.',
        '  exit /b 1',
        'endif',
        f'echo ASUS-SleepCapture-v1 {label} > {folder}\\context.txt',
        f'echo Firmware clock timezone is not assumed. >> {folder}\\context.txt',
        f'date >> {folder}\\context.txt',
        f'time >> {folder}\\context.txt',
        f'ver > {folder}\\shell-version.txt',
        f'map > {folder}\\device-map.txt',
        f'vol > {folder}\\volume.txt',
    ]
    targets = {
        'failure-string': 'SleepWakeFailureString',
        'failure-panic': 'SleepWakeFailurePanic',
        'sleepwake-chunks': 'sleepwake_diags*',
        'panic-info': 'AAPL,PanicInfo*',
        'wake-failure': 'wake-failure',
        'boot-current': 'BootCurrent',
        'boot-args': 'boot-args',
    }
    for name, pattern in targets.items():
        lines += [f'dmpstore "{pattern}" -all -s {folder}\\{name}.bin > {folder}\\{name}.log',
                  f'echo %lasterror% > {folder}\\{name}.status']
    lines += [f'echo All command attempts reached the end. This does not assert data was present. > {folder}\\COMPLETE.txt',
              f'echo Capture attempts saved to {folder}. Empty sleep variables can be normal.',
              'echo No sleep, reboot, variable restore or variable delete was requested.',
              'echo Type exit to return to OpenCore when you are ready.',
              'exit /b 0']
    return '\r\n'.join(lines) + '\r\n'


def diff_values(left, right, prefix=''):
    if isinstance(left, dict) and isinstance(right, dict):
        result = []
        for key in sorted(set(left) | set(right)):
            path = prefix + '/' + key
            if key not in left or key not in right:
                result.append(path)
            else:
                result += diff_values(left[key], right[key], path)
        return result
    return [] if left == right else [prefix]


def validate_script(text):
    allowed = {'@echo', 'echo', 'if', 'endif', 'exit', 'mkdir', 'date', 'time', 'ver', 'map', 'vol', 'dmpstore'}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        command = line.split()[0].lower()
        assert command in allowed, line
        if command == 'exit':
            assert line in ['exit /b 0', 'exit /b 1']
        if command == 'dmpstore':
            tokens = line.split()
            assert '-s' in tokens and '-all' in tokens
            assert not any(token in ['-d', '-l', '-sfo'] for token in tokens)
        if command in ['date', 'time', 'map', 'vol', 'ver']:
            # No setting arguments; only redirection follows the command.
            assert line.split()[1] in ['>', '>>'], line


def main():
    export = ROOT / 'export'
    export.mkdir(exist_ok=True)
    target = export / NAME
    if target.exists():
        raise RuntimeError('Export already exists; preserve it and choose a new version')
    baseline = BASE / 'EFI'
    physical = Path('/Volumes/OC/EFI')
    baseline_files = inventory(baseline)
    physical_before = inventory(physical)
    assert physical_before == baseline_files, 'Physical EFI changed since the verified backup; stop'
    with tempfile.TemporaryDirectory(prefix='build-', dir=ROOT) as temp:
        package = Path(temp) / NAME
        efi = package / 'EFI'
        shutil.copytree(baseline, efi)
        tool = efi / 'OC/Tools/OpenShell.efi'
        tool.parent.mkdir(exist_ok=True)
        tool_source = REF / 'oc-1.0.7/X64/EFI/OC/Tools/OpenShell.efi'
        raw_tool = tool_source.read_bytes()
        pe = struct.unpack_from('<I', raw_tool, 0x3c)[0]
        assert raw_tool[:2] == b'MZ' and raw_tool[pe:pe+6] == b'PE\0\0\x64\x86'
        assert struct.unpack_from('<H', raw_tool, pe+24+68)[0] == 10, 'Not an EFI application'
        shutil.copyfile(tool_source, tool)
        config_path = efi / 'OC/config.plist'
        original = plistlib.loads(config_path.read_bytes())
        config = plistlib.loads(config_path.read_bytes())
        assert not config['Misc']['Tools'], 'Unexpected existing tool entries; review first'
        config['Misc']['Tools'] = [{
            'Arguments': '-nostartup', 'Auxiliary': False,
            'Comment': 'Manual read-only sleep evidence export; no automatic capture',
            'Enabled': True, 'Flavour': 'OpenShell:UEFIShell:Shell',
            'FullNvramAccess': False, 'Name': 'ASUS Sleep Evidence - UEFI Shell',
            'Path': 'OpenShell.efi', 'RealPath': False, 'TextMode': True}]
        config['Misc']['Boot']['Timeout'] = 0
        assert diff_values(original, config) == ['/Misc/Boot/Timeout', '/Misc/Tools']
        config_path.write_bytes(plistlib.dumps(config, sort_keys=False))
        capture = efi / 'ASUS-SleepCapture'
        capture.mkdir()
        (capture / 'ASUS-SleepCapture-v1.id').write_text('ASUS K3502ZA manual evidence export v1\n')
        for label, filename in [('PRECHECK', 'capture-precheck.nsh'), ('FAILURE', 'capture-failure.nsh')]:
            body = script(label)
            validate_script(body)
            (capture / filename).write_bytes(body.encode('ascii'))
        identity = json.loads((BASE / 'verification.json').read_text())
        save(capture / 'baseline-identity.json', {key: identity[key] for key in ['partition_uuid', 'ng_uuid', 'ng_sha256', 'config_sha256']})
        shutil.copyfile(ROOT / 'decode_capture.py', package / 'decode_capture.py')
        shutil.copyfile(ROOT / '使用说明.md', package / '使用说明.md')
        shutil.copyfile(ROOT / '计时器审计与取证边界.md', package / '计时器审计与取证边界.md')
        shutil.copyfile(BASE / 'UMaster-current-EFI-rollback.zip', package / 'UMaster-BCS-v9-完整回退EFI.zip')
        files = inventory(efi)
        changed = [name for name in baseline_files if baseline_files[name] != files.get(name)]
        added = sorted(set(files) - set(baseline_files))
        assert changed == ['OC/config.plist'], changed
        assert added == sorted(['OC/Tools/OpenShell.efi', 'ASUS-SleepCapture/ASUS-SleepCapture-v1.id', 'ASUS-SleepCapture/baseline-identity.json', 'ASUS-SleepCapture/capture-precheck.nsh', 'ASUS-SleepCapture/capture-failure.nsh']), added
        assert inventory(physical) == physical_before, 'Physical source changed while exporting; stop'
        validation = {}
        validator = REF / 'oc-1.0.7/Utilities/ocvalidate/ocvalidate'
        for label, path in [('baseline', baseline/'OC/config.plist'), ('candidate', config_path)]:
            result = subprocess.run([str(validator), str(path)], capture_output=True, text=True, timeout=15)
            (package / ('ocvalidate-1.0.7-'+label+'.txt')).write_text(result.stdout + result.stderr)
            validation[label] = {'exit_code': result.returncode,
                'issues': [line for line in (result.stdout + result.stderr).splitlines() if line.startswith(('OCS:', 'UEFI->', 'CheckUefi', 'Serialisation'))]}
        assert validation['baseline']['issues'] == validation['candidate']['issues'], 'New validator errors; stop'
        save(package / 'verification.json', {
            'created_local': datetime.datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
            'status': 'offline-verified; ordinary boot/tool qualification still required; NOT a sleep fix',
            'changed_config_paths': diff_values(original, config), 'changed_efi_files': changed,
            'added_efi_files': added, 'bcsv9_and_all_existing_binaries_unchanged': True,
            'boot_args_acpi_pmset_unchanged': True, 'full_nvram_access_disabled': True,
            'physical_efi_untouched': True, 'power_actions': [],
            'baseline_manifest': baseline_files, 'candidate_manifest': files,
            'openshell_source_release': 'acidanthera/OpenCorePkg 1.0.7 RELEASE; only the standalone Shell is added',
            'openshell_sha256': sha(tool), 'ocvalidate': validation,
            'validator_limitation': 'Installed OpenCore has a generic version string; 1.0.7 validator reports the same 12 pre-existing baseline issues. It is not a matching-version pass; no schema upgrade was applied.'})
        shutil.move(str(package), target)
    archive = Path(shutil.make_archive(str(export / NAME), 'zip', root_dir=export, base_dir=NAME))
    save(export / 'archive.json', {'path': str(archive.resolve()), 'bytes': archive.stat().st_size, 'sha256': sha(archive)})
    print(target)
    print(archive)
    print('BCS v9 and all existing EFI binaries preserved; physical EFI unchanged.')


if __name__ == '__main__':
    main()
