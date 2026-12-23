"""Read-only current-boot witness. Never invokes a power action."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import importlib.util
import json
import subprocess

HERE = Path(__file__).resolve().parent
CASE = HERE.parent / 'fw-idle-awake-quiesce-20261103'
spec = importlib.util.spec_from_file_location('fwcontrol', CASE / 'control.py')
control = importlib.util.module_from_spec(spec)
spec.loader.exec_module(control)


def main():
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    out = HERE / ('before-' + now.strftime('%Y%m%d-%H%M%S'))
    out.mkdir(exist_ok=False)
    manifest, baseline, _ = control.context()
    control.require(control.files(control.EFI) == baseline, 'disk not fully restored')
    confirmed = json.loads((CASE / 'user-boot-confirmation.json').read_text())
    runtime = control.runtime(manifest, True)
    checks = {'runtime_qualification': runtime['all_passed'],
              'same_user_confirmed_boot': runtime['boot_uuid'] == confirmed['boot_uuid'],
              'all_305_disk_files_original': True}
    rows = []
    commands = [
        ('boottime', ['/usr/sbin/sysctl', 'kern.boottime']),
        ('assertions', ['/usr/bin/pmset', '-g', 'assertions']),
        ('power-settings', ['/usr/bin/pmset', '-g', 'custom']),
        ('battery', ['/usr/bin/pmset', '-g', 'batt']),
        ('schedule', ['/usr/bin/pmset', '-g', 'sched']),
        ('root', ['/usr/sbin/ioreg', '-a', '-l', '-p', 'IOService', '-d', '1']),
        ('power-tree', ['/usr/sbin/ioreg', '-a', '-l', '-p', 'IOPower']),
        ('pmset-log', ['/usr/bin/pmset', '-g', 'log']),
    ]
    for name, argv in commands:
        try:
            p = subprocess.run(argv, capture_output=True, timeout=45)
            (out / (name + '.raw')).write_bytes(p.stdout)
            (out / (name + '.stderr')).write_bytes(p.stderr)
            rows.append({'name': name, 'argv': argv, 'returncode': p.returncode})
        except (OSError, subprocess.TimeoutExpired) as e:
            rows.append({'name': name, 'argv': argv, 'error': str(e)})
    reports = {}
    for directory in [Path('/Library/Logs/DiagnosticReports'), Path.home() / 'Library/Logs/DiagnosticReports']:
        for folder in [directory, directory / 'Retired']:
            if not folder.is_dir():
                continue
            for p in folder.iterdir():
                if p.is_file() and any(s in p.name.lower().replace(' ', '') for s in ['panic', 'sleepwake']):
                    s = p.stat()
                    reports[str(p)] = {'size': s.st_size, 'mtime_ns': s.st_mtime_ns}
    end_boot = control.run(['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid']).decode().strip()
    end_stats = control.run(['/usr/bin/pmset', '-g', 'stats']).decode()
    checks['same_boot_at_end'] = end_boot == runtime['boot_uuid']
    checks['still_no_full_sleep_at_end'] = 'Sleep Count:0' in end_stats.splitlines()
    checks['auxiliary_reads_complete'] = all(r.get('returncode') == 0 for r in rows)
    snapshot = {'captured_local': now.isoformat(), 'boot_uuid': runtime['boot_uuid'],
                'candidate_case_uuid': manifest['case_uuid'], 'checks': checks,
                'software_prerequisites_passed': all(checks.values()),
                'qualification': runtime, 'pmset_stats': end_stats,
                'report_inventory': reports, 'commands': rows,
                'EFI_writes': [], 'power_actions': [],
                'manual_sleep_performed': False, 'sleep_fixed': False}
    control.save(out / 'snapshot.json', snapshot)
    (HERE / 'latest-before.txt').write_text(str(out) + '\n')
    print(json.dumps({'snapshot': str(out), 'boot_uuid': runtime['boot_uuid'],
                      'checks': checks, 'report_count': len(reports), 'power_actions': []}))


if __name__ == '__main__':
    main()
