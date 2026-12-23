"""Preserve this one completed trial. Live actions are read-only."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import plistlib
import shutil
import subprocess

from control import ROOT, V, load_context, expected_efi, baseline_runtime


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def main():
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    q = Path((ROOT / 'latest-qualification.txt').read_text().strip())
    ready = json.loads((q / 'sleep-ready.json').read_text())
    out = q / ('after-' + now.strftime('%Y%m%d-%H%M%S'))
    out.mkdir()
    statuses = {}

    def run(name, argv, timeout=35):
        try:
            p = subprocess.run(argv, capture_output=True, timeout=timeout)
            stdout, stderr, code = p.stdout, p.stderr, p.returncode
        except subprocess.TimeoutExpired as error:
            stdout, stderr, code = error.stdout or b'', error.stderr or b'', 'timeout'
        (out / (name + '.txt')).write_bytes(stdout)
        (out / (name + '.stderr')).write_bytes(stderr)
        statuses[name] = {'argv': argv, 'returncode': code, 'bytes': len(stdout)}
        return stdout

    boot = run('boot-uuid', ['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid']).decode().strip()
    run('system', ['/usr/sbin/sysctl', 'kern.bootsessionuuid', 'kern.boottime', 'kern.uuid', 'kern.bootargs'])
    run('loaded', ['/usr/bin/kmutil', 'showloaded', '--list-only'])
    run('diagnostic-sysctl', ['/usr/sbin/sysctl', '-b', 'debug.asus_rtc_alarm_status'])
    run('inspector', ['/usr/sbin/ioreg', '-r', '-c', 'ASUSRTCAlarmCheck', '-l', '-w0'])
    run('pm-root', ['/usr/sbin/ioreg', '-r', '-c', 'IOPMrootDomain', '-a'])
    run('all-properties', ['/usr/sbin/ioreg', '-l', '-w0'])
    for mode in ('log', 'custom', 'assertions', 'batt', 'sched', 'stats'):
        run('pmset-' + mode, ['/usr/bin/pmset', '-g', mode])
    for node in ('options', 'chosen'):
        raw = run('device-tree-' + node, ['/usr/sbin/ioreg', '-a', '-p', 'IODeviceTree', '-n', node, '-r', '-d', '1'])
        try:
            selected = {}
            for entry in plistlib.loads(raw):
                for key, value in entry.items():
                    if key != 'IOProgressBackbuffer' and any(s in key.lower() for s in ('panic', 'sleep', 'wake', 'failure', 'boot')):
                        selected[key] = {'hex': value.hex()} if isinstance(value, bytes) else value
            save(out / (node + '-selected.json'), selected)
        except Exception as error:
            statuses[node + '-parse'] = {'error': repr(error)}
    run('dmesg', ['/usr/bin/sudo', '-n', '/sbin/dmesg'])
    verification = {}
    try:
        m, b, package = load_context()
        from host_common import files, digest
        actual = files(V / 'EFI')
        save(out / 'efi-manifest.json', actual)
        expected = expected_efi(m, b, False)
        verification['efi_files'] = len(actual)
        verification['full_efi_baseline_plus_inactive_inspector_match'] = actual == expected
        verification['disk_config_sha256'] = digest(V / 'EFI/OC/config.plist')
        verification['rescue_hash_match'] = digest(V / m['rescue_config_file']) == m['baseline_config_sha256']
        verification['runtime_baseline_boot_uuid'] = baseline_runtime(m, package)
        verification['runtime_baseline_passed'] = True
    except Exception as error:
        verification['error'] = repr(error)
        verification['runtime_baseline_passed'] = False
    save(out / 'baseline-verification.json', verification)

    report_start = datetime(2026, 11, 1, 21, 19, 26, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp()
    reports = []
    (out / 'reports').mkdir()
    for base in (Path('/Library/Logs/DiagnosticReports'), Path.home() / 'Library/Logs/DiagnosticReports'):
        for path in sorted(base.rglob('*')):
            if not path.is_file() or not (path.suffix in ('.diag', '.panic', '.gpuRestart', '.ips') or path.name == '.contents.panic'):
                continue
            stat = path.stat()
            row = {'path': str(path), 'bytes': stat.st_size, 'mtime': stat.st_mtime}
            if stat.st_mtime >= report_start and (any(s in path.name.lower() for s in ('sleep', 'wake', 'panic', 'gpu')) or path.suffix in ('.panic', '.gpuRestart')):
                try:
                    target = out / 'reports' / (hashlib.sha256(str(path).encode()).hexdigest()[:8] + '-' + path.name)
                    shutil.copyfile(path, target)
                    row.update({'saved_as': target.name, 'sha256': hashlib.sha256(target.read_bytes()).hexdigest()})
                except OSError as error:
                    row['error'] = repr(error)
            reports.append(row)
    save(out / 'reports-index.json', reports)
    predicate = '(process == "kernel" OR process == "powerd") AND (eventMessage CONTAINS[c] "rtc" OR eventMessage CONTAINS[c] "sleep" OR eventMessage CONTAINS[c] "wake" OR eventMessage CONTAINS[c] "panic" OR eventMessage CONTAINS[c] "failure" OR eventMessage CONTAINS[c] "restart" OR eventMessage CONTAINS[c] "ASUS")'
    run('power-window', ['/usr/bin/log', 'show', '--start', '2026-11-01 21:19:26', '--style', 'json', '--predicate', predicate], timeout=45)
    result = {'case_uuid': ready['case_uuid'], 'captured_local': now.isoformat(), 'qualified_trial_boot_uuid': ready['qualified_boot_uuid'], 'current_boot_uuid': boot, 'new_boot_observed': boot != ready['qualified_boot_uuid'], 'user_report': 'sleep still automatically restarted', 'user_route_and_daily_functions_confirmed': True, 'confirmation_source': 'reply to call_709623d306684bc68841f469665f38d5', 'baseline_verification': verification, 'commands': statuses, 'saved_reports': [r for r in reports if 'saved_as' in r], 'power_actions': [], 'physical_writes': []}
    save(out / 'collection.json', result)
    (ROOT / 'latest-outcome.txt').write_text(str(out) + '\n')
    print(json.dumps({'out': str(out), 'boot_uuid': boot, 'new_boot_observed': result['new_boot_observed'], 'baseline': verification, 'failed_commands': {k: v for k, v in statuses.items() if v.get('returncode', 0) != 0}, 'saved_reports': [r['saved_as'] for r in reports if 'saved_as' in r]}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
